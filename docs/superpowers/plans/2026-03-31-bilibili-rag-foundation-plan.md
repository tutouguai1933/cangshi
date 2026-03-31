# Bilibili RAG Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在现有 B 站收藏同步能力之上，补出第一轮 RAG 底座，让内容可以进入知识处理任务，并提供最小检索入口。

**Architecture:** 这一轮只做 B 站 RAG 的底座，不直接上完整问答页。先把 `items` 之上的知识处理模型、任务状态和检索接口补齐，再为下一轮的 ASR、向量索引和问答页面留出稳定边界。

**Tech Stack:** FastAPI、SQLite、现有仓储层、现有 B 站连接器、unittest

---

### Task 1: 补齐知识处理数据模型和存储表

**Files:**
- Modify: `packages/core/models.py`
- Modify: `packages/storage/db.py`
- Create: `packages/storage/knowledge_repository.py`
- Test: `tests/test_storage_knowledge_repository.py`

- [ ] **Step 1: 写失败测试，先定义知识处理对象和最小存储行为**

```python
from __future__ import annotations

import unittest
from pathlib import Path
from uuid import uuid4

from packages.core.models import KnowledgeDocumentInput, KnowledgeChunkInput, EmbeddingJobInput
from packages.storage.db import Database
from packages.storage.knowledge_repository import KnowledgeRepository


class KnowledgeRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'knowledge-{uuid4().hex}.db'
        self.db = Database(self.db_path)
        self.db.initialize()
        self.repo = KnowledgeRepository(self.db)

    def tearDown(self) -> None:
        if self.db_path.exists():
            self.db_path.unlink()

    def test_create_document_and_chunks(self) -> None:
        document = self.repo.create_document(
            KnowledgeDocumentInput(
                item_id=1,
                source_platform='bilibili',
                source_type='bilibili_favorite_video',
                title='测试视频',
                content_text='第一段。第二段。',
                status='queued',
            )
        )
        self.repo.replace_chunks(
            document.id,
            [
                KnowledgeChunkInput(
                    knowledge_document_id=document.id,
                    chunk_index=0,
                    text='第一段。',
                    token_count=4,
                    status='queued',
                ),
                KnowledgeChunkInput(
                    knowledge_document_id=document.id,
                    chunk_index=1,
                    text='第二段。',
                    token_count=4,
                    status='queued',
                ),
            ],
        )

        fetched = self.repo.get_document(document.id)
        chunks = self.repo.list_chunks(document.id)

        self.assertEqual(fetched.item_id, 1)
        self.assertEqual(len(chunks), 2)

    def test_create_embedding_job(self) -> None:
        job = self.repo.create_embedding_job(
            EmbeddingJobInput(
                knowledge_document_id=2,
                status='queued',
                provider='pending',
                model_name='pending',
            )
        )
        self.assertEqual(job.status, 'queued')
```

- [ ] **Step 2: 运行测试，确认它先失败**

Run:

```powershell
conda run -n cangshi python -m unittest tests.test_storage_knowledge_repository -v
```

Expected: 失败，提示缺少知识处理模型或仓储实现。

- [ ] **Step 3: 写最小实现**

```python
@dataclass
class KnowledgeDocumentInput:
    item_id: int
    source_platform: str
    source_type: str
    title: str
    content_text: str
    summary: str = ''
    status: str = 'queued'
    raw_payload: Dict[str, Any] = field(default_factory=dict)
```

```python
CREATE TABLE IF NOT EXISTS knowledge_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL,
    source_platform TEXT NOT NULL,
    source_type TEXT NOT NULL,
    title TEXT NOT NULL,
    content_text TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'queued',
    raw_payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
```

```python
class KnowledgeRepository:
    def create_document(self, document: KnowledgeDocumentInput) -> KnowledgeDocumentRecord:
        ...

    def replace_chunks(self, knowledge_document_id: int, chunks: list[KnowledgeChunkInput]) -> list[KnowledgeChunkRecord]:
        ...

    def create_embedding_job(self, job: EmbeddingJobInput) -> EmbeddingJobRecord:
        ...
```

- [ ] **Step 4: 再跑测试，确认通过**

Run:

```powershell
conda run -n cangshi python -m unittest tests.test_storage_knowledge_repository -v
```

Expected: PASS

### Task 2: 把 B 站内容接入知识处理任务

