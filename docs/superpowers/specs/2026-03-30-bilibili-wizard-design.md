# 2026-03-30 Bilibili Wizard Design

## 1. Summary
把 `/bilibili` 从按钮堆叠页改成单页向导，让用户按“扫码登录 -> 识别账号 -> 加载收藏夹 -> 预览收藏视频 -> 同步到内容库”的顺序完成操作。

## 2. Goals / Non-goals

### Goals
- 页面默认只聚焦当前该做的一步。
- 每一步成功后自动解锁下一步。
- 页面直接显示账号、收藏夹、收藏视频预览和同步结果。
- 原始 JSON 不再占主视图，只保留为调试折叠区。
- 收藏夹下的视频可以先预览，再决定是否同步。

### Non-goals
- 这次不接字幕、ASR 或向量库。
- 这次不做多平台统一前端。
- 这次不引入新的前端框架或依赖。

## 3. Current State & Constraints
- 当前页面在 [services/api/routes/bilibili.py](D:/ProjectFile/codex_projects/cangshi/services/api/routes/bilibili.py) 中以内嵌 HTML/JS 方式输出。
- 当前已有接口支持二维码、登录轮询、连接保存、收藏夹同步、本地收藏夹读取和同步入库。
- 当前缺少“收藏夹下视频预览”接口。
- 当前环境不能自动安装前端依赖，且用户希望先把现有页面交互跑顺。
- 新装的 `frontend-design` 技能要在下次重启 Codex 后才能生效，本次实现仍需基于现有会话完成。

## 4. Requirements

### P0
- 页面改成四步向导。
- 每一步有明确状态：未开始、进行中、成功、失败。
- 登录成功后显示账号名称和连接状态。
- 加载收藏夹后显示收藏夹卡片列表。
- 选择收藏夹后显示该收藏夹下的视频预览列表。
- 同步完成后显示新增数、跳过数、总数和最近入库内容。

### P1
- 按钮要有 loading / disabled 状态，避免重复点击。
- 用户提示要用普通话，不直接抛机器字段。
- 原始结果收进调试区，默认折叠。

### P2
- 页面在同一屏内保留“返回内容库”入口。
- 选中收藏夹后能自动带出本地收藏夹 ID。

## 5. Design
- 保留现有 FastAPI 路由结构，但把页面交互改成“状态驱动”的单页向导。
- 新增一个收藏夹视频预览接口：根据本地收藏夹 ID 找到外部收藏夹，再读取前若干条视频做预览。
- 页面拆成四段：登录、收藏夹、视频预览、同步结果；只有前一步成功后，下一步才高亮可用。
- 原始结果保留为 `<details>` 调试区，避免干扰普通使用。

### Alternatives
1. 继续修补当前按钮页：改动少，但仍不适合人读，不推荐。
2. 单页向导式：范围适中，最适合当前目标，推荐。
3. 多页面拆分：结构更清楚，但当前阶段太重。

## 6. Acceptance Criteria
- 打开 `/bilibili` 后，能看到四步向导结构。
- 点击“生成二维码”后，页面会更新当前状态，而不是只有原始结果变化。
- 登录成功后，页面展示账号信息，并自动解锁收藏夹步骤。
- 加载收藏夹后，页面展示收藏夹卡片。
- 选择收藏夹后，页面展示视频预览列表。
- 同步后，页面展示人可读的同步摘要和最近入库内容。

## 7. Validation Strategy
- `conda run -n cangshi python -m py_compile services\api\routes\bilibili.py`
- `node --check docs\research\...抽取出的页面脚本...`
- 启动服务后验证 `/bilibili` 返回的 HTML 包含向导节点和交互脚本。
- 如果本机网络允许，验证二维码、收藏夹预览和同步接口都能返回可读结构。

## 8. Risks & Rollback
- 风险：当前环境访问 B 站接口会偶发 `WinError 10013`，可能影响真实联调。
- 风险：页面仍为单文件内嵌 HTML，改动时容易把结构和脚本弄乱。
- 回滚：保留现有接口结构，只回退页面模板与新增预览接口即可。

## 9. Open Questions
- None

## 10. References
- [services/api/routes/bilibili.py](D:/ProjectFile/codex_projects/cangshi/services/api/routes/bilibili.py)
- [docs/research/2026-03-30-bilibili-rag-reference.md](D:/ProjectFile/codex_projects/cangshi/docs/research/2026-03-30-bilibili-rag-reference.md)
