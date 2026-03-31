# 小红书与抖音收藏闭环设计

## 1. Summary

在现有 `cangshi` 骨架上新增小红书与抖音的完整收藏闭环：独立登录页、浏览器登录态保存、收藏内容与收藏夹读取、预览、同步到内容库。

这样做的意义是把 B 站已经跑通的一条线扩成“多平台收藏知识库”的真正起点，而不是继续停留在单平台验证。

## 2. Goals / Non-goals

### Goals

- 支持小红书独立登录页 `/xiaohongshu`
- 支持抖音独立登录页 `/douyin`
- 支持“启动专用浏览器登录 -> 检测已登录并保存连接”
- 支持读取“收藏过的内容列表”和“自己创建的收藏夹 / 合集”
- 支持预览收藏内容后再同步到现有 `items` 内容库
- 继续复用现有 `source_connections`、`source_collections`、`sync_jobs`、`items`
- 保持 Windows 优先，可为后续 Linux / WSL 迁移保留清晰边界

### Non-goals

- 不做点赞内容获取
- 不接入 App 私有接口
- 不做评论抓取、字幕提取、向量化、问答
- 不做完整的 Playwright 全量重构
- 不在这一阶段做多账号调度、代理池和反检测专项优化

## 3. Current State & Constraints

### Current State

- 已有 B 站完整闭环：登录、连接落库、收藏夹同步、预览、同步到内容库
- 已有浏览器自动化边界：`packages/automation/local_cdp_runner.py`
- 已有来源模型与仓储：`packages/core/models.py`、`packages/storage/source_repository.py`
- 已有单页向导经验：`services/api/routes/bilibili.py`、`services/api/routes/bilibili_ui.py`

### Constraints

- 当前优先 Windows 环境
- 用户接受“网页端可见收藏”范围
- 用户希望每个平台都有独立登录页，交互上类似 B 站
- 小红书和抖音不适合依赖 B 站那种公开二维码登录接口
- 必须先走浏览器登录态保存，再做后续收藏读取

## 4. Requirements

### Functional Requirements

#### P0

- 小红书、抖音分别有独立向导页
- 登录页支持启动专用浏览器窗口并引导用户完成登录
- 页面支持“检测当前专用浏览器是否已登录”
- 登录成功后可创建 `source_connections` 记录
- 能读取收藏内容列表
- 能读取用户创建的收藏夹 / 合集列表
- 能预览选中的收藏夹 / 合集下的内容
- 能把预览内容同步到 `items`
- 重复同步时不重复入库

#### P1

- 页面清楚展示当前步骤、状态、错误信息
- 页面支持读取最近连接并继续流程
- 同步完成后显示新增数、跳过数、最近入库内容
- 为两个平台分别记录最近同步任务

#### P2

- 为后续扩展其它平台抽出共享浏览器登录状态管理
- 为后续内容提取流水线保留平台级 service 边界

### Non-functional Requirements

- 不依赖第三方二维码图片服务
- 尽量少改现有数据库结构
- 保持失败可见，不允许静默失败
- 新增前端流程必须可做真实页面验证，不只做接口验证

## 5. Design

### Overall Approach

整体沿用 B 站已经验证过的模式，但把“登录”换成浏览器登录态模型：

1. 每个平台有自己的单页向导
2. 页面调用后端启动该平台的专用浏览器 profile
3. 用户在真实浏览器里扫码或登录
4. 页面点“检测已登录并保存连接”
5. 后端通过页面特征、Cookie 或本地浏览器上下文判断登录状态
6. 登录成功后读取收藏内容和收藏夹
7. 预览后同步到现有内容库

### Key Decisions

#### 决定 1：界面学 B 站，登录技术学 MediaCrawler

原因：

- 用户已经接受 B 站式独立登录页体验
- GitHub 上更成熟的方案对小红书、抖音都是浏览器自动化保存登录态
- 这样最适合接到现有 `LocalCdpBrowserRunner`

#### 决定 2：继续复用现有来源模型，不另起数据库表

原因：

- `source_connections` 已能表达平台连接
- `source_collections` 已能表达收藏夹 / 合集
- `sync_jobs` 已能表达同步任务
- `items` 已能承接同步结果

#### 决定 3：平台服务分开，登录会话基础能力共享

原因：

- 小红书和抖音页面结构不同，读取逻辑不能硬合并
- 但浏览器启动、profile 管理、登录状态检测可以共享
- 这样既不耦死，也不会两边重复造轮子

### Alternatives

#### 方案 A：每个平台都直接找公开登录接口

- 优点：流程最像 B 站
- 缺点：现实上不稳，也不适合小红书和抖音

#### 方案 B：统一登录中心，一个页面处理所有平台

- 优点：界面更统一
- 缺点：当前阶段抽象过早，复杂度偏高

#### 方案 C：平台独立页面 + 共享浏览器登录基础能力

- 优点：最贴近现有代码，也最容易逐个平台验证
- 缺点：初期会有两个页面

推荐采用方案 C。

### Impact Scope

- 新增平台服务层：
  - `packages/connectors/xiaohongshu/`
  - `packages/connectors/douyin/`
- 新增共享浏览器登录会话层：
  - `packages/connectors/browser_sessions.py`
- 新增平台页面与接口：
  - `services/api/routes/xiaohongshu.py`
  - `services/api/routes/xiaohongshu_ui.py`
  - `services/api/routes/douyin.py`
  - `services/api/routes/douyin_ui.py`
- 修改应用入口：
  - `services/api/main.py`

## 6. Acceptance Criteria

- 打开 `/xiaohongshu` 时能看到单页向导
- 打开 `/douyin` 时能看到单页向导
- 两个平台都能启动专用浏览器登录窗口
- 登录完成后，页面能检测登录成功并保存连接
- 两个平台都能获取收藏内容列表
- 两个平台都能获取收藏夹 / 合集列表
- 选择收藏夹 / 合集后，页面能预览内容
- 同步完成后，`/items` 能看到对应平台的新内容
- 重复同步相同内容时，不重复入库
- 登录失败、未登录、收藏为空、同步失败时，页面会显示明确提示

## 7. Validation Strategy

- 语法检查：
  - `conda run -n cangshi python -m py_compile services\api\routes\xiaohongshu.py services\api\routes\xiaohongshu_ui.py services\api\routes\douyin.py services\api\routes\douyin_ui.py`
- 页面返回检查：
  - 访问 `/xiaohongshu`
  - 访问 `/douyin`
- 关键交互检查：
  - 按钮节点存在
  - 前端脚本可解析
  - 登录、加载收藏、预览、同步的状态会变化
- 仓储与同步测试：
  - 新增 connector/service 测试
  - 新增 UI 返回与接口契约测试
- 人工验证：
  - 用户在本机完成一次小红书收藏同步
  - 用户在本机完成一次抖音收藏同步

## 8. Risks & Rollback

### Risks

- 小红书网页端收藏入口不稳定
- 抖音网页端收藏页可能需要更严格的登录态判断
- 页面结构变化会影响采集逻辑
- 浏览器登录态保存与检测可能出现平台差异

### Rollback

- 新功能以新路由、新 service 为主，不破坏现有 B 站流程
- 若平台闭环不稳定，可暂时隐藏 `/xiaohongshu` 或 `/douyin` 入口
- 同步逻辑失败不会影响已有 `items`

## 9. Open Questions

None

## 10. References

- MediaCrawler: https://github.com/NanmiCoder/MediaCrawler
- MediaCrawler README: https://raw.githubusercontent.com/NanmiCoder/MediaCrawler/main/README.md
- XHS-Downloader: https://github.com/JoeanAmier/XHS-Downloader
