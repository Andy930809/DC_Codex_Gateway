# Coding Agent 协作验收记录

## 文档目的

本文件用于记录我与 Coding Agent 在各个开发阶段（phase）中的协作过程，确保每一轮交付、人工验收、问题反馈与后续收敛都有明确记录，避免信息遗漏，并为后续 debug、优化与追踪提供依据。

## 协作工作流

每个 phase 完成后，按照以下流程进行：

1. **Coding Agent 写入待验收内容**
   - 在本文件中补充当前 phase 的交付内容
   - 明确列出需要我人工验收的项目
   - 标注本轮验收的重点、风险点、边界条件或特别需要关注的细节

2. **我进行人工验收并记录结果**
   - 根据待验收项目逐项验证
   - 将验收结果记录在本文件中
   - 对通过、不通过、需调整项进行明确标注
   - 如有问题，补充复现步骤、现象描述、期望结果及备注

3. **Coding Agent 读取验收结果并继续收敛**
   - 根据验收记录进行修复、优化、补充或 debug
   - 在下一轮 phase 中继续更新本文件
   - 直到当前 phase 达到可接受状态，或进入下一个 phase

## 记录原则

- 所有 phase 的验收内容都应记录在本文件中
- 记录应尽量具体，避免使用模糊表述
- 对于未通过项，应尽可能写明：
  - 问题现象
  - 复现步骤
  - 预期行为
  - 实际行为
  - 影响范围
- Coding Agent 在写入待验收内容时，应优先突出：
  - 需要人工主观判断的部分
  - 自动化测试难以覆盖的部分
  - 高风险改动点
  - 容易出现回归问题的部分


## Phase 0-2 交付记录

### 记录时间

- 2026-03-15

### 本轮交付内容

- 已建立 Python 项目基础骨架：
  - `pyproject.toml`
  - `src/gateway/`
  - `tests/`
- 已实现配置加载与运行入口：
  - `src/gateway/config.py`
  - `src/gateway/main.py`
- 已实现本地 `codex app-server` 的最小客户端：
  - `src/gateway/appserver_client.py`
  - 支持 `initialize`
  - 支持 `initialized`
  - 支持 `thread/start`
  - 支持 `thread/resume`
  - 支持 `thread/fork`
  - 支持 `thread/list`
  - 支持 `turn/start`
  - 支持 `turn/interrupt`
  - 支持接收 notification
  - 支持接收 server-initiated request
- 已实现工作区白名单与 sqlite 状态层：
  - `src/gateway/workspace_registry.py`
  - `src/gateway/session_store.py`
  - 已覆盖 `workspaces`
  - 已覆盖 `sessions`
  - 已覆盖 `channel_state`
  - 已覆盖 `pending_requests`
- 已补充基础自动化测试：
  - `tests/test_config.py`
  - `tests/test_appserver_client.py`
  - `tests/test_workspace_registry.py`
  - `tests/test_session_store.py`

### 自动化验证结果

- 已执行：`./.venv/Scripts/python.exe -m pytest 'tests' -q`
- 结果：`9 passed`
- 说明：
  - 在当前环境下，`pytest` 的 `tmp_path` 与缓存目录在沙箱内存在权限限制
  - 本轮测试是在提权后完成的

### 需要人工验收的项目

1. 配置模型是否符合你的实际使用习惯
   - 重点看 `discord` / `codex` / `database` / `workspaces` 这四组配置是否还需要字段调整
   - 重点文件：`src/gateway/config.py`

2. `codex app-server` 启动参数边界是否满足你的机器环境
   - 当前默认是 `codex app-server`
   - 需要你确认本机是否还要额外参数，例如显式 `--listen 'stdio://'`
   - 重点文件：`src/gateway/config.py`、`src/gateway/appserver_client.py`

3. sqlite 状态模型是否符合你预期
   - 重点确认 `sessions`、`channel_state`、`pending_requests` 的字段是否足够
   - 重点确认是否还要增加额外索引、约束或状态字段
   - 重点文件：`src/gateway/session_store.py`

4. 当前 Phase 边界是否认可
   - 这轮只完成了脚手架、协议客户端和状态层
   - 还没有接入 Discord 控制面板
   - 还没有接入 `@bot` 聊天
   - 还没有接入审批 UI

### 本轮验收重点

