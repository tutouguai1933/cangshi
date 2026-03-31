# ARCHITECTURE

这份文档只回答三件事：

- 项目现在有哪些模块
- 模块之间怎么配合
- 为什么这样拆

## 1. 总体结构

`cangshi` 现在按 6 层理解最清楚。

### 1.1 Web / API 层

职责：
- 提供页面
- 提供接口
- 接收用户操作
- 展示同步、检索和问答结果

当前目录：
- `services/api/`

### 1.2 来源连接层

职责：
- 管理不同平台的登录方式
- 管理平台账号连接状态
- 拉取收藏夹和收藏内容

当前目录：
- `packages/connectors/bilibili/`
- `packages/connectors/xiaohongshu/`
- `packages/connectors/douyin/`

### 1.3 内容流水线层

职责：
- 把平台原始数据变成统一内容项
- 执行正文提取、字幕兜底、音频下载、ASR、切块

当前目录：
- `packages/connectors/`
- `packages/knowledge/`

### 1.4 知识库层

职责：
- 保存结构化业务数据
- 保存知识文档和切块
- 保存向量任务和问答会话
- 为全文搜索、语义检索和问答提供统一入口

当前目录：
- `packages/storage/`
- `packages/search/`
- `packages/knowledge/`

### 1.5 自动化执行层

职责：
- 管理浏览器 profile
- 调用本地 CDP
- 负责页面级采集和自动化动作

当前目录：
- `packages/automation/`
- `scripts/automation/`

### 1.6 运维与节点层

职责：
- 把本地能力迁移到 Linux / WSL / macOS
- 接入 OpenClaw 或其他远程执行节点

这层现在还没正式进入实现。

## 2. 关键模块职责

### `services/api/routes/bilibili.py`

负责 B 站登录、连接、收藏夹同步、视频预览、入库、知识补录和媒体处理接口。

### `services/api/routes/bilibili_ui.py`

负责输出 B 站单页向导页面，把登录、收藏夹、同步和知识入口收在一个页面里。

### `services/api/routes/xiaohongshu.py`

负责小红书登录、收藏内容预览和同步接口。

### `services/api/routes/douyin.py`

负责抖音登录、收藏视频预览和同步接口。

### `services/api/routes/items.py`

负责内容库工作台页面、内容状态筛选、批量检索、批量视频语音分析、进度查询和补分类接口。

### `services/api/routes/knowledge.py`

负责知识处理总览页、关键词检索、语义检索、ASR 任务和向量任务入口。

### `services/api/routes/chat.py`

负责问答页、问答接口和历史会话列表。

### `services/api/routes/ui_shell.py`

负责统一页面外壳、一级导航、纸感主题、进度条和可复用前端组件，让首页、内容库、知识页、问答页和分馆页保持同一套视觉语言。

### `packages/connectors/bilibili/media_pipeline.py`

负责 B 站真实音频下载、字幕兜底和媒体处理结果整理。

### `packages/knowledge/model_runtime.py`

负责统一 Hugging Face 镜像地址、项目内模型缓存路径、本地快照定位和离线运行开关。

### `packages/knowledge/asr_service.py`

负责本地 ASR 任务执行、转写回写和后续向量任务排队。

### `packages/knowledge/vector_service.py`

负责本地向量入库和语义检索，并优先从项目内本地快照加载向量模型。

### `packages/knowledge/content_library_batch_service.py`

负责内容库批量检索、批量视频语音分析、进度统计、暂停、继续和取消。

### `packages/knowledge/rag_service.py`

负责把语义检索结果整理成带出处的回答，并保存问答会话。

### `packages/storage/db.py`

负责 SQLite 初始化、旧库兼容迁移和索引创建。

### `packages/storage/item_repository.py`

负责统一内容项的读写和内容级去重。

### `packages/storage/knowledge_repository.py`

负责知识文档、切块和向量任务的读写。

### `packages/storage/media_repository.py`

负责音频资产和 ASR 任务的读写。

### `packages/storage/processing_repository.py`

负责批量处理任务的创建、进度更新、暂停、继续和取消状态持久化。

### `packages/storage/rag_repository.py`

负责问答会话的保存和读取。

### `scripts/prewarm_models.py`

负责第一次把 ASR 模型和向量模型拉到项目内缓存，避免真正使用时临时卡住。

## 3. 模块调用关系

普通知识检索：

```text
Web/API
  -> KnowledgeSearchService
  -> SQLite / FTS5
  -> 返回内容项和片段
```

语义检索：

```text
Web/API
  -> LocalVectorService
  -> sentence-transformers（项目内本地快照）
  -> ChromaDB
  -> 返回知识切块和来源
```

本地 ASR：

```text
Web/API
  -> LocalAsrService
  -> faster-whisper（项目内模型缓存）
  -> KnowledgeRepository / MediaRepository
  -> 生成转写文本和向量任务
```

问答：

```text
Web/API
  -> RagAnswerService
  -> LocalVectorService
  -> RagRepository
  -> 返回带出处的回答
```

如果涉及页面采集：

```text
Web/API
  -> Source Connector
  -> BrowserLoginSessionManager / LocalCdpBrowserRunner
  -> Content Pipeline
  -> Storage / Knowledge
```

## 4. 关键设计决定

### 决定 1：保留当前 FastAPI + SQLite 骨架

原因：
- 这部分已经可运行
- 没必要为重规划而推倒重来

### 决定 2：连接器和知识处理分离

原因：
- 平台差异大
- ASR、切块、向量、问答有共性
- 分开后更容易扩平台

### 决定 3：模型缓存统一落到项目目录里

原因：
- Windows 本机默认缓存路径不稳定，调试也不直观
- 统一到 `data/processed/models/` 后，预热、运行、迁移都更容易管理

### 决定 4：预热和运行分成两条模型路径

原因：
- 预热阶段允许首次下载
- 运行阶段强制本地快照和离线模式
- 这样既能首次拉模型，也能保证后续执行稳定

### 决定 5：数据库初始化先迁移，再建索引

原因：
- 现有用户库里有历史表结构
- 如果先建依赖新字段的索引，旧库会直接启动失败

### 决定 6：OpenClaw 仍然只放在执行层

原因：
- 避免把业务核心绑在远程节点上
- 本地模式必须一直可用

### 决定 7：前端页面统一走一个共享外壳

原因：
- 首页、知识页、问答页和分馆页原本风格割裂
- 统一外壳后，用户更容易理解当前在“总馆”还是“分馆”
- 后续新增页面时不需要再各自重写一套样式


### 决定 8：本地运行产物统一留在 `data/`，并默认不进仓库

原因：
- 数据库、模型缓存、向量库、浏览器登录态都属于本地运行状态，不适合上传到 GitHub
- 统一放到 `data/` 下面后，清理、备份、迁移和忽略规则都更清楚
- 仓库里只保留源码、脚本、文档和空目录占位，更适合协作和公开发布

## 5. 当前一句话总结

`cangshi` 现在已经从“多平台收藏采集器”进一步长成了“带本地模型缓存、真实语义检索和真实问答闭环的收藏知识库底座”。