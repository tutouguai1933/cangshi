from __future__ import annotations

import unittest
from pathlib import Path
from uuid import uuid4

from packages.core.models import EmbeddingJobInput, ItemInput, KnowledgeChunkInput, KnowledgeDocumentInput
from packages.knowledge.rag_service import RagAnswerService
from packages.storage.db import Database
from packages.storage.item_repository import ItemRepository
from packages.storage.knowledge_repository import KnowledgeRepository
from packages.storage.rag_repository import RagRepository


class _FakeVectorService:
    def __init__(self, results: list[dict]):
        self._results = results

    def semantic_search(self, query: str, limit: int = 10, platform: str = '') -> list[dict]:
        if not query:
            return []
        rows = self._results
        if platform:
            rows = [row for row in rows if row.get('source_platform') == platform]
        return rows[:limit]


class RagAnswerServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'rag-service-{uuid4().hex}.db'
        self.db = Database(self.db_path)
        self.db.initialize()
        self.item_repo = ItemRepository(self.db)
        self.knowledge_repo = KnowledgeRepository(self.db)
        self.rag_repo = RagRepository(self.db)
        self.item = self.item_repo.create_item(
            ItemInput(
                source_type='bilibili_favorite_video',
                source_platform='bilibili',
                url='https://www.bilibili.com/video/BV1rag123',
                title='时间管理视频',
                author='作者A',
                content_text='先列优先级，再做时间分块。',
                summary='先列优先级，再做时间分块。',
                category_primary='视频收藏',
                category_secondary='B站',
                tags=['B站'],
                scenes=['bilibili'],
            )
        )
        self.document = self.knowledge_repo.create_document(
            KnowledgeDocumentInput(
                item_id=self.item.id,
                source_platform='bilibili',
                source_type='bilibili_favorite_video',
                title='时间管理视频',
                content_text='先列优先级，再做时间分块。',
                source_url=self.item.url,
                summary='先列优先级，再做时间分块。',
                status='completed',
            )
        )
        self.knowledge_repo.replace_chunks(
            self.document.id,
            [
                KnowledgeChunkInput(
                    knowledge_document_id=self.document.id,
                    chunk_index=0,
                    text='先列优先级，再做时间分块。',
                    token_count=14,
                    status='completed',
                    embedding_status='completed',
                )
            ],
        )
        self.knowledge_repo.create_embedding_job(
            EmbeddingJobInput(
                knowledge_document_id=self.document.id,
                provider='sentence_transformers',
                model_name='fake-model',
                status='completed',
                vector_dimensions=2,
            )
        )
        self.service = RagAnswerService(
            self.db,
            _FakeVectorService(
                [
                    {
                        'knowledge_document_id': self.document.id,
                        'knowledge_chunk_id': 1,
                        'item_id': self.item.id,
                        'title': self.item.title,
                        'source_platform': self.item.source_platform,
                        'source_type': self.item.source_type,
                        'source_url': self.item.url,
                        'snippet': '先列优先级，再做时间分块。',
                        'score': 0.93,
                        'detail_url': f'/items/{self.item.id}',
                    }
                ]
            ),
        )

    def tearDown(self) -> None:
        try:
            if self.db_path.exists():
                self.db_path.unlink()
        except PermissionError:
            pass

    def test_ask_creates_completed_session_with_sources(self) -> None:
        result = self.service.ask('有哪些时间管理方法', limit=5, platform='bilibili')

        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['query_text'], '有哪些时间管理方法')
        self.assertEqual(result['source_count'], 1)
        self.assertIn('时间分块', result['answer_text'])
        self.assertEqual(result['sources'][0]['title'], '时间管理视频')

    def test_ask_reuses_existing_session_for_same_request_id(self) -> None:
        first = self.service.ask('重复请求测试', limit=5, platform='bilibili', request_id='req-1')
        second = self.service.ask('重复请求测试', limit=5, platform='bilibili', request_id='req-1')

        sessions = self.service.list_sessions(limit=10)

        self.assertEqual(first['id'], second['id'])
        self.assertEqual(len(sessions), 1)

    def test_list_sessions_returns_latest_first(self) -> None:
        self.service.ask('第一个问题', limit=5)
        second = self.service.ask('第二个问题', limit=5)

        sessions = self.service.list_sessions(limit=5)

        self.assertEqual(len(sessions), 2)
        self.assertEqual(sessions[0]['id'], second['id'])
        self.assertEqual(sessions[0]['query_text'], '第二个问题')

    def test_ask_returns_fallback_when_no_results(self) -> None:
        service = RagAnswerService(self.db, _FakeVectorService([]))

        result = service.ask('一个没有结果的问题', limit=5)

        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['source_count'], 0)
        self.assertIn('没找到', result['answer_text'])


if __name__ == '__main__':
    unittest.main()
