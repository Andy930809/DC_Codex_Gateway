# Discord Codex Gateway 开发者指南

## 1. 开发目标

本指南面向后续实现者，目标是让开发可以直接开始，而不是继续停留在方案讨论。

最终交付物是一个本地服务进程，职责如下：

- 连接 Discord
- 启动并维护本地 `codex app-server`
- 维护频道与 session 状态
- 处理审批
- 渲染流式消息

## 2. 推荐目录结构

```text
discord-codex-gateway/
├─ README.md
├─ docs/
│  ├─ architecture.md
│  ├─ developer-guide.md
│  ├─ state-and-storage.md
│  └─ roadmap.md
├─ src/
│  └─ gateway/
│     ├─ main.py
│     ├─ config.py
│     ├─ bot.py
│     ├─ appserver_client.py
│     ├─ workspace_registry.py
│     ├─ session_store.py
│     ├─ event_router.py
│     ├─ approval_router.py
│     ├─ mention_router.py
│     ├─ panel_service.py
│     ├─ stream_state.py
│     └─ views/
│        ├─ control_panel.py
│        ├─ approval_view.py
│        ├─ workspace_select.py
│        ├─ session_select.py
│        └─ modals.py
└─ tests/
   ├─ test_session_store.py
   ├─ test_workspace_registry.py
   ├─ test_event_router.py
   ├─ test_approval_router.py
   └─ test_panel_service.py
```

## 3. 模块职责

### 3.1 `main.py`

职责：

- 加载配置
- 初始化 sqlite
- 初始化 `AppServerClient`
- 初始化 Discord bot
- 注册关闭信号

### 3.2 `config.py`

职责：

- 读取环境变量或配置文件
- 解析 Discord token
- 解析 workspace 白名单
- 解析 `codex` 可执行文件路径
- 解析 `app-server` 启动参数

建议暴露：

- `GatewaySettings`
- `WorkspaceConfig`

### 3.3 `appserver_client.py`

这是项目最重要的底层模块。

职责：

- 启动 `codex app-server --listen 'stdio://'`
- 建立 stdin/stdout JSON-RPC
- 请求 ID 管理
- pending request / response 匹配
- 通知分发
- server request 分发

建议接口：

```python
class AppServerClient:
    async def start(self) -> None: ...
    async def stop(self) -> None: ...
    async def thread_start(self, cwd: str, **kwargs) -> dict: ...
    async def thread_resume(self, thread_id: str, **kwargs) -> dict: ...
    async def thread_fork(self, thread_id: str, **kwargs) -> dict: ...
    async def turn_start(self, thread_id: str, input_items: list[dict]) -> dict: ...
    async def turn_interrupt(self, thread_id: str, turn_id: str) -> dict: ...
    async def respond_server_request(self, request_id: str | int, payload: dict) -> None: ...
```

### 3.4 `workspace_registry.py`

职责：

- 管理工作区 alias -> path
- 校验 alias 是否存在
- 提供 Discord 下拉数据

约束：

- 不允许运行时写入任意路径
- 所有工作区必须在配置中声明

### 3.5 `session_store.py`

职责：

- 持久化 sqlite
- 保存工作区、session、频道状态、pending request
- 提供查询接口

建议方法：

- `list_workspaces()`
- `get_channel_state(channel_id)`
- `set_channel_workspace(channel_id, alias)`
- `create_session(...)`
- `list_channel_sessions(channel_id)`
- `set_active_session(channel_id, session_id)`
- `get_active_session(channel_id)`
- `save_pending_request(...)`
- `resolve_pending_request(...)`

### 3.6 `mention_router.py`

职责：

- 只处理群组中的 `@bot`
- 去掉 mention 文本
- 判断当前频道是否存在 active session
- 调用 `turn/start`

### 3.7 `panel_service.py`

职责：

- 确保每个频道存在控制面板消息
- 更新控制面板内容
- 在面板丢失时自动重建

### 3.8 `event_router.py`

职责：

- 消费 app-server 通知
- 把通知映射成：
  - 流式消息更新
  - turn 状态更新
  - 审批消息创建
  - 错误提示

这个模块不应直接做 Discord 业务存储，应该调用 `session_store` 与 `approval_router`。

### 3.9 `approval_router.py`

职责：

- 创建审批消息
- 保存 pending request
- 处理按钮回调
- 调用 `respond_server_request`
- 更新审批消息状态

## 4. Discord 组件建议

### 4.1 `ControlPanelView`

包含按钮：

- `工作区`
- `新会话`
- `会话列表`
- `Fork`
- `停止`

### 4.2 `WorkspaceSelect`

用于展示工作区 alias。

选择后：

- 更新频道默认工作区
- 刷新控制面板

