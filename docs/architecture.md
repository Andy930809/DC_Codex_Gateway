# Discord Codex Gateway 架构设计

## 1. 系统目标

本系统的目标是把本机上的 `codex` 变成一个可通过 Discord 交互的 agent。

它要解决的不是“远程终端复刻”，而是“将 Codex 的关键会话能力搬到 Discord”：

- 工作区选择
- 会话管理
- 文本交互
- 提权审批
- resume / fork

## 2. 总体架构

```text
+-----------------------+
| Discord Guild/DM      |
|  - mention messages   |
|  - buttons/selects    |
|  - modals             |
+-----------+-----------+
            |
            v
+-----------------------+
| Discord Bot           |
|  - message router     |
|  - control panel      |
|  - approval views     |
+-----------+-----------+
            |
            v
+-----------------------+
| Gateway Core          |
|  - session store      |
|  - workspace registry |
|  - event router       |
|  - approval router    |
+-----------+-----------+
            |
            v
+-----------------------+
| AppServer Client      |
|  - JSON-RPC stdio     |
|  - request dispatcher |
|  - notification loop  |
+-----------+-----------+
            |
            v
+-----------------------+
| codex app-server      |
|  --listen stdio://    |
+-----------------------+
```

## 3. 组件职责

### 3.1 Discord Bot

职责：

- 连接 Discord
- 监听群组 mention
- 处理 slash command（如果保留）
- 渲染控制面板按钮、下拉和 modal
- 渲染审批消息
- 更新流式输出消息

不负责：

- 业务状态真相来源
- 直接理解 Codex 内部协议

### 3.2 Gateway Core

职责：

- 维护频道与 session 的映射
- 维护工作区白名单
- 维护待审批请求状态
- 将 Discord 操作翻译成 app-server 请求
- 将 app-server 通知翻译成 Discord UI 更新

它是项目真正的业务核心。

### 3.3 AppServer Client

职责：

- 启动本地 `codex app-server`
- 建立 stdio JSON-RPC 通道
- 完成 `initialize` / `initialized`
- 发送请求
- 读取响应与通知
- 处理 server-initiated request

### 3.4 `codex app-server`

职责：

- 负责 thread / turn 生命周期
- 负责流式回复
- 负责工具调用与事件
- 负责审批请求

本项目不修改它的实现，只消费它的协议。

## 4. 核心业务对象

### 4.1 Workspace

工作区是一个白名单注册项，而不是用户任意输入的路径。

字段：

- `alias`
- `path`
- `enabled`
- `description`

作用：

- 用户在 Discord 中只选择 alias
- Gateway 将 alias 转成绝对路径并传给 `thread/start.cwd`

### 4.2 Session

本项目中的 session 是“Discord 侧命名会话”，其本体绑定官方 `thread_id`。

字段：

- `session_id`
- `session_name`
- `thread_id`
- `workspace_alias`
- `created_at`
- `updated_at`
- `archived`

### 4.3 Channel State

每个 Discord 频道都维护一份状态。

字段：

- `channel_id`
- `default_workspace_alias`
- `active_session_id`
- `panel_message_id`

### 4.4 Pending Request

用于保存 app-server 发出的待审批请求。

字段：

- `request_id`
- `thread_id`
- `turn_id`
- `kind`
- `channel_id`
- `discord_message_id`
- `status`
- `payload_json`

## 5. 交互模型

### 5.1 群组聊天

规则：

- 只有在 guild 里被 `@bot` 时触发
- 去掉 mention 后的文本作为 prompt
- 消息永远发送到当前频道 active session

路由：

```text
discord_channel_id -> active_session_id -> thread_id
```

如果找不到 active session：

- 不自动新建
- 回复“请选择工作区并新建会话”
- 附带控制面板按钮

### 5.2 控制面板

控制面板是项目的主要管理入口。

组件：

- 工作区按钮
- 新会话按钮
- 会话列表按钮
- Fork 按钮
- 停止按钮

触发模式：

- 工作区：Select
- 新会话：Modal
- 会话列表：ephemeral Select + action buttons
- Fork：Modal
- 停止：确认按钮或直接动作

### 5.3 审批消息

审批消息与控制面板分离。

原因：

- 审批是上下文相关事件，不是频道常驻状态
- 审批需要单独保存 request_id 与按钮响应

## 6. 官方 app-server 接口映射