- `AppServerClient` 的方法命名和参数组织是否与你的后续设计一致
- 工作区白名单模型是否足够简单直接
- session 与频道绑定关系是否符合 Discord 使用方式
- 当前实现是否保持了“单机、官方协议优先、最小暴露”的项目边界

### 风险点与特别说明

- 当前 `bot.py` 只是最小壳子，尚未接 mention 路由与控制面板
- 当前没有真实联调 `codex app-server` 子进程，只完成了单元测试级别的协议收发验证
- 当前没有手工验收配置样例文件，因此第一次真机启动前还需要补一份可运行配置
- 当前测试通过不代表 Discord 侧交互已可用，Discord 部分仍属于后续 phase

### 建议你的人工验收方式

1. 先阅读本轮涉及文件，确认字段设计与模块边界
2. 如果认可当前边界，我下一轮直接进入：
   - 控制面板
   - 会话切换
   - `@bot` 聊天入口
3. 如果你发现字段设计或协议封装有偏差，请直接在本文件下补充问题项：
   - 问题现象
   - 预期行为
   - 实际行为
   - 影响范围

### 当前状态

- 状态：人工验收已完成
- 结论：当前未记录阻塞性问题，可继续进入下一轮实现

## Phase 0-2 人工验收结果

### 记录时间

- 2026-03-21

### 验收结论

- 已完成人工验收
- 当前未记录阻塞性问题
- 当前交付边界与源码、文档描述一致

### 验收确认项

- 当前配置模型可继续沿用：
  - `discord`
  - `codex`
  - `database`
  - `workspaces`
- 当前 `codex app-server` 启动方式可作为下一阶段联调基线继续使用
- 当前 sqlite 状态模型满足本阶段需要：
  - `workspaces`
  - `sessions`
  - `channel_state`
  - `pending_requests`
- 当前 Phase 0-2 边界认可：
  - 已完成脚手架
  - 已完成协议客户端
  - 已完成状态层
  - 后续继续进入 Discord 控制面板、会话切换、`@bot` 聊天与审批闭环

### 验收备注

- 本轮人工验收完成后，本文件不再维持“待验收”状态
- 若后续真实联调发现问题，应在下一轮 phase 中继续追加问题现象、复现步骤与影响范围


## Phase 3 交付记录

### 记录时间

- 2026-03-21

### 本轮交付内容

- 已实现轻量运行时事件路由：
  - `src/gateway/event_router.py`
  - 跟踪 `thread` 运行状态
  - 跟踪 active `turn`
  - 为 `停止` 动作提供运行中 turn 查询
- 已实现控制面板服务层：
  - `src/gateway/panel_service.py`
  - 生成频道控制面板快照
  - 渲染控制面板文本
  - 生成 `/panel` 所需的临时控制面板响应
  - 保留频道消息型 panel 能力作为回退路径
  - 切换默认工作区
  - 创建 session
  - 切换 session
  - fork 当前 session
  - 停止当前 active turn
- 已实现 Discord 控件视图：
  - `src/gateway/views/control_panel.py`
  - `src/gateway/views/workspace_select.py`
  - `src/gateway/views/session_select.py`
  - `src/gateway/views/modals.py`
  - `src/gateway/views/__init__.py`
- 已将 bot 接入控制面板入口：
  - `src/gateway/bot.py`
  - 新增 `/panel` 入口
  - `/panel` 直接打开 ephemeral 控制面板
  - 增加 guild allowlist 判断
  - 修复指定 guild 下 slash command 同步逻辑
- 已将主运行时接入 Phase 3 组件：
  - `src/gateway/main.py`
  - 初始化 `WorkspaceRegistry`
  - 初始化 `EventRouter`
  - 初始化 `PanelService`
  - 将 app-server notification 接入 `EventRouter`
- 已扩展状态层接口：
  - `src/gateway/session_store.py`
  - 支持 `list_channel_states()`
  - 支持 `set_panel_message()`
  - 支持 `get_session()`
  - 支持 `get_session_by_thread()`

### 自动化验证结果

- 已执行：`./.venv/Scripts/python.exe -m pytest 'tests' -q`
- 结果：`15 passed`
- 新增覆盖：
  - `tests/test_event_router.py`
  - `tests/test_panel_service.py`
- 已扩展覆盖：
  - `tests/test_session_store.py`
