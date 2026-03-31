# Bilibili Favorite Items Sync Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把已登录的 B 站收藏夹视频同步进现有内容库，并在页面上直接看见同步结果和最近入库内容。

**Architecture:** 继续复用现有 `source_connections`、`source_collections`、`sync_jobs` 和 `items` 结构，不新建第二套知识库模型。后端负责去重入库和产出同步摘要，页面负责展示同步结果、最近内容和可点击入口。

**Tech Stack:** FastAPI、SQLite、现有 Item/Source/Sync 仓储、BilibiliService

---

### Task 1: 补齐同步结果查询能力

**Files:**
- Modify: `packages/storage/item_repository.py`
- Modify: `packages/storage/sync_repository.py`
- Test: `tests/test_storage_source_sync.py`

- [ ] 新增按平台与来源类型读取最近内容的方法，供同步结果页面直接复用
- [ ] 新增读取某个收藏夹最近同步任务的方法，避免页面自己拼接筛选逻辑
- [ ] 用现有测试文件补一条最小回归，确认新增查询不会破坏原有仓储行为

### Task 2: 补 B 站同步接口的结果摘要

**Files:**
- Modify: `services/api/routes/bilibili.py`

- [ ] 在同步收藏夹视频接口里返回新增数、跳过数、总视频数
- [ ] 返回最近入库的几条内容，方便页面直接显示
- [ ] 返回最近一次同步任务，方便页面展示同步状态
- [ ] 保持重复同步不重复入库

### Task 3: 补 B 站页面的可见结果

**Files:**
- Modify: `services/api/routes/bilibili.py`

- [ ] 在页面中增加“本地收藏夹列表”和“最近同步结果”展示区域
- [ ] 点击查看本地收藏夹后，可以直接看到本地收藏夹 ID、名称、内容数和状态
- [ ] 同步视频后，页面直接显示新增条数、跳过条数和最近入库内容链接
- [ ] 从结果里可以一键跳到 `/items` 和单条内容详情页

### Task 4: 验证与文档同步

**Files:**
- Modify: `CONTEXT.md`
- Modify: `TODO.md`
- Modify: `README.md`

- [ ] 运行 `conda run -n cangshi python -m py_compile services\\api\\main.py services\\api\\routes\\bilibili.py packages\\storage\\item_repository.py packages\\storage\\sync_repository.py tests\\test_storage_source_sync.py`
- [ ] 启动本地服务后验证 `/bilibili`、`/api/bilibili/connections`、`/api/bilibili/connections/{id}/collections`
- [ ] 如果本机网络允许，再验证 `POST /api/bilibili/collections/{id}/sync-items`
- [ ] 更新项目记录，说明这一阶段已经能把收藏夹视频写入内容库并看到结果
