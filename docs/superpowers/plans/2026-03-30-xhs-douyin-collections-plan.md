# XHS And Douyin Collections Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为小红书和抖音补上完整收藏闭环，包括独立登录页、登录态保存、收藏与收藏夹读取、预览和同步入库。

**Architecture:** 继续复用现有 `source_connections`、`source_collections`、`sync_jobs`、`items`。登录方式统一使用“专用浏览器 profile + 登录状态检测”，平台读取逻辑拆到各自 connector service，页面保持单页向导。

**Tech Stack:** FastAPI、原生 HTML/JS、SQLite、现有 Local CDP 浏览器执行器

---

### Task 1: 抽出共享浏览器登录会话层

**Files:**
- Create: `packages/connectors/browser_sessions.py`
- Modify: `packages/automation/local_cdp_runner.py`
- Test: `tests/test_browser_sessions.py`

- [ ] **Step 1: 写会话层测试**

验证点：
- 可以根据平台名生成专用 profile 名称
- 可以为平台返回默认登录 URL
- 可以返回“启动浏览器登录”和“检测登录状态”需要的结果结构

- [ ] **Step 2: 实现共享浏览器登录会话层**

最小结构应包含：
- `BrowserLoginSessionManager`
- `launch_login_browser(platform, profile_name, login_url)`
- `build_connection_payload(platform, account_name, session_payload, profile_path)`

- [ ] **Step 3: 让现有 CDP 执行器支持“打开登录页”模式**

要求：
- 不改变现有快照模式
- 为登录模式返回浏览器路径、profile 路径、目标 URL、端口等信息

- [ ] **Step 4: 运行测试**

Run:

```powershell
conda run -n cangshi python -m unittest tests.test_browser_sessions -v
```

Expected:

```text
通过
```

### Task 2: 实现小红书 connector service

**Files:**
- Create: `packages/connectors/xiaohongshu/service.py`
- Test: `tests/test_xiaohongshu_service.py`

- [ ] **Step 1: 写小红书 service 契约测试**

覆盖：
- 登录状态检测结果结构
- 收藏内容列表结构
- 收藏夹 / 合集列表结构
- 收藏夹预览结构

- [ ] **Step 2: 实现最小 service 边界**

至少包含：
- `detect_login(profile_path | cookies)`
- `list_saved_items(...)`
- `list_collections(...)`
- `preview_collection_items(...)`

- [ ] **Step 3: 定义统一输出字段**

收藏内容统一输出：
- `external_id`
- `title`
- `url`
- `author`
- `summary`
- `saved_at`
- `cover`

收藏夹统一输出：
- `external_id`
- `name`
- `item_count`
- `description`

- [ ] **Step 4: 运行测试**

Run:

```powershell
conda run -n cangshi python -m unittest tests.test_xiaohongshu_service -v
```

Expected:

```text
通过
```

### Task 3: 实现小红书登录页与接口

**Files:**
- Create: `services/api/routes/xiaohongshu.py`
- Create: `services/api/routes/xiaohongshu_ui.py`
- Modify: `services/api/main.py`
- Test: `tests/test_xiaohongshu_routes.py`

- [ ] **Step 1: 写接口与页面测试**

覆盖：
- `/xiaohongshu` 页面返回 200
- 登录启动接口返回可读结果
- 登录检测接口返回结构化状态
- 收藏同步、预览、入库接口返回结构化结果

- [ ] **Step 2: 实现路由接口**

至少包含：
- `/xiaohongshu`
- `/api/xiaohongshu/login/start`
- `/api/xiaohongshu/login/check`
- `/api/xiaohongshu/connections`
- `/api/xiaohongshu/connections/{id}/sync`
- `/api/xiaohongshu/collections/{id}/preview-items`
- `/api/xiaohongshu/collections/{id}/sync-items`

- [ ] **Step 3: 实现单页向导 UI**

页面步骤：
- 启动登录浏览器
- 检测并保存连接
- 加载收藏与收藏夹
- 预览
- 同步到内容库

- [ ] **Step 4: 注册路由并运行测试**

Run:

```powershell
conda run -n cangshi python -m unittest tests.test_xiaohongshu_routes -v
```

Expected:

