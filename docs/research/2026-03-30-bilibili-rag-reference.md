# `via007/bilibili-rag` 参考结论

参考仓库：
- https://github.com/via007/bilibili-rag

本次调研重点不是“照抄一个 B 站项目”，而是提炼哪些思路适合升级成 `cangshi` 的跨平台知识库方案。

## 1. 这个项目真正解决了什么

它把“B 站收藏夹”做成了一条完整链路：

1. 扫码登录
2. 拉取收藏夹与视频列表
3. 尝试拿到视频正文内容
4. 把正文切块并写入向量库
5. 在前端做检索和问答

这说明它不是单纯的“采集器”，而是一个完整的“来源连接器 + 内容处理 + RAG”闭环。

## 2. 值得继承的思路

### 2.1 扫码登录比浏览器 profile 克隆更适合做产品主路径

在 `app/routers/auth.py` 和 `app/services/bilibili.py` 里，项目通过 B 站登录二维码拿到 cookie，再把会话持久化。

这条路径有两个优点：

- 对用户来说更明确，知道自己现在是否已登录
- 对系统来说更稳定，不依赖浏览器 profile 是否被锁定

对 `cangshi` 的启发：

- B 站优先走“扫码/API 登录”
- 小红书、抖音这类没有稳定开放登录接口的平台，再走“专用浏览器 profile + CDP”

### 2.2 平台专属服务层非常重要

`app/services/bilibili.py` 把收藏夹、视频信息、字幕、音频、移动收藏等都收口到一个 B 站服务里。

对 `cangshi` 的启发：

- 每个平台都应该有自己的连接器
- 不要把平台差异直接写死在通用业务层里

### 2.3 内容提取必须有降级链路

`app/services/content_fetcher.py` 的核心价值不在“用了 ASR”，而在它有清晰的降级顺序。

示例：

- 先尝试更强内容来源
- 不行就降级到更弱来源
- 最后至少保留标题和简介

对 `cangshi` 的启发：

- 不同平台内容来源不同，但都应该统一成“来源优先级链路”
- 这样内容提取失败时，知识库仍然能保留最基础可搜索内容

### 2.4 数据库存储和向量存储要分开

`bilibili-rag` 里有 SQLite，也有 ChromaDB。

对 `cangshi` 的启发：

- 结构化业务数据继续放 SQLite / PostgreSQL
- RAG 检索单独放向量索引
- 不要让业务模型和向量模型混成一层

### 2.5 问答前先做简单路由是对的

`app/routers/chat.py` 不是所有问题都直接走向量检索，而是先区分：

- 闲聊
- 清单问题
- 总结问题
- 具体检索问题

对 `cangshi` 的启发：

- 后续统一问答入口时，也应该先做问题路由
- 这样能减少不必要的向量调用

## 3. 不适合直接照搬的地方

### 3.1 它是单平台设计

它的数据模型和路由命名都围绕 B 站展开。

这对 `cangshi` 不够，因为 `cangshi` 的目标是多平台收藏知识库。

### 3.2 它把“视频内容”当成默认对象

`cangshi` 后续不仅会有视频，还会有：

- 网页
- 图文
- 笔记
- 书签
- 页面快照

所以 `cangshi` 的主模型不能直接等于“视频模型”。

### 3.3 它的前端和依赖更重

它用了独立 Next.js 前端和较完整的 RAG 依赖。

`cangshi` 现在仍应保留“Windows 先跑通”的策略，不应该立刻为了前端而推翻现有骨架。

## 4. 对 `cangshi` 的直接结论

`cangshi` 下一阶段最合理的路线不是继续堆“快照采集”，而是：

1. 先把 B 站做成完整闭环
2. 用扫码登录替代“仅靠 clone profile”
3. 加入“内容提取 -> 切块 -> 向量检索 -> 问答”
4. 再抽象成跨平台连接器

## 5. 建议继承的模块边界

建议映射关系：

- `bilibili-rag/auth` -> `cangshi` 的 `source_connection` / `auth_session`
- `bilibili-rag/favorites` -> `cangshi` 的 `connectors/bilibili`
- `bilibili-rag/content_fetcher` -> `cangshi` 的 `content_pipeline`
- `bilibili-rag/rag` -> `cangshi` 的 `knowledge_index`
- `bilibili-rag/chat` -> `cangshi` 的 `query_router + chat_service`

## 6. 最终判断

`via007/bilibili-rag` 适合作为 `cangshi` 的“第一条平台闭环参考实现”，但不适合作为整体产品架构的最终形态。

`cangshi` 应该继承它的闭环思路，而不是继承它的单平台边界。