**Files:**
- Modify: `packages/connectors/bilibili/service.py`
- Modify: `services/api/routes/bilibili.py`
- Modify: `packages/storage/item_repository.py`
- Modify: `packages/storage/sync_repository.py`
- Modify: `packages/storage/knowledge_repository.py`
- Test: `tests/test_bilibili_rag_pipeline.py`

- [ ] **Step 1: 写失败测试，先定义“B 站内容入知识处理任务”行为**

```python
def test_sync_bilibili_items_can_enqueue_knowledge_documents(self):
    result = enqueue_bilibili_item_for_knowledge(...)
    self.assertEqual(result['documents_created'], 1)
    self.assertEqual(result['chunks_created'], 2)
```

- [ ] **Step 2: 运行测试，确认它先失败**

Run:

```powershell
conda run -n cangshi python -m unittest tests.test_bilibili_rag_pipeline -v
```

Expected: 失败，提示缺少知识处理入口。

- [ ] **Step 3: 写最小实现**

```python
def build_bilibili_document_payload(item) -> tuple[str, str]:
    content_text = item.content_text or item.summary or item.title
    summary = item.summary or item.title
    return content_text, summary
```

```python
def enqueue_item_document(self, item) -> dict:
    document = self._knowledge_repo.create_document(...)
    chunks = self._knowledge_repo.replace_chunks(...)
    job = self._knowledge_repo.create_embedding_job(...)
    return {...}
```

```python
@app.post('/api/bilibili/items/{item_id}/enqueue-rag')
def enqueue_bilibili_item_rag(item_id: int) -> Dict[str, Any]:
    ...
```

- [ ] **Step 4: 再跑测试，确认通过**

Run:

```powershell
conda run -n cangshi python -m unittest tests.test_bilibili_rag_pipeline -v
```

Expected: PASS

### Task 3: 增加最小知识检索接口和页面入口

**Files:**
- Create: `packages/search/knowledge_query.py`
- Create: `services/api/routes/knowledge.py`
- Modify: `services/api/main.py`
- Modify: `services/api/routes/search.py`
- Test: `tests/test_knowledge_routes.py`

- [ ] **Step 1: 写失败测试，先定义最小知识检索行为**

```python
def test_search_knowledge_returns_document_and_chunk_matches(self):
    response = client.get('/api/knowledge/search?q=测试')
    assert response.status_code == 200
    assert response.json()['results'][0]['title'] == '测试视频'
```

- [ ] **Step 2: 运行测试，确认它先失败**

Run:

```powershell
conda run -n cangshi python -m unittest tests.test_knowledge_routes -v
```

Expected: 失败，提示知识检索路由不存在。

- [ ] **Step 3: 写最小实现**

```python
class KnowledgeSearchService:
    def search(self, query: str, limit: int = 20) -> list[dict]:
        ...
```

```python
@app.get('/knowledge', response_class=HTMLResponse)
def knowledge_page(q: str = '', limit: int = 20) -> HTMLResponse:
    ...

@app.get('/api/knowledge/search')
def search_knowledge(q: str, limit: int = 20) -> dict:
    ...
```

- [ ] **Step 4: 再跑测试，确认通过**

Run:

```powershell
conda run -n cangshi python -m unittest tests.test_knowledge_routes -v
```

Expected: PASS

### Task 4: 回归验证和文档同步

**Files:**
- Modify: `TODO.md`
- Modify: `CONTEXT.md`

- [ ] **Step 1: 跑本轮相关测试**

Run:

```powershell
conda run -n cangshi python -m unittest tests.test_storage_knowledge_repository tests.test_bilibili_rag_pipeline tests.test_knowledge_routes tests.test_bilibili_helpers tests.test_bilibili_ui -v
```

Expected: PASS

- [ ] **Step 2: 跑共享回归**

Run:

```powershell
conda run -n cangshi python -m unittest tests.test_storage_source_sync tests.test_xiaohongshu_service tests.test_xiaohongshu_routes tests.test_xiaohongshu_ui_pagination tests.test_douyin_service tests.test_douyin_routes tests.test_douyin_ui_pagination tests.test_browser_sessions tests.test_page_snapshot_parser -v
```

Expected: PASS

- [ ] **Step 3: 跑编译检查**

Run:

```powershell
conda run -n cangshi python -m compileall .\packages .\services .\tests
```

Expected: exit 0

- [ ] **Step 4: 同步项目记录**

更新：

```text
CONTEXT.md
TODO.md
```
