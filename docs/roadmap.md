# Discord Codex Gateway 实现路线与验收标准

## 1. 路线原则

实现必须分阶段推进，优先做可以闭环的部分。

顺序必须遵守：

1. 本地 `app-server` 客户端
2. sqlite 状态层
3. Discord 控制面板
4. `@bot` 聊天
5. 审批闭环
6. 恢复与稳定性

## 2. Phase 0：项目脚手架

目标：

- 建立目录结构
- 建立配置模型
- 建立 sqlite schema
- 建立最小 bot 进程

交付：

- 可运行的空 bot
- 可初始化数据库
- 可加载工作区配置

完成标准：

- 进程能启动
- Discord bot 能上线
- 日志正常输出

## 3. Phase 1：AppServer Client

目标：

- 启动本地 `codex app-server --listen 'stdio://'`
- 完成 `initialize` / `initialized`
- 能发送一个简单请求并拿到响应

实现项：

- 子进程管理
- JSON-RPC request id 管理
- stdout 读取循环
- pending request map

建议先验证的方法：

- `thread/start`
- `thread/list`

完成标准：

- 本地可稳定拉起 app-server
- 能发请求并收响应
- 子进程退出时能被发现

## 4. Phase 2：状态存储

目标：

- 实现 `workspaces`
- 实现 `sessions`
- 实现 `channel_state`
- 实现 `pending_requests`

实现项：

- sqlite schema
- repository 封装
- 唯一约束
- 启动时自动迁移

完成标准：

- 可以保存和读取工作区
- 可以保存和读取 session
- 可以为频道设置 active session

## 5. Phase 3：控制面板

目标：

- 在频道中创建和维护控制面板消息
- 支持工作区选择
- 支持新会话
- 支持会话列表和切换
- 支持 fork
- 支持 stop

实现项：

- `ControlPanelView`
- `WorkspaceSelect`
- `SessionSelect`
- `NewSessionModal`
- `ForkSessionModal`
- `PanelService`

完成标准：

- 每个频道有一条控制面板消息
- 能切换默认工作区
- 能创建 session
- 能切换 active session
- 能 fork 当前 session

## 6. Phase 4：`@bot` 聊天

目标：

- 群组里被 `@` 时触发
- 私信被直接触发
- 文本转发到 active session
- 流式编辑 Discord 回复消息

实现项：

- mention 解析
- active session 查找
- `turn/start`
- `turn/started` / `item/agentMessage/delta` / `turn/completed`
- stream state 聚合器

完成标准：

- `@bot hello` 能收到 Codex 回复
- 输出以流式编辑方式展示
- 没有 active session 时能正确引导

## 7. Phase 5：审批闭环

目标：

- 支持命令审批
- 支持文件审批
- 审批按钮可回写 app-server

实现项：

- 监听 `item/commandExecution/requestApproval`
- 监听 `item/fileChange/requestApproval`
- 创建 `ApprovalView`
- `respond_server_request`
- `serverRequest/resolved` 更新状态

完成标准：

- 当 Codex 请求提权时，Discord 能出现审批消息
- 点击按钮后，Codex 继续执行或终止
- sqlite 中能正确推进 `open -> responded -> resolved`

## 8. Phase 6：恢复与稳定性

目标：

- bot 重启后恢复频道状态
- 控制面板丢失可重建
- 审批请求可恢复提示

实现项：

- 恢复 `channel_state`
- 恢复 `active_session`
- 面板消息存在性检查
- app-server 子进程重启策略

完成标准：

- 重启 bot 后无需重新配置频道工作区
- 原 session 仍可继续使用
- 面板消息删除后会自动重建

## 9. MVP 功能清单

MVP 必须具备：

- 工作区白名单选择
- 新建 session
- 列出 session
- 切换 session
- fork session
- 群组 mention 交互
- stop 当前 turn
- 命令与文件审批

MVP 可以暂不具备：

- `request_user_input`
- dynamic tool
- thread 归档 UI
- 历史消息完整回放

## 10. 验收清单

### 10.1 会话管理

- 能为频道设置默认工作区
- 能创建多个 session
- 能在频道内切换 active session
- fork 后新 session 会自动激活

### 10.2 Discord 交互

- 群聊中只有被 `@bot` 才响应
- DM 可直接响应
- 控制面板按钮稳定可用

### 10.3 Codex 交互

- `@bot` 的文本能进入当前 session
- 流式回复正常
- `turn/completed` 后状态恢复为空闲

### 10.4 审批

- 命令审批按钮有效
- 文件审批按钮有效
- `Allow Session` 能把正确 decision 写回
- `Abort` 能中止当前审批流程

### 10.5 恢复

- bot 重启后 channel 状态仍在
- active session 仍可继续
- 控制面板消息删除后可重建

## 11. 风险与应对

### 11.1 风险：Discord 文本长度限制

应对：

- 对超长输出做截断
- 必要时分段发送

### 11.2 风险：流式编辑频率过高

应对：

- 节流编辑
- turn 结束时再强制刷新

### 11.3 风险：app-server 子进程异常退出

应对：

- 记录错误
- 提示频道状态异常
- 尝试重启子进程

### 11.4 风险：审批消息失联

应对：

- 持久化 pending request
- 启动时重放提示

## 12. 里程碑建议

### Milestone A

- AppServer client 可用
- sqlite 可用

### Milestone B

- 控制面板可用
- 新建 / 切换 / fork 可用

### Milestone C

- mention 聊天可用
- 流式编辑可用

### Milestone D

- 审批闭环可用
- 恢复逻辑可用

## 13. 适合后续追加的功能

完成 MVP 后再考虑：

- `request_user_input`
- session 归档
- 最近会话排序
- 更细的工具状态渲染
- 使用量统计
- 简单 Web 状态页

## 14. 开发建议总结

开发时不要并行铺太多面。
最稳的推进顺序就是：

1. 先把协议打通
2. 再把状态存下来
3. 再做 UI
4. 最后补恢复与异常

只要遵守这个顺序，项目复杂度会一直可控。