- 验收收敛后已追加定向验证：
  - `./.venv/Scripts/python.exe -m pytest 'tests/test_bot.py' 'tests/test_views.py' 'tests/test_panel_service.py' -q`
  - 结果：`8 passed`

### 需要人工验收的项目

1. `/panel` 是否能在真实 Discord 频道中打开 ephemeral 控制面板
   - 重点确认不依赖频道里的常驻消息
   - 重点确认不会每次操作都在频道里新增冗余消息

2. `工作区` 按钮与下拉是否符合使用预期
   - 重点确认默认工作区切换后，面板内容会立即更新
   - 重点确认未配置工作区时的提示是否足够清晰

3. `新会话` / `会话列表` / `Fork` 的实际交互体验
   - 重点确认 modal 与 select 的文案是否顺手
   - 重点确认 session 名冲突时的自动命名是否可接受
   - 重点确认切换后 active session 展示是否正确

4. `停止` 按钮在真实联调中的行为
   - 当前自动化测试只验证了 runtime state 与 `turn/interrupt` 调用链
   - 需要你在真实 `codex app-server` 运行中验证停止当前 turn 是否生效

5. bot 重启后的控制面板恢复
   - 重点确认重启后 `/panel` 仍可正常打开
   - 重点确认不再依赖旧的频道常驻 panel 消息

### 本轮验收重点

- 控制面板交互是否足够自然，不依赖额外命令记忆
- 会话管理动作是否全部围绕当前频道生效，没有串频道
- 面板文本信息是否足够明确：
  - 当前工作区
  - 当前 active session
  - 当前运行状态
- 真实 Discord 交互下，按钮、下拉、modal 是否稳定可用

### 风险点与特别说明

- 当前 `Phase 3` 已完成控制面板和会话动作，但还没有接入 `@bot` 文本聊天
- 当前 `停止` 依赖 `EventRouter` 记录到 active turn；真实联调仍需确认事件时序是否与单测一致
- 当前还没有审批 UI，因此 `requestApproval` 类场景仍属于后续 phase
- 当前还没有做完整启动配置样例与端到端 smoke 文档
- 当前主入口已经收敛为 `/panel` 打开的 ephemeral 控制面板，不再依赖频道常驻 panel 消息

### 建议你的人工验收方式

1. 在真实 Discord 频道中执行 `/panel`
2. 依次验证：
   - 工作区切换
   - 新建会话
   - 会话切换
   - fork
   - stop
3. 若发现问题，请在本文件继续记录：
   - 问题现象
   - 复现步骤
   - 预期行为
   - 实际行为
   - 影响范围

### 当前状态

- 状态：人工验收已完成
- 结论：Phase 3 已完成收敛，可进入 Phase 4

## Phase 3 人工验收结果

### 记录时间

- 2026-03-21

### 验收环境

- 配置文件：`config/gateway.toml`
- 本机 `codex` 启动项已按 Windows 环境调整为 `.cmd` 可执行入口
- `discord.sync_commands` 已开启
- `discord.allowed_guild_ids` 已配置测试 guild
- Discord Developer Portal 已开启 `Message Content Intent`

### 验收过程中的问题与修复

1. `codex` 子进程在 Windows 下无法通过 `bin = 'codex'` 启动
   - 现象：`uv run discord-codex-gateway --check` 报 `WinError 2`
   - 收敛：改为使用 Windows 实际可执行入口 `.cmd`

2. 指定 guild 中看不到 `/panel`
   - 现象：bot 在线，但输入 `/` 后命令列表中没有 `panel`
   - 原因：guild 同步前没有把全局命令复制到 guild
   - 收敛：同步逻辑改为 `copy_global_to(guild=...)` 后再 `sync(guild=...)`

3. 交互成功但控制台出现 `view is None` 异常
   - 现象：`工作区`、`会话列表`、`新会话` 等操作完成后，Discord 表面正常，但控制台持续报错
   - 收敛：`send_ephemeral()` 在 `view=None` 时不再向 Discord API 传递 `view`

4. 面板状态文本显示为字典
   - 现象：`Status` 显示为 `{'type': 'idle'}`
   - 收敛：`EventRouter` 对 runtime status 做了字符串规范化

5. 频道常驻 panel 方案不符合实际使用习惯
   - 现象：即使自动 pin，仍然需要跳转到旧消息才能点按钮，且会产生冗余消息
   - 收敛：主交互入口改为 `/panel` 打开 ephemeral 控制面板

