# Discord Codex Gateway 状态与存储模型

## 1. 设计目标

本项目的状态模型必须满足四个条件：

- 简单
- 可恢复
- 可追踪
- 不重复保存 Codex 已经管理的真相

换句话说：

- thread / turn 的执行真相来源仍然是官方 `codex app-server`
- Gateway 只保存 Discord 侧需要的映射状态和恢复状态

## 2. 状态分层

### 2.1 官方 runtime 真相

由 `codex app-server` 负责：

- thread
- turn
- item
- approval request

### 2.2 Gateway 真相

由 sqlite 负责：

- 频道默认工作区
- 频道 active session
- Discord session 名称到 `thread_id` 的映射
- 待处理审批请求
- 控制面板消息 ID

## 3. SQLite 表设计

### 3.1 `workspaces`

```sql
CREATE TABLE IF NOT EXISTS workspaces (
    alias TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    description TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
```

### 3.2 `sessions`

```sql
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    channel_id TEXT NOT NULL,
    session_name TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    workspace_alias TEXT NOT NULL,
    archived INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(channel_id, session_name)
);
```

### 3.3 `channel_state`

```sql
CREATE TABLE IF NOT EXISTS channel_state (
    channel_id TEXT PRIMARY KEY,
    default_workspace_alias TEXT,
    active_session_id TEXT,
    panel_message_id TEXT,
    updated_at TEXT NOT NULL
);
```

### 3.4 `pending_requests`

```sql
CREATE TABLE IF NOT EXISTS pending_requests (
    request_id TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL,
    turn_id TEXT,
    channel_id TEXT NOT NULL,
    session_id TEXT,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    discord_message_id TEXT,
    request_payload_json TEXT NOT NULL,
    response_payload_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
```

建议取值：

- `kind`
  - `command_approval`
  - `file_approval`
  - `request_user_input`
- `status`
  - `open`
  - `responded`
  - `resolved`
  - `expired`
  - `failed`

## 4. 关键状态机

### 4.1 Channel State

```text
uninitialized
  -> panel_created
  -> workspace_selected
  -> active_session_selected
```

### 4.2 Session State

Gateway 不追踪复杂 session 状态，只追踪：

- 已创建
- 已归档
- 当前是否为 active

### 4.3 Pending Request State

```text
open -> responded -> resolved
open -> failed
open -> expired
```

### 4.4 Turn Stream State

这是内存态，不建议持久化进 sqlite。

字段建议：

- `turn_id`
- `thread_id`
- `channel_id`
- `discord_message_id`
- `buffered_text`
- `last_flush_at`
- `completed`

作用：

- 聚合 `item/agentMessage/delta`
- 控制 Discord 消息编辑频率

## 5. 频道与 session 的路由关系

正常路由：

```text
channel_id
 -> channel_state.active_session_id
 -> sessions.thread_id
 -> app-server thread
```

如果没有 active session：

- 不自动创建
- 提示用户选择工作区并新建会话

## 6. 工作区模型

### 6.1 为什么必须白名单

如果让 Discord 用户直接输入任意路径，会带来：

- 风险扩大
- 路径拼写歧义
- 恶意探测路径
- 配置漂移

因此必须是：

- 配置文件定义
- Gateway 启动时加载
- Discord 中只展示 alias

### 6.2 工作区切换规则

- 切换工作区只影响“新建 session”
- 不影响已有 session
- 每个 session 的 `workspace_alias` 是固定的

## 7. 控制面板状态恢复

需要恢复：

- `panel_message_id`
- `default_workspace_alias`
- `active_session_id`

恢复逻辑：

1. bot 启动时加载 `channel_state`
2. 尝试获取旧 panel message
3. 如果消息不存在，则重建并更新 `panel_message_id`

## 8. 审批消息恢复

如果 sqlite 中仍有 `status=open` 的请求：

- 启动后应逐条检查
- 若原审批消息仍存在，则重新附加 view 或重发提示
- 若消息已不存在，则发送新的审批消息，并更新 `discord_message_id`

MVP 可接受的简化策略：

- 启动后重发一条“存在未决审批，请重新处理”

## 9. app-server 通知如何投影到本地状态

### 9.1 `thread/started`

通常不需要单独写本地表，因为 session 与 thread 的映射已经在创建时保存。

### 9.2 `turn/started`

仅需创建内存态 `Turn Stream State`。

### 9.3 `item/agentMessage/delta`

写入内存 buffer，不入 sqlite。

### 9.4 `turn/completed`

更新内存 turn state 为完成。

### 9.5 审批请求

写入 `pending_requests`。

## 10. 为什么不把完整消息历史放 sqlite

因为：

- 官方 rollout 已经保存历史
- app-server 自带 `thread/read` / `thread/list`
- 本地 sqlite 只需保存 Gateway 侧映射关系

## 11. Session 命名策略

建议：

- 用户手动提供名称时直接使用
- 否则自动生成短名

例如：

- `fix-login`
- `auth-refactor`
- `s20260315-101522`

同一频道中名字必须唯一。

冲突时策略：

- `fix-login`
- `fix-login-2`
- `fix-login-3`

## 12. Fork 策略

Fork 会创建一个新的 Discord session，并绑定新的 `thread_id`。

保存规则：

- 新建一条 `sessions`
- `workspace_alias` 默认沿用父 session
- 新 session 自动设为 active

## 13. 删除与归档策略

MVP 中不建议真删除 session 记录。

建议：

- 使用 `archived=1`
- 默认列表只显示未归档 session
- 可选显示历史 session

## 14. 数据一致性约束

建议在代码层坚持以下约束：

- 一个频道最多一个 active session
- 一个 `request_id` 只能对应一条 pending request
- 一个 session 固定绑定一个 `thread_id`
- 一个 session 固定绑定一个 `workspace_alias`

## 15. 建议的事务边界

### 15.1 新建 session

在一个事务里完成：

- 创建 `sessions`
- 更新 `channel_state.active_session_id`

### 15.2 切换 active session

在一个事务里完成：

- 校验 session 存在
- 更新 `channel_state.active_session_id`

### 15.3 响应审批

在一个事务里完成：

- 将 `pending_requests.status` 置为 `responded`
- 保存 `response_payload_json`

收到 resolved 后再更新为 `resolved`。

## 16. 未来扩展位

### 16.1 `request_user_input`

表结构已经预留 `kind`。

后续可新增：

- `question_payload_json`
- `answer_payload_json`

### 16.2 更多消息投影

后续可以增加：

- turn diff 摘要
- MCP tool 摘要
- plan 更新摘要

### 16.3 统计

后续可增加：

- `usage_log`
- `command_log`

## 17. 总结

本项目的存储设计应保持克制：

- 只保存 Discord 端真正需要的状态
- 不复制官方 runtime 已有的完整历史
- 用最少的数据结构支撑恢复、审批、会话切换和面板维护