```text
通过
```

### Task 4: 实现抖音 connector service

**Files:**
- Create: `packages/connectors/douyin/service.py`
- Test: `tests/test_douyin_service.py`

- [ ] **Step 1: 写抖音 service 契约测试**

覆盖：
- 登录状态检测结果结构
- 收藏内容列表结构
- 收藏夹 / 合集列表结构
- 收藏夹预览结构

- [ ] **Step 2: 实现最小 service 边界**

至少包含：
- `detect_login(profile_path | cookies)`
- `list_saved_items(...)`
- `list_collections(...)`
- `preview_collection_items(...)`

- [ ] **Step 3: 对齐统一输出字段**

要求与小红书 service 保持同一组字段，方便后续入库。

- [ ] **Step 4: 运行测试**

Run:

```powershell
conda run -n cangshi python -m unittest tests.test_douyin_service -v
```

Expected:

```text
通过
```

### Task 5: 实现抖音登录页与接口

**Files:**
- Create: `services/api/routes/douyin.py`
- Create: `services/api/routes/douyin_ui.py`
- Modify: `services/api/main.py`
- Test: `tests/test_douyin_routes.py`

- [ ] **Step 1: 写接口与页面测试**

覆盖：
- `/douyin` 页面返回 200
- 登录启动接口返回可读结果
- 登录检测接口返回结构化状态
- 收藏同步、预览、入库接口返回结构化结果

- [ ] **Step 2: 实现路由接口**

至少包含：
- `/douyin`
- `/api/douyin/login/start`
- `/api/douyin/login/check`
- `/api/douyin/connections`
- `/api/douyin/connections/{id}/sync`
- `/api/douyin/collections/{id}/preview-items`
- `/api/douyin/collections/{id}/sync-items`

- [ ] **Step 3: 实现单页向导 UI**

要求与 B 站、小红书保持同一交互节奏，但保留平台独立文案和状态提示。

- [ ] **Step 4: 注册路由并运行测试**

Run:

```powershell
conda run -n cangshi python -m unittest tests.test_douyin_routes -v
```

Expected:

```text
通过
```

### Task 6: 接入统一入库与结果页

**Files:**
- Modify: `packages/storage/item_repository.py`
- Modify: `services/api/routes/items.py`
- Modify: `packages/enrichment/rules.py`
- Test: `tests/test_platform_collection_sync.py`

- [ ] **Step 1: 写入库层测试**

覆盖：
- 小红书内容可入库
- 抖音内容可入库
- 重复同步不重复入库

- [ ] **Step 2: 为两个平台补入库映射**

要求：
- 定义平台专属 `source_type`
- 映射标题、链接、作者、摘要、保存时间、原始载荷

- [ ] **Step 3: 在同步结果页中显示平台来源**

让 `/items` 能直接区分小红书、抖音、B 站内容。

- [ ] **Step 4: 运行测试**

Run:

```powershell
conda run -n cangshi python -m unittest tests.test_platform_collection_sync -v
```

Expected:

```text
通过
```

### Task 7: 文档、总回归与人工验证准备

**Files:**
- Modify: `CONTEXT.md`
- Modify: `README.md`
- Modify: `ARCHITECTURE.md`

- [ ] **Step 1: 更新文档**

补充：
- 新页面入口
- 新登录方式
- 两个平台当前支持范围

- [ ] **Step 2: 做总代码检查**

Run:

```powershell
conda run -n cangshi python -m py_compile services\api\routes\xiaohongshu.py services\api\routes\xiaohongshu_ui.py services\api\routes\douyin.py services\api\routes\douyin_ui.py packages\connectors\xiaohongshu\service.py packages\connectors\douyin\service.py packages\connectors\browser_sessions.py
```

Expected:

```text
通过
```

- [ ] **Step 3: 做页面返回检查**

Run:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run_dev.ps1
```

人工检查：
- `http://127.0.0.1:8000/xiaohongshu`
- `http://127.0.0.1:8000/douyin`

- [ ] **Step 4: 做本机人工验证**

用户验证：
- 小红书登录 -> 收藏读取 -> 预览 -> 同步
- 抖音登录 -> 收藏读取 -> 预览 -> 同步
