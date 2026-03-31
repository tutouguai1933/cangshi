# Bilibili Wizard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 `/bilibili` 改成单页向导，让用户顺着完成扫码、收藏夹选择、视频预览和同步。

**Architecture:** 保留现有 FastAPI 路由结构，但新增一个“收藏夹视频预览”接口，并把页面改成状态驱动的四步向导。页面仍然用服务端输出 HTML 和原生 JS，不引入新依赖。

**Tech Stack:** FastAPI、原生 HTML/CSS/JavaScript、现有 BilibiliService、SQLite 仓储

---

### Task 1: 补收藏夹视频预览接口

**Files:**
- Modify: `services/api/routes/bilibili.py`

- [ ] 增加根据本地 `collection_id` 读取收藏夹前若干视频的接口。
- [ ] 返回结构里包含收藏夹信息、视频列表、数量和预览限制。
- [ ] 保持接口返回字段简单稳定，方便前端直接渲染。

### Task 2: 重做单页向导结构

**Files:**
- Modify: `services/api/routes/bilibili.py`

- [ ] 把页面拆成四步：扫码登录、加载收藏夹、预览收藏视频、同步到内容库。
- [ ] 每一步都有状态文本和说明，不再只靠原始结果区。
- [ ] 原始结果改成默认折叠的调试区。

### Task 3: 补前端交互状态

**Files:**
- Modify: `services/api/routes/bilibili.py`

- [ ] 增加统一状态对象和按钮 loading / disabled 逻辑。
- [ ] 每一步成功后自动解锁下一步。
- [ ] 选择收藏夹后自动请求视频预览并更新界面。
- [ ] 同步成功后直接刷新结果摘要和最近内容入口。

### Task 4: 验证与记录

**Files:**
- Modify: `CONTEXT.md`
- Modify: `TODO.md`
- Modify: `README.md`

- [ ] 运行 `conda run -n cangshi python -m py_compile services\api\routes\bilibili.py`
- [ ] 抽取页面脚本并运行 `node --check`
- [ ] 启动服务后验证 `/bilibili` 返回页面包含四步向导、视频预览区、调试折叠区
- [ ] 更新项目记录，说明页面已切换为向导式交互