### 4.3 `SessionSelect`

用于列出当前频道下的已有 session。

选择后可继续操作：

- `使用`
- `Fork`

### 4.4 `NewSessionModal`

字段：

- `name`

创建时从频道默认工作区读取 `workspace_alias`。

### 4.5 `ForkSessionModal`

字段：

- `name`

如为空，自动生成 fork 名称。

### 4.6 `ApprovalView`

按钮：

- `允许一次`
- `允许本会话`
- `拒绝`
- `中止`

## 5. 配置设计

建议支持：

```toml
[discord]
token = '...'
mention_only = true
allowed_guild_ids = ['123']

[codex]
bin = 'codex'
args = ['app-server']
experimental_api = true

[database]
path = 'runtime/gateway.db'

[workspaces.codex]
path = 'D:\\Github\\codex'
description = 'codex repo'

[workspaces.repo_a]
path = 'D:\\Github\\repo-a'
description = 'repo a'
```

## 6. 启动流程

### 6.1 进程启动

1. 读配置
2. 初始化 sqlite schema
3. 启动 `AppServerClient`
4. 完成 app-server 初始化握手
5. 启动 Discord bot
6. 恢复控制面板

### 6.2 app-server 握手

顺序：

1. 启动子进程
2. 发送 `initialize`
3. 等待响应
4. 发送 `initialized`
5. 启动 stdout reader loop

## 7. 事件处理建议

### 7.1 需要消费的通知

MVP 至少处理：

- `thread/started`
- `turn/started`
- `item/started`
- `item/agentMessage/delta`
- `item/completed`
- `turn/completed`
- `item/commandExecution/requestApproval`
- `item/fileChange/requestApproval`
- `serverRequest/resolved`

### 7.2 流式消息更新策略

不建议每个 delta 都编辑 Discord 消息。

建议：

- 为每个 `turn_id` 维护一个 stream state
- 每 300ms 到 800ms 合并一次编辑
- `turn/completed` 时强制最终刷新

### 7.3 工具消息展示策略

MVP 中不必完整重建 IDE UI。
建议只做这些摘要：

- 命令开始：`Running command`
- 命令完成：`Command completed / failed`
- 文件修改：`Files changed`
- 审批：单独审批消息

## 8. 恢复策略

### 8.1 Gateway 重启

必须恢复：

- 频道默认工作区
- active session
- 控制面板消息
- 待处理审批请求

### 8.2 如何处理未完成 turn

MVP 中不做复杂的 in-flight turn 恢复。
推荐策略：

- 重启后不假装继续流式输出
- 只保留 session 与 thread 映射
- 让用户继续发送下一条消息或显式 resume

### 8.3 审批消息恢复

若 sqlite 中存在 `status=open` 的 pending request：

- 尝试重新生成审批消息
- 或在频道中发送“存在未决审批，请重新处理”

## 9. 错误处理

### 9.1 典型错误

- app-server 子进程退出
- JSON-RPC 超时
- Discord 消息编辑失败
- 面板消息被删除
- session 映射缺失

### 9.2 处理原则

- 所有错误都要可见
- 不隐藏错误
- 不自动创建不明确的 session
- 不对 path 做猜测

## 10. 日志建议

建议至少记录：

- Discord interaction id
- channel id
- session id
- thread id
- turn id
- request id
- app-server method
- error summary

## 11. 测试策略

### 11.1 单元测试

- `workspace_registry`
- `session_store`
- `approval_router`
- `event_router`
- `panel_service`

### 11.2 集成测试

使用假的 `AppServerClient`：

- 创建 session
- 切换 session
- mention 路由
- 审批闭环

### 11.3 手工测试

至少验证：

1. 工作区选择
2. 新建 session
3. `@bot` 交互
4. fork
5. resume
6. 提权审批
7. 停止当前 turn

## 12. 开发建议

### 12.1 不要先做的事

- 不要先做复杂前端样式
- 不要先做多节点抽象
- 不要先做 Web 控制面
- 不要先做完整事件回放

### 12.2 应先做的事

1. 稳定 app-server client
2. 稳定 sqlite store
3. 稳定 Discord 控制面板
4. 稳定审批闭环

## 13. 代码质量要求

- Python 代码与注释使用 English
- 文档与对外说明使用中文
- 模块边界清晰
- 不把 Discord API 细节泄漏到核心存储层
- 不把 sqlite 逻辑散落在 View 层

## 14. MVP 交付标准

满足以下即可认为 MVP 可用：

- 可以在群里通过 `@bot` 与 Codex 交互
- 可以选择工作区
- 可以新建、列出、切换、fork session
- 可以处理命令与文件审批
- 可以停止当前 turn

详细验收见：

- [实现路线与验收标准](./roadmap.md)