| 业务功能 | 官方方法 / 事件 | 说明 |
|---|---|---|
| 新建会话 | `thread/start` | 用 `cwd` 绑定工作区 |
| 恢复会话 | `thread/resume` | 用于切换回既有 session |
| fork 会话 | `thread/fork` | 基于当前 thread 派生 |
| 发送消息 | `turn/start` | 用户输入入口 |
| 停止生成 | `turn/interrupt` | 停掉当前 in-flight turn |
| 流式文本 | `item/agentMessage/delta` | 需要在 Discord 中累积并编辑 |
| turn 结束 | `turn/completed` | 最终状态落地 |
| 命令审批 | `item/commandExecution/requestApproval` | 映射到审批按钮 |
| 文件审批 | `item/fileChange/requestApproval` | 映射到审批按钮 |

## 7. 启动时序

```text
Gateway start
  -> read config
  -> open sqlite
  -> spawn codex app-server
  -> send initialize
  -> send initialized
  -> start notification loop
  -> connect Discord bot
  -> restore panel state
```

## 8. 关键消息流

### 8.1 新建会话

```text
用户点击“新会话”
 -> 弹 Modal 输入 name
 -> 查频道默认 workspace_alias
 -> alias -> path
 -> 调用 thread/start(cwd=path)
 -> 保存 session(thread_id)
 -> 更新 channel.active_session_id
 -> 更新控制面板消息
```

### 8.2 `@bot` 聊天

```text
收到 mention 消息
 -> 解析 prompt
 -> 查 active_session
 -> 调用 turn/start(thread_id, input=[text])
 -> 创建占位 Discord 回复
 -> 接收 item/agentMessage/delta
 -> 定时编辑该消息
 -> 收到 turn/completed
 -> 定稿消息
```

### 8.3 resume 会话

```text
用户打开“会话列表”
 -> 选择 session
 -> 调用 thread/resume(thread_id)
 -> 更新 active_session_id
 -> 更新控制面板
```

### 8.4 fork 会话

```text
用户点击 Fork
 -> 可选输入新名字
 -> 调用 thread/fork(parent_thread_id)
 -> 创建新 session(thread_id=new)
 -> 设为当前 active session
 -> 更新控制面板
```

### 8.5 审批闭环

```text
app-server 发出 requestApproval
 -> Gateway 保存 pending request
 -> Discord 发审批消息 + buttons
 -> 用户点击按钮
 -> Gateway 回 app-server response
 -> 收到 serverRequest/resolved / item/completed
 -> 更新审批消息状态
```

## 9. Discord UI 设计原则

### 9.1 为什么不用“全 slash command”

因为：

- 工作区选择更适合下拉
- session 名称输入更适合 modal
- 审批更适合按钮
- 群里日常沟通应该尽量自然，只保留 `@bot`

### 9.2 为什么不用“全按钮”

因为：

- 按钮不适合承载动态参数输入
- 工作区和 session 选择本质上是多选项集合
- session 名称本质上是用户文本输入

最佳实践是：

- Button 触发动作
- Select 负责选择
- Modal 负责输入

## 10. 安全边界

### 10.1 工作区白名单

必须使用白名单，不允许用户在 Discord 任意指定路径。

### 10.2 群组触发

在 guild 内：

- 必须 mention 才响应

在 DM 内：

- 可直接响应

### 10.3 Bot 权限

只需要最小 Discord 权限：

- 读取消息
- 发送消息
- 编辑消息
- 使用应用命令
- 使用组件交互

### 10.4 本地执行边界

Gateway 不直接执行 shell 命令。
一切执行都交给官方 Codex runtime，由其原生审批与沙箱机制决定。

## 11. 失败与恢复

### 11.1 Gateway 重启

重启后应恢复：

- 工作区配置
- 频道默认工作区
- active session
- 控制面板消息 ID
- 未完成审批请求

### 11.2 app-server 子进程退出

应：

- 记录错误
- 标记当前状态为 degraded
- 尝试重启 app-server
- 保留 sqlite 中 session 映射

### 11.3 Discord 消息丢失

如果面板消息被删除：

- 自动重建一条新控制面板消息
- 更新 `panel_message_id`

## 12. 非目标

以下能力不在当前架构目标内：

- 完整终端复刻
- 多用户并发控制同一 session 的细粒度协作
- 多节点调度
- 浏览器端控制台
- 自定义远程协议

## 13. 架构判断

对当前需求来说，这是最短路径：

- 比 `happy` 更贴近官方能力
- 比 `codex_appserver_enhanced` 更轻
- 比直接抓 TUI 更稳定

因此本项目应坚定围绕官方 `codex app-server` 构建。
