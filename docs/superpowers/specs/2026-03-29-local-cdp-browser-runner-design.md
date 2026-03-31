# Phase 2 Local CDP Browser Runner Design

## Summary

在 Windows 上用 Chrome 主 Profile 克隆出 `cangshi` 专用持久化 profile，并通过 CDP 驱动本地浏览器，完成带登录态的页面快照采集与入库闭环。

## Context

当前项目已经具备：
- FastAPI Web/API
- SQLite + FTS5 内容存储与搜索
- 导入任务与最近导入摘要
- `NullBrowserRunner` 抽象与 `/api/automation/*` 占位接口

Phase 2 的目标不是直接做完整站点爬虫，而是先建立一个可复用登录态、可验证、可扩展到 B 站/小红书/抖音的本地浏览器执行基线。

## Goals

- 在不新增 Python 依赖的前提下实现首个可用本地浏览器执行器
- 默认支持 `Chrome Default -> data/profiles/chrome-default-clone` 的专用 profile 克隆
- 通过 CDP 完成 `open_url_snapshot` 动作：打开页面、等待加载、读取标题/最终 URL/HTML/正文文本
- 将采集产物保存到 `data/raw` 和 `data/processed`
- 将采集结果转成现有 `item` 记录，形成搜索闭环
- 在 `/automation` 页面提供 profile 初始化与页面采集入口

## Non-goals

- 本阶段不实现多标签页编排、任务队列、远程节点、OpenClaw 适配
- 不直接操作用户正在使用的主 Chrome profile
- 不引入 Playwright、Selenium 或额外 WebSocket 第三方库
- 不实现站点级登录绕过、反爬绕过或复杂交互脚本

## Constraints

- 开发环境是 Windows + PowerShell
- 不能自动新增依赖安装；当前实现需基于现有 `fastapi`/`uvicorn` 和标准库
- 浏览器控制必须优先复用已有登录态
- profile 必须可回退，不能污染日常主浏览器数据

## Options Considered

### Option A: Chrome/Edge + CDP + 专用持久化 profile

推荐方案。
- 优点：最接近真实浏览器状态；最大化复用现有登录态；后续可迁移到 Linux/macOS；无需新增 Python 依赖
- 缺点：需要自己补一层轻量 CDP 调用能力

### Option B: Playwright persistent context

- 优点：API 更完整，后续自动化脚本更舒服
- 缺点：需要新增依赖与浏览器安装；当前阶段成本偏高

### Option C: 仅做 profile 启动器

- 优点：最快
- 缺点：还不能形成“执行器”闭环，价值不够

## Chosen Design

采用 Option A。

### 1. Browser Runtime Layer

新增 `LocalCdpBrowserRunner`，职责如下：
- 探测本机 Chrome/Edge 可执行文件
- 管理 `source profile -> dedicated profile` 克隆
- 为浏览器分配临时 remote debugging 端口
- 启动浏览器到目标 URL
- 调用 PowerShell CDP helper 脚本抓取页面信息
- 保存产物并返回结构化执行结果

### 2. CDP Helper Script

新增 `scripts/automation/Invoke-CdpSnapshot.ps1`。
它负责：
- 访问 `http://127.0.0.1:<port>/json/new?...`
- 找到对应 target 的 `webSocketDebuggerUrl`
- 用 `.NET ClientWebSocket` 连接 CDP
- 发送 `Runtime.evaluate` / `Page.enable` 等最小命令
- 轮询 `document.readyState`
- 返回 `title/url/html/text/readyState` 的 JSON

这样可以避免新增 Python WebSocket 依赖，同时保留可移植的 runner 边界。

### 3. Profile Strategy

默认源 profile：
- `Chrome Default`: `%LOCALAPPDATA%\Google\Chrome\User Data\Default`

默认目标 profile：
- `data/profiles/chrome-default-clone`

克隆规则：
- 复制用户数据目录到项目内专用目录
- 跳过 `Cache*`、`Code Cache`、`GPUCache`、`Singleton*`、`lockfile`、`DevToolsActivePort` 等易冲突文件
- 提供 `replace_existing` 选项做显式重建

### 4. Data Flow

`/api/automation/profiles/clone-default`
-> `LocalCdpBrowserRunner.ensure_profile()`
-> 克隆 profile

`/api/automation/collect`
-> `LocalCdpBrowserRunner.collect()`
-> 启动浏览器 + CDP 快照
-> 保存 `raw html` / `text excerpt` / `result json`
-> 构造 `ItemInput(source_type='browser_snapshot')`
-> 写入 `items`
-> 页面和 API 返回结果

### 5. UI/API Changes

`/api/automation/health`
- 返回 runner 类型、可用浏览器、默认 profile 状态

`/api/automation/profiles/clone-default`
- 初始化专用 profile

`/api/automation/collect`
- 参数：`platform`, `target_url`, `profile_name`, `browser`, `headless`, `limit`
- 返回：`status`, `item_count`, `artifacts`, `logs`, `error`, `item_id`, `title`, `url`

`/automation`
- 增加 profile 初始化表单
- 增加一键采集 B 站/小红书/抖音主页的按钮
- 展示最近一次执行结果与日志

## File Impact

- Create: `packages/automation/local_cdp_runner.py`
- Create: `scripts/automation/Invoke-CdpSnapshot.ps1`
- Modify: `packages/automation/browser_runner.py`
- Modify: `services/api/routes/automation.py`
- Modify: `services/api/main.py` if route wiring changes are needed
- Modify: `TODO.md`
- Modify: `plan.md` to reflect Phase 2 started

## Validation

- API health reports `local_cdp_runner` instead of `null_browser_runner`
- Clone endpoint creates `data/profiles/chrome-default-clone`
- Snapshot endpoint can open a logged-in target page and return non-empty title/url/html
- Snapshot result writes artifacts under `data/raw/automation` or `data/processed/automation`
- New snapshot item can be listed from `/api/items` and found via `/api/search`

## Risks

- 某些站点登录态在 profile 克隆后可能失效
- Chrome 若仍占用源 profile，某些数据库文件可能复制失败
- GUI 浏览器拉起与关闭在自动化验证里需要额外权限
- CDP helper 需要处理页面加载慢和 DevTools target 不稳定的问题

## Rollback

- runner 注入失败时回退到 `NullBrowserRunner`
- 删除 `data/profiles/chrome-default-clone` 可重建专用 profile
- `LocalCdpBrowserRunner` 与 route 改动可独立移除，不影响现有导入/搜索功能
