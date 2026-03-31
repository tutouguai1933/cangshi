from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI
try:
    from fastapi.testclient import TestClient
except RuntimeError:
    TestClient = None

from packages.core.models import SourceCollectionInput, SourceConnectionInput
from packages.storage.db import Database
from packages.storage.knowledge_repository import KnowledgeRepository
from packages.storage.media_repository import MediaRepository
from packages.storage.item_repository import ItemRepository
from packages.storage.source_repository import SourceRepository
from services.api.routes.bilibili import _build_item_from_video, register_bilibili_routes


class _FakeMediaPipeline:
    def __init__(self, *args, **kwargs):
        pass

    def process(self, *, item_id: int, video_url: str, bvid: str, title: str, cookies):
        return {
            'status': 'transcript_ready',
            'audio_path': f'tests/audio-{item_id}.mp3',
            'duration_seconds': 66,
            'transcript_text': '这是转写结果。第二句。',
            'language_code': 'zh-CN',
            'provider': 'bilibili_subtitle',
            'model_name': 'subtitle_fallback',
            'raw_payload': {'bvid': bvid, 'video_url': video_url},
        }


class _FailingMediaPipeline:
    def __init__(self, *args, **kwargs):
        pass

    def process(self, *, item_id: int, video_url: str, bvid: str, title: str, cookies):
        raise RuntimeError('模拟媒体处理失败')


def _find_route(app: FastAPI, path: str, method: str):
    for route in app.routes:
        if getattr(route, 'path', None) == path and method.upper() in getattr(route, 'methods', set()):
            return route.endpoint
    raise AssertionError(f'找不到路由: {method} {path}')


class BilibiliAsrRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'bilibili-asr-route-{uuid4().hex}.db'
        self.db = Database(self.db_path)
        self.db.initialize()
        self.app = FastAPI()
        register_bilibili_routes(self.app, db=self.db)
        self.source_repo = SourceRepository(self.db)
        self.item_repo = ItemRepository(self.db)
        self.connection = self.source_repo.create_connection(
            SourceConnectionInput(
                platform='bilibili',
                account_name='tester',
                auth_mode='qr_login',
                status='connected',
                session_payload={'user': {'mid': 1}, 'cookies': {'SESSDATA': 'test'}},
            )
        )
        self.collection = self.source_repo.create_collection(
            SourceCollectionInput(
                source_connection_id=self.connection.id,
                platform='bilibili',
                external_id='100',
                name='ASR 测试收藏夹',
                item_count=1,
                raw_payload={'is_default': True},
            )
        )
        self.item = self.item_repo.create_item(
            _build_item_from_video(
                self.collection,
                {
                    'bvid': 'BV1asr123',
                    'title': 'ASR 路由测试视频',
                    'url': 'https://www.bilibili.com/video/BV1asr123?p=1',
                    'author': '作者D',
                    'summary': '这是 ASR 路由测试摘要。',
                    'content_text': '这是 ASR 路由测试摘要。第二句。',
                    'saved_at': '1',
                    'published_at': '2',
                },
            )
        )

    def tearDown(self) -> None:
        try:
            if self.db_path.exists():
                self.db_path.unlink()
        except PermissionError:
            pass

    def test_enqueue_asr_route_processes_once_and_reuses_completed_result(self) -> None:
        endpoint = _find_route(self.app, '/api/bilibili/items/{item_id}/enqueue-asr', 'POST')

        with patch('services.api.routes.bilibili.BilibiliMediaPipeline', _FakeMediaPipeline):
            first = endpoint(item_id=self.item.id)
            second = endpoint(item_id=self.item.id)

        self.assertEqual(first['status'], 'completed')
        self.assertEqual(first['audio_asset']['item_id'], self.item.id)
        self.assertEqual(first['asr_job']['status'], 'completed')
        self.assertEqual(second['status'], 'already_completed')
        self.assertEqual(second['audio_asset']['id'], first['audio_asset']['id'])

    @unittest.skipIf(TestClient is None, '缺少 httpx，暂时跳过 HTTP 冒烟测试。')
    def test_http_enqueue_asr_route_returns_json(self) -> None:
        client = TestClient(self.app)

        with patch('services.api.routes.bilibili.BilibiliMediaPipeline', _FakeMediaPipeline):
            response = client.post(f'/api/bilibili/items/{self.item.id}/enqueue-asr')

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['status'], 'completed')
        self.assertEqual(payload['audio_asset']['item_id'], self.item.id)

    def test_enqueue_asr_route_updates_job_and_knowledge_when_transcript_ready(self) -> None:
        endpoint = _find_route(self.app, '/api/bilibili/items/{item_id}/enqueue-asr', 'POST')

        with patch('services.api.routes.bilibili.BilibiliMediaPipeline', _FakeMediaPipeline):
            result = endpoint(item_id=self.item.id)

        knowledge_repo = KnowledgeRepository(self.db)
        documents = knowledge_repo.list_documents_for_item(self.item.id)

        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['asr_job']['status'], 'completed')
        self.assertIn('转写结果', result['asr_job']['transcript_text'])
        self.assertEqual(len(documents), 1)
        self.assertIn('转写结果', documents[0].content_text)

    def test_enqueue_asr_route_marks_failed_status_when_pipeline_errors(self) -> None:
        endpoint = _find_route(self.app, '/api/bilibili/items/{item_id}/enqueue-asr', 'POST')

        with patch('services.api.routes.bilibili.BilibiliMediaPipeline', _FailingMediaPipeline):
            with self.assertRaisesRegex(Exception, '模拟媒体处理失败'):
                endpoint(item_id=self.item.id)

        media_repo = MediaRepository(self.db)
        audio_asset = media_repo.find_audio_asset_by_item(self.item.id)
        asr_job = media_repo.find_latest_asr_job_for_item(self.item.id)

        self.assertIsNotNone(audio_asset)
        self.assertIsNotNone(asr_job)
        self.assertEqual(audio_asset.status, 'failed')
        self.assertEqual(asr_job.status, 'failed')
        self.assertIn('模拟媒体处理失败', asr_job.error_message)


if __name__ == '__main__':
    unittest.main()