### 验收通过项

- `/panel` 可以在真实 Discord guild 中稳定出现
- `/panel` 可直接打开 ephemeral 控制面板
- `工作区` 选择与切换行为正常
- `新会话` 创建行为正常
- `会话列表` 可正常展示当前频道 session
- 面板状态文本已显示为普通字符串，例如 `idle`
- 临时控制面板按钮可正常使用
- 频道内不再需要反复发送常驻 panel 消息

### 本轮结论

- Phase 3 人工验收通过
- 当前控制面板主入口已经收敛为 `/panel` + ephemeral 面板
- 当前未记录阻塞性问题，可进入 Phase 4

### 延期到下一阶段的项目

- `停止` 的正向路径联调延期到 Phase 4
  - 原因：当前尚未接入 `@bot` 文本聊天，缺少稳定制造 active turn 的真实入口
- 审批 UI 仍属于后续 phase


## Phase 4 交付记录

### 记录时间

- 2026-03-27

### 本轮交付内容

- 已实现 guild mention 与 DM 文本入口：
  - `src/gateway/mention_router.py`
  - guild 中仅在命中 bot mention 时转发
  - DM 中可直接转发
  - 无 active session 时回复引导信息并附带控制面板 view
  - active session 正在运行时拒绝并提示等待或先停止
- 已实现流式回复投影：
  - `src/gateway/stream_state.py`
  - 为每个 in-flight thread 绑定一条 Discord 回复消息
  - 消费 `turn/started`
  - 消费 `item/started`
  - 消费 `item/agentMessage/delta`
  - 消费 `item/completed`
  - 消费 `turn/completed`
  - 支持节流编辑与最终定稿
- 已将 bot 接入消息路由与面板恢复：
  - `src/gateway/bot.py`
  - 新增 `on_message`
  - 新增启动后 `restore_panels()` 调用
- 已将主运行时接入 Phase 4 组件：
  - `src/gateway/main.py`
  - 初始化 `StreamStateManager`
  - 初始化 `MentionRouter`
  - 将 app-server notification 同时接入 `EventRouter` 与 `StreamStateManager`
- 已补充 Phase 4 自动化测试：
  - `tests/test_mention_router.py`
  - `tests/test_stream_state.py`
  - `tests/test_bot.py`
  - `tests/test_event_router.py`

### 自动化验证结果

- 已执行：`./.venv/Scripts/python.exe -m pytest 'tests' -q`
- 结果：`29 passed`
- 已执行：`uv run 'discord-codex-gateway' --check`
- 结果：启动检查通过

### 需要人工验收的项目

1. guild 中的 `@bot hello` 是否能命中当前频道 active session
   - 重点确认没有 active session 时会给出控制面板引导
   - 重点确认不会误响应未 mention 的普通消息

2. DM 直连消息是否能正常进入 active session
   - 重点确认 DM 渠道也能正确绑定并继续已有 session

3. 流式回复的 Discord 展示体验
   - 重点确认回复消息会先出现占位文本
   - 重点确认 `item/agentMessage/delta` 会持续编辑同一条消息
   - 重点确认 `turn/completed` 后消息会以最终文本收敛

4. 正在运行中的 session 再次被 mention 时的提示
   - 重点确认不会重复发起并发 turn
   - 重点确认提示文案足够清晰

5. `停止` 的真实联调
   - 当前已有真实的 active turn 入口
   - 需要你在 Discord 中发起一轮对话后再点击 `停止` 验证正向链路

### 本轮验收重点

- guild mention / DM 触发边界是否符合你的使用习惯
- 流式编辑是否稳定，没有明显抖动或重复消息
- 无 active session 的引导路径是否自然
- 重连或 turn 失败时，错误是否能被用户看见

### 风险点与特别说明

- 当前 Phase 4 只实现文本消息与 agent message 流式投影
- 当前还没有审批 UI，因此 `requestApproval` 类事件仍不会在 Discord 中闭环
- 当前没有实现完整工具事件摘要渲染，例如命令输出、文件变更摘要
- 当前流式内容超过 Discord 单条消息限制时会做截断

### 当前状态

- 状态：待人工验收
- 结论：Phase 4 代码与自动化测试已完成，可开始真实 Discord 联调
