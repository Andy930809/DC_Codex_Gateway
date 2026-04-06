# Discord Codex Gateway

## 1. 项目定位

`discord-codex-gateway` 是一个部署在单台机器上的本地服务。

它的目标只有一个：

- 让运行在本机的 `codex` 通过 Discord 作为一个可被 `@` 的 agent 提供服务

它不试图暴露完整 TUI，也不试图做多节点控制平台。它只围绕以下能力构建：

- 指定工作区
- 新建 / 列出 / 切换 / fork / resume Codex session
- 在群组中通过 `@bot` 与当前会话交互
- 处理 Codex 的提权审批
- 在 Discord 中展示流式回复和关键工具状态

## 2. 设计原则

- 单机优先：服务与 `codex app-server` 部署在同一台机器
- 官方协议优先：直接对接 `codex app-server`
- 交互收敛：群里只保留 `@bot` 聊天，管理操作使用控制面板按钮、下拉菜单和弹窗
- 状态持久化：使用本地 sqlite 保存频道状态、工作区映射、session 映射、待审批请求
- 最小暴露：不对外暴露 `codex app-server` WebSocket，不实现多机器控制面

## 3. 为什么选择 `codex app-server`

官方 `codex app-server` 已经提供了本项目的关键能力：

- `thread/start`
- `thread/resume`
- `thread/fork`
- `turn/start`
- `turn/interrupt`
- `item/commandExecution/requestApproval`
- `item/fileChange/requestApproval`
- `item/agentMessage/delta`
- `turn/completed`

因此，本项目不需要直接改 `codex-core`，也不需要走 `happy` 的 MCP 包装路线。

## 4. 最终用户体验

### 4.1 群组中的使用方式

- 用户在群组中 `@bot` 并发送消息
- Bot 将消息转发给当前频道的 active Codex session
- Bot 以流式方式更新一条回复消息
- 若当前没有 active session，则 Bot 回复引导消息，并附带控制面板入口

### 4.2 控制面板

每个频道维持一条控制面板消息，显示：

- 当前默认工作区
- 当前 active session
- 当前运行状态

控制面板提供：

- `工作区`
- `新会话`
- `会话列表`
- `Fork`
- `停止`

### 4.3 审批交互

当 Codex 发出提权或文件修改审批时，Bot 发送一条审批消息，并附带按钮：

- `允许一次`
- `允许本会话`
- `拒绝`
- `中止`

## 5. 文档导航

- [架构设计](./docs/architecture.md)
- [开发者指南](./docs/developer-guide.md)
- [状态与存储模型](./docs/state-and-storage.md)
- [实现路线与验收标准](./docs/roadmap.md)

## 6. 项目边界

### 6.1 本项目要做的

- 管理本机 `codex app-server --listen 'stdio://'`
- 将 Discord 交互映射为官方 `app-server` 请求
- 以 sqlite 保存必要状态
- 实现审批闭环
- 实现 Discord 控制面板和 `@bot` 聊天

### 6.2 本项目不做的

- 不暴露完整 PTY / TUI
- 不做跨机器统一控制面
- 不做 Web Console
- 不做移动端同步协议
- 不替代官方 Codex 配置体系

## 7. 推荐技术栈

- Python 3.11+
- `discord.py`
- `aiosqlite`
- `asyncio`
- 本地子进程方式启动 `codex app-server`

## 8. 参考来源

本设计最终采用以下结论：

- 官方 `codex app-server`：作为核心运行时接口
- `FuanBOT`：参考 Discord 渠道适配方式
- `happy`：参考权限状态机与远程 UI 思路，不参考其 Codex 接法
- `codex_appserver_enhanced`：参考 thread / turn / approval 投影思路，不参考其多节点控制面

## 9. 推荐开发顺序

1. 先完成 `app-server` 本地客户端
2. 再完成 Discord 控制面板
3. 然后完成 session / workspace 状态持久化
4. 最后完成审批闭环和恢复逻辑

详细步骤见：

- [实现路线与验收标准](./docs/roadmap.md)
