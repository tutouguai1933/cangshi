# Local CDP Browser Runner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 用 Windows 本地 Chrome 专用持久化 profile + CDP 替换 `NullBrowserRunner`，打通 profile 克隆、页面快照采集、产物落盘与入库闭环。

**Architecture:** Python 侧负责 runner 编排、profile 克隆、产物保存和 item 入库；PowerShell helper 负责最小 CDP 通信和页面快照。FastAPI route 暴露 health/profile/collect 页面与 API。

**Tech Stack:** Python 3.11, FastAPI, SQLite, PowerShell, Chrome CDP, .NET ClientWebSocket

---

### Task 1: 实现本地 CDP runner 核心

**Files:**
- Create: `packages/automation/local_cdp_runner.py`
- Modify: `packages/automation/browser_runner.py`

- [ ] 定义 `BrowserProfile`/`CollectRequest`/`CollectResult` 需要的新字段，确保 collect 结果可带回 `item_id`, `title`, `url`, `artifacts`, `logs`
- [ ] 在 `local_cdp_runner.py` 中实现浏览器可执行文件探测、remote debugging 端口分配、profile 路径解析、浏览器进程启动与等待逻辑
- [ ] 实现 `ensure_profile()`，支持从 Chrome Default 克隆到 `data/profiles/chrome-default-clone`，并跳过易冲突缓存/锁文件
- [ ] 实现 `collect()`，调用 PowerShell helper 获取 `title/url/html/text` 并保存结构化结果
- [ ] 保持 `NullBrowserRunner` 作为回退实现，不破坏现有接口契约

### Task 2: 实现 PowerShell CDP helper

**Files:**
- Create: `scripts/automation/Invoke-CdpSnapshot.ps1`

- [ ] 实现 `json/new` 打开目标页、按 URL/target 识别 webSocketDebuggerUrl 的逻辑
- [ ] 用 `System.Net.WebSockets.ClientWebSocket` 建立 CDP 连接
- [ ] 实现最小消息发送/接收与 `Runtime.evaluate` helper
- [ ] 轮询 `document.readyState`，超时后仍返回当前可获取页面信息
- [ ] 输出统一 JSON，字段至少包含 `status`, `title`, `url`, `html`, `text`, `logs`, `error`

### Task 3: 接入 API 和页面

**Files:**
- Modify: `services/api/routes/automation.py`
- Modify: `services/api/main.py` if needed

- [ ] 用 `LocalCdpBrowserRunner` 替换默认 `NullBrowserRunner`
- [ ] 新增 `POST /api/automation/profiles/clone-default`
- [ ] 扩展 `GET /api/automation/health` 返回浏览器和 profile 状态
- [ ] 扩展 `POST /api/automation/collect`，将快照结果落成 `browser_snapshot` item
- [ ] 重写 `/automation` 页面，提供 profile 初始化、平台快捷按钮、结果日志展示

### Task 4: 同步项目文档与待办

**Files:**
- Modify: `TODO.md`
- Modify: `plan.md`

- [ ] 标记 Phase 2 已进入本地浏览器执行器实现
- [ ] 记录当前范围：只做快照采集，不做复杂站点脚本
- [ ] 记录已知风险：克隆 profile 可能需要重新登录、GUI 验证依赖本机权限

### Task 5: 验证

**Files:**
- No code changes required unless修复验证中发现的问题

- [ ] 启动开发服务：`powershell -ExecutionPolicy Bypass -File .\scripts\run_dev.ps1`
  Expected: Uvicorn 正常启动，无 import error
- [ ] 验证 `GET http://127.0.0.1:8000/api/automation/health`
  Expected: `runner` 为 `local_cdp_runner`，包含可用浏览器信息
- [ ] 调用 `POST http://127.0.0.1:8000/api/automation/profiles/clone-default`
  Expected: 生成 `data/profiles/chrome-default-clone`
- [ ] 调用 `POST http://127.0.0.1:8000/api/automation/collect`，目标可先用 `https://www.bilibili.com/`
  Expected: 返回非空 `title/url`，并写入 artifacts
- [ ] 验证 `/api/items` 和 `/api/search?q=Bilibili` 或页面标题关键词
  Expected: 能看到新生成的 `browser_snapshot` item
