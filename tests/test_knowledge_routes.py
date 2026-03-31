from __future__ import annotations

import unittest
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI
try:
    from fastapi.testclient import TestClient
except RuntimeError:
    TestClient = None

from packages.core.models import AsrJobInput, AudioAssetInput, EmbeddingJobInput, ItemInput, KnowledgeChunkInput, KnowledgeDocumentInput
from packages.storage.db import Database
from packages.storage.item_repository import ItemRepository
from packages.storage.knowledge_repository import KnowledgeRepository
from packages.storage.media_repository import MediaRepository
from services.api.routes.knowledge import register_knowledge_routes


class _FakeAsrService:
    def __init__(self, job_payload: dict):
        self._job_payload = job_payload

    def list_jobs(self, limit: int = 20, status: str = '', platform: str = '') -> list[dict]:
        if platform and self._job_payload.get('source_platform') != platform:
            return []
        if status and self._job_payload.get('status') != status:
            return []
        return [self._job_payload][:limit]

    def run_job(self, job_id: int) -> dict:
        payload = dict(self._job_payload)
        payload['id'] = job_id
        payload['status'] = 'completed'
        payload['transcript_preview'] = '这是新的本地转写结果。'
        return payload


class _FakeVectorService:
    def __init__(self, job_payload: dict, search_payload: dict):
        self._job_payload = job_payload
        self._search_payload = search_payload

    def list_jobs(self, limit: int = 20, status: str = '', platform: str = '') -> list[dict]:
        if platform and self._job_payload.get('source_platform') != platform:
            return []
        if status and self._job_payload.get('status') != status:
            return []
        return [self._job_payload][:limit]

    def run_job(self, job_id: int) -> dict:
        payload = dict(self._job_payload)
        payload['id'] = job_id
        payload['status'] = 'completed'
        payload['vector_dimensions'] = 4
        return payload

    def semantic_search(self, query: str, limit: int = 10, platform: str = '') -> list[dict]:
        if not query:
            return []
        if platform and self._search_payload.get('source_platform') != platform:
            return []
        return [dict(self._search_payload)][:limit]


def _find_route(app: FastAPI, path: str, method: str):
    for route in app.routes:
        if getattr(route, 'path', None) == path and method.upper() in getattr(route, 'methods', set()):
            return route.endpoint
    raise AssertionError(f'找不到路由: {method} {path}')


class KnowledgeRoutesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'knowledge-route-{uuid4().hex}.db'
        self.db = Database(self.db_path)
        self.db.initialize()
        self.item_repo = ItemRepository(self.db)
        self.knowledge_repo = KnowledgeRepository(self.db)
        self.media_repo = MediaRepository(self.db)
        self.item = self.item_repo.create_item(
            ItemInput(
                source_type='bilibili_favorite_video',
                source_platform='bilibili',
                url='https://www.bilibili.com/video/BV1abc123',
                title='测试视频',
                author='作者A',
                content_text='第二段BILI_ONLY',
                summary='第二段BILI_ONLY',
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
                title='测试视频',
                content_text='第二段BILI_ONLY',
                source_url=self.item.url,
                summary='第二段BILI_ONLY',
                status='queued',
            )
        )
        self.knowledge_repo.replace_chunks(
            self.document.id,
            [
                KnowledgeChunkInput(
                    knowledge_document_id=self.document.id,
                    chunk_index=0,
                    text='第一段。',
                    token_count=4,
                    status='queued',
                ),
                KnowledgeChunkInput(
                    knowledge_document_id=self.document.id,
                    chunk_index=1,
                    text='第二段BILI_ONLY',
                    token_count=11,
                    status='queued',
                ),
            ],
        )
        asset = self.media_repo.create_audio_asset(
            AudioAssetInput(
                item_id=self.item.id,
                source_platform='bilibili',
                source_url=self.item.url,
                asset_type='audio_stub',
                status='downloaded',
                title='测试音频',
                local_path='tests/fake-audio.mp3',
            )
        )
        self.job = self.media_repo.create_asr_job(
            AsrJobInput(
                item_id=self.item.id,
                audio_asset_id=asset.id,
                provider='pending',
                model_name='pending',
                status='queued',
            )
        )
        self.embedding_job = self.knowledge_repo.create_embedding_job(
            EmbeddingJobInput(
                knowledge_document_id=self.document.id,
                provider='pending',
                model_name='pending',
                status='queued',
                raw_payload={'item_id': self.item.id},
            )
        )

        other_item = self.item_repo.create_item(
            ItemInput(
                source_type='xiaohongshu_note',
                source_platform='xiaohongshu',
                url='https://www.xiaohongshu.com/explore/abc123',
                title='另一条内容',
                author='作者B',
                content_text='平台过滤测试',
                summary='平台过滤测试',
                category_primary='收藏',
                category_secondary='笔记',
                tags=['小红书'],
                scenes=['xiaohongshu'],
            )
        )
        self.knowledge_repo.create_document(
            KnowledgeDocumentInput(
                item_id=other_item.id,
                source_platform='xiaohongshu',
                source_type='xiaohongshu_note',
                title='另一条内容',
                content_text='平台过滤测试',
                source_url=other_item.url,
                summary='平台过滤测试',
                status='queued',
            )
        )
        self.fake_asr_service = _FakeAsrService(
            {
                'id': self.job.id,
                'item_id': self.item.id,
                'audio_asset_id': asset.id,
                'status': 'queued',
                'provider': 'pending',
                'model_name': 'pending',
                'language_code': '',
                'error_message': '',
                'transcript_preview': '',
                'audio_status': 'downloaded',
                'audio_path': 'tests/fake-audio.mp3',
                'title': self.item.title,
                'source_platform': self.item.source_platform,
                'detail_url': f'/items/{self.item.id}',
                'knowledge_url': '/knowledge?platform=bilibili',
                'created_at': self.job.created_at,
                'updated_at': self.job.updated_at,
            }
        )
        self.fake_vector_service = _FakeVectorService(
            {
                'id': self.embedding_job.id,
                'knowledge_document_id': self.document.id,
                'status': 'queued',
                'provider': 'pending',
                'model_name': 'pending',
                'error_message': '',
                'vector_dimensions': 0,
                'title': self.item.title,
                'source_platform': self.item.source_platform,
                'source_type': self.item.source_type,
                'detail_url': f'/items/{self.item.id}',
                'knowledge_url': '/knowledge?platform=bilibili',
                'created_at': self.embedding_job.created_at,
                'updated_at': self.embedding_job.updated_at,
            },
            {
                'knowledge_document_id': self.document.id,
                'knowledge_chunk_id': 1,
                'item_id': self.item.id,
                'title': self.item.title,
                'source_platform': self.item.source_platform,
                'source_type': self.item.source_type,
                'source_url': self.item.url,
                'snippet': '这是语义检索返回的片段。',
                'score': 0.91,
                'detail_url': f'/items/{self.item.id}',
            },
        )
        self.app = FastAPI()
        register_knowledge_routes(
            self.app,
            db=self.db,
            asr_service=self.fake_asr_service,
            vector_service=self.fake_vector_service,
        )

    def tearDown(self) -> None:
        try:
            if self.db_path.exists():
                self.db_path.unlink()
        except PermissionError:
            pass

    def test_api_search_returns_document_and_chunk_matches(self) -> None:
        endpoint = _find_route(self.app, '/api/knowledge/search', 'GET')

        result = endpoint(q='第一段', limit=10)

        self.assertEqual(result['count'], 1)
        self.assertEqual(result['results'][0]['title'], '测试视频')
        self.assertEqual(result['results'][0]['item_id'], self.item.id)

    def test_api_overview_reports_document_chunk_and_job_counts(self) -> None:
        endpoint = _find_route(self.app, '/api/knowledge/overview', 'GET')

        result = endpoint(platform='bilibili', limit=10)

        self.assertEqual(result['summary']['document_count'], 1)
        self.assertEqual(result['summary']['chunk_count'], 2)
        self.assertEqual(result['summary']['embedding_job_count'], 1)
        self.assertEqual(result['summary']['embedding_job_pending_count'], 1)
        self.assertEqual(result['summary']['audio_asset_count'], 1)
        self.assertEqual(result['summary']['asr_job_pending_count'], 1)
        self.assertEqual(result['recent_documents'][0]['item_id'], self.item.id)
        self.assertEqual(result['recent_asr_jobs'][0]['id'], self.job.id)
        self.assertEqual(result['recent_embedding_jobs'][0]['id'], self.embedding_job.id)

    def test_page_contains_search_result_card(self) -> None:
        endpoint = _find_route(self.app, '/knowledge', 'GET')

        response = endpoint(q='第二段', limit=10)
        body = response.body.decode('utf-8')

        self.assertIn('知识检索', body)
        self.assertIn('测试视频', body)
        self.assertIn(f'/items/{self.item.id}', body)

    def test_page_contains_summary_cards_recent_documents_asr_and_vector_sections(self) -> None:
        endpoint = _find_route(self.app, '/knowledge', 'GET')

        response = endpoint(q='', semantic_q='语义问题', limit=10)
        body = response.body.decode('utf-8')

        self.assertIn('文档总数', body)
        self.assertIn('切块总数', body)
        self.assertIn('音频资产总数', body)
        self.assertIn('待处理转写任务', body)
        self.assertIn('最近转写任务', body)
        self.assertIn('运行本地 ASR', body)
        self.assertIn('最近向量任务', body)
        self.assertIn('运行向量入库', body)
        self.assertIn('语义检索结果', body)
        self.assertIn('这是语义检索返回的片段。', body)
        self.assertIn('最近进入知识处理的内容', body)
        self.assertIn('测试视频', body)

    def test_api_search_honors_platform_filter(self) -> None:
        endpoint = _find_route(self.app, '/api/knowledge/search', 'GET')

        result = endpoint(q='BILI_ONLY', limit=10, platform='bilibili')

        self.assertEqual(result['count'], 1)
        self.assertEqual(result['results'][0]['source_platform'], 'bilibili')

    def test_api_lists_asr_jobs(self) -> None:
        endpoint = _find_route(self.app, '/api/knowledge/asr-jobs', 'GET')

        result = endpoint(limit=10, status='', platform='bilibili')

        self.assertEqual(result['count'], 1)
        self.assertEqual(result['jobs'][0]['id'], self.job.id)
        self.assertEqual(result['jobs'][0]['status'], 'queued')

    def test_run_asr_job_route_returns_completed_payload(self) -> None:
        endpoint = _find_route(self.app, '/api/knowledge/asr-jobs/{job_id}/run', 'POST')

        result = endpoint(job_id=self.job.id)

        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['job']['id'], self.job.id)
        self.assertEqual(result['job']['status'], 'completed')
        self.assertIn('本地转写结果', result['job']['transcript_preview'])

    def test_api_lists_embedding_jobs(self) -> None:
        endpoint = _find_route(self.app, '/api/knowledge/embedding-jobs', 'GET')

        result = endpoint(limit=10, status='', platform='bilibili')

        self.assertEqual(result['count'], 1)
        self.assertEqual(result['jobs'][0]['id'], self.embedding_job.id)
        self.assertEqual(result['jobs'][0]['status'], 'queued')

    def test_run_embedding_job_route_returns_completed_payload(self) -> None:
        endpoint = _find_route(self.app, '/api/knowledge/embedding-jobs/{job_id}/run', 'POST')

        result = endpoint(job_id=self.embedding_job.id)

        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['job']['id'], self.embedding_job.id)
        self.assertEqual(result['job']['status'], 'completed')
        self.assertEqual(result['job']['vector_dimensions'], 4)

    def test_api_semantic_search_returns_results(self) -> None:
        endpoint = _find_route(self.app, '/api/knowledge/semantic-search', 'GET')

        result = endpoint(q='语义问题', limit=10, platform='bilibili')

        self.assertEqual(result['count'], 1)
        self.assertEqual(result['results'][0]['title'], '测试视频')
        self.assertEqual(result['results'][0]['source_platform'], 'bilibili')

    @unittest.skipIf(TestClient is None, '缺少 httpx，暂时跳过 HTTP 冒烟测试。')
    def test_http_search_honors_platform_filter(self) -> None:
        client = TestClient(self.app)

        response = client.get('/api/knowledge/search', params={'q': 'BILI_ONLY', 'platform': 'bilibili', 'limit': 10})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['count'], 1)
        self.assertEqual(payload['results'][0]['source_platform'], 'bilibili')


if __name__ == '__main__':
    unittest.main()
