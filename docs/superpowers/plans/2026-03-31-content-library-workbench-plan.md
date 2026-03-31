# Content Library Workbench Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把内容库升级成一个能看状态、能批量处理、能稳定筛选的工作台。

**Architecture:** 在现有 `items / knowledge / media` 三层数据上补一层“内容处理任务”状态与批量控制，不重做知识链路。前端继续复用统一页面外壳，把内容列表、状态、批量操作和任务进度收在同一页里。

**Tech Stack:** FastAPI、SQLite、现有 Item/Knowledge/Media 仓储、前端原生 HTML/JS

---

### Task 1: 内容状态与批量任务数据模型

**Files:**
- Modify: `packages/core/models.py`
- Modify: `packages/storage/db.py`
- Create: `packages/storage/processing_repository.py`
- Test: `tests/test_storage_processing_repository.py`

- [ ] 定义批量处理任务的数据结构和状态字段。
- [ ] 新增 SQLite 表，保存批量任务、进度、暂停/取消状态和筛选快照。
- [ ] 补仓储层的创建、查询、更新、暂停、取消方法。
- [ ] 补测试，覆盖创建、状态流转和进度更新。

### Task 2: 内容状态聚合与自动分类补全

**Files:**
- Modify: `packages/storage/item_repository.py`
- Create: `packages/core/classification.py`
- Test: `tests/test_item_repository_status.py`
- Test: `tests/test_classification.py`

- [ ] 为内容列表聚合“已检索 / 未检索 / 已转写 / 未转写 / 向量状态”。
- [ ] 修复平台筛选逻辑，确保 `bilibili` 等平台筛选稳定可用。
- [ ] 新增本地规则分类器，基于平台、来源类型和标题关键词补分类与标签。
- [ ] 为历史内容补“推荐分类 / 推荐标签”回填入口。
- [ ] 补测试，覆盖状态聚合、筛选和分类规则。

### Task 3: 批量处理执行服务

**Files:**
- Create: `packages/knowledge/batch_processing_service.py`
- Modify: `packages/knowledge/asr_service.py`
- Modify: `packages/knowledge/vector_service.py`
- Test: `tests/test_batch_processing_service.py`

- [ ] 新增批量进入知识检索和批量视频语音分析两个任务入口。
- [ ] 用后台线程执行批量任务，并按条更新进度。
- [ ] 支持暂停、继续、取消。
- [ ] 批量任务默认只处理当前筛选结果，跳过已经完成的内容。
- [ ] 补测试，覆盖运行、暂停、取消和进度更新。

### Task 4: 内容库页面与接口工作台化

**Files:**
- Modify: `services/api/routes/ui_shell.py`
- Modify: `services/api/routes/items.py`
- Modify: `services/api/main.py`
- Test: `tests/test_items_routes.py`

- [ ] 顶部导航增加内容库 tab，并设为独立激活项。
- [ ] 内容库列表增加状态标识、分类展示和推荐标签展示。
- [ ] 新增状态筛选：全部 / 未检索 / 已检索 / 视频未转写 / 视频已转写 / 向量处理中。
- [ ] 新增批量按钮：全部检索、全部视频语音分析、暂停、继续、取消。
- [ ] 页面展示真实进度条和当前任务摘要。
- [ ] 补接口和页面测试，验证返回 HTML、状态节点和筛选结果。

### Task 5: 文档、回归测试与页面验证

**Files:**
- Modify: `CONTEXT.md`
- Modify: `README.md`
- Modify: `ARCHITECTURE.md`

- [ ] 更新当前进度、运行方式和模块职责。
- [ ] 运行完整单元测试。
- [ ] 启动本地服务，验证 `/items` 页面、筛选、批量按钮和进度节点。
- [ ] 做一次代码审查，确认没有高优先级问题。
