"""内容库页面与接口的回归测试。"""

from __future__ import annotations

import shutil
import unittest
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI

from packages.core.models import AsrJobInput, AudioAssetInput, EmbeddingJobInput, ItemInput, KnowledgeChunkInput, KnowledgeDocumentInput
from packages.storage.db import Database
from packages.storage.item_repository import ItemRepository
from packages.storage.knowledge_repository import KnowledgeRepository
from packages.storage.media_repository import MediaRepository
from services.api.routes.items import register_item_routes


def _find_route(app: FastAPI, path: str, method: str):
    for route in app.routes:
        if getattr(route, 'path', None) == path and method.upper() in getattr(route, 'methods', set()):
            return route.endpoint
    raise AssertionError(f'找不到路由: {method} {path}')


class _FakeBatchService:
    def __init__(self) -> None:
        self.jobs = [
            {
                'id': 11,
                'job_type': 'content_index',
                'status': 'running',
                'total_count': 12,
                'processed_count': 5,
                'success_count': 4,
                'failed_count': 1,
                'paused': False,
                'cancelled': False,
                'progress_percent': 42,
                'filter_snapshot': {'platform': 'bilibili'},
                'created_at': '2026-03-31T00:00:00+00:00',
                'updated_at': '2026-03-31T00:00:00+00:00',
            }
        ]

    def list_jobs(self, limit: int = 10, job_type: str = '') -> list[dict]:
        jobs = self.jobs[:limit]
        if job_type:
            jobs = [job for job in jobs if job['job_type'] == job_type]
        return jobs

    def get_job(self, job_id: int) -> dict | None:
        for job in self.jobs:
            if job['id'] == job_id:
                return dict(job)
        return None

    def start_index_job(self, filters: dict, *, start_immediately: bool = True) -> dict:
        return {
            'id': 12,
            'job_type': 'content_index',
            'status': 'running',
            'total_count': 3,
            'processed_count': 0,
            'success_count': 0,
            'failed_count': 0,
            'paused': False,
            'cancelled': False,
            'progress_percent': 0,
            'filter_snapshot': dict(filters or {}),
            'created_at': '2026-03-31T00:00:00+00:00',
            'updated_at': '2026-03-31T00:00:00+00:00',
        }

    def start_video_asr_job(self, filters: dict, *, start_immediately: bool = True) -> dict:
        return {
            'id': 13,
            'job_type': 'video_asr',
            'status': 'running',
            'total_count': 2,
            'processed_count': 0,
            'success_count': 0,
            'failed_count': 0,
            'paused': False,
            'cancelled': False,
            'progress_percent': 0,
            'filter_snapshot': dict(filters or {}),
            'created_at': '2026-03-31T00:00:00+00:00',
            'updated_at': '2026-03-31T00:00:00+00:00',
        }

    def pause_job(self, job_id: int) -> dict | None:
        return {'id': job_id, 'job_type': 'content_index', 'status': 'paused', 'total_count': 12, 'processed_count': 5, 'success_count': 4, 'failed_count': 1, 'paused': True, 'cancelled': False, 'progress_percent': 42, 'filter_snapshot': {}, 'created_at': '', 'updated_at': ''}

    def resume_job(self, job_id: int) -> dict | None:
        return {'id': job_id, 'job_type': 'content_index', 'status': 'running', 'total_count': 12, 'processed_count': 5, 'success_count': 4, 'failed_count': 1, 'paused': False, 'cancelled': False, 'progress_percent': 42, 'filter_snapshot': {}, 'created_at': '', 'updated_at': ''}

    def cancel_job(self, job_id: int) -> dict | None:
        return {'id': job_id, 'job_type': 'content_index', 'status': 'cancelled', 'total_count': 12, 'processed_count': 5, 'success_count': 4, 'failed_count': 1, 'paused': False, 'cancelled': True, 'progress_percent': 42, 'filter_snapshot': {}, 'created_at': '', 'updated_at': ''}


class ItemRoutesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workdir = Path('tests') / f'items-route-{uuid4().hex}'
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.db = Database(self.workdir / 'app.db')
        self.db.initialize()
        self.item_repo = ItemRepository(self.db)
        self.knowledge_repo = KnowledgeRepository(self.db)
        self.media_repo = MediaRepository(self.db)
        bilibili_item = self.item_repo.create_item(
            ItemInput(
                source_type='bilibili_favorite_video',
                source_platform='bilibili',
                url='https://www.bilibili.com/video/BV1abc123',
                title='B站时间管理课',
                content_text='时间管理和雅思学习计划。',
                summary='时间管理和雅思学习计划。',
                tags=[],
                category_primary='',
                category_secondary='',
            )
        )
        document = self.knowledge_repo.create_document(
            KnowledgeDocumentInput(
                item_id=bilibili_item.id,
                source_platform='bilibili',
                source_type='bilibili_favorite_video',
                title=bilibili_item.title,
                content_text=bilibili_item.content_text,
                source_url=bilibili_item.url,
                summary=bilibili_item.summary,
                status='completed',
            )
        )
        self.knowledge_repo.replace_chunks(
            document.id,
            [KnowledgeChunkInput(knowledge_document_id=document.id, chunk_index=0, text='时间管理和雅思学习计划。', token_count=12, status='queued')],
        )
        self.knowledge_repo.create_embedding_job(
            EmbeddingJobInput(
                knowledge_document_id=document.id,
                provider='sentence_transformers',
                model_name='mini',
                status='completed',
                vector_dimensions=4,
                raw_payload={'item_id': bilibili_item.id},
            )
        )
        asset = self.media_repo.create_audio_asset(
            AudioAssetInput(
                item_id=bilibili_item.id,
                source_platform='bilibili',
                source_url=bilibili_item.url,
                asset_type='audio_stub',
                title=bilibili_item.title,
                local_path='tests/demo.mp3',
                status='completed',
            )
        )
        self.media_repo.create_asr_job(
            AsrJobInput(
                item_id=bilibili_item.id,
                audio_asset_id=asset.id,
                provider='faster_whisper',
                model_name='tiny',
                status='completed',
                transcript_text='时间管理和雅思学习计划。',
            )
        )
        self.item_repo.create_item(
            ItemInput(
                source_type='xiaohongshu_note',
                source_platform='xiaohongshu',
                url='https://www.xiaohongshu.com/explore/123',
                title='小红书笔记',
                content_text='收纳技巧',
                summary='收纳技巧',
                tags=[],
                category_primary='',
                category_secondary='',
            )
        )
        self.item_repo.create_item(
            ItemInput(
                source_type='xiaohongshu_note',
                source_platform='xiaohongshu',
                url='https://www.xiaohongshu.com/explore/456',
                title='另一篇小红书笔记',
                content_text='旅行整理',
                summary='旅行整理',
                tags=[],
                category_primary='',
                category_secondary='',
            )
        )
        self.app = FastAPI()
        register_item_routes(self.app, db=self.db, batch_service=_FakeBatchService())

    def tearDown(self) -> None:
        shutil.rmtree(self.workdir, ignore_errors=True)

    def test_items_page_contains_content_library_tab_and_batch_controls(self) -> None:
        endpoint = _find_route(self.app, '/items', 'GET')

        response = endpoint(platform='bilibili', page=1, limit=20)
        body = response.body.decode('utf-8')

        self.assertIn('内容库工作台', body)
        self.assertIn('一键全部检索', body)
        self.assertIn('视频语音分析', body)
        self.assertIn('补全分类与标签', body)
        self.assertIn('内容库', body)
        self.assertIn('已检索', body)
        self.assertIn('已语音识别', body)

    def test_library_api_honors_bilibili_platform_filter(self) -> None:
        endpoint = _find_route(self.app, '/api/items/library', 'GET')

        result = endpoint(platform='bilibili', page=1, limit=20)

        self.assertEqual(result['total'], 1)
        self.assertEqual(result['items'][0]['source_platform'], 'bilibili')
        self.assertEqual(result['items'][0]['retrieval_status'], '已检索')
        self.assertEqual(result['items'][0]['asr_status'], '已语音识别')

    def test_taxonomy_repair_updates_only_current_filtered_subset(self) -> None:
        endpoint = _find_route(self.app, '/api/items/taxonomy/repair', 'POST')
        targets = self.item_repo.list_items(limit=10, offset=0, platform='xiaohongshu')
        for target in targets:
            self.db.execute(
                "UPDATE items SET tags_json = '[]', category_primary = '', category_secondary = '' WHERE id = ?",
                (target.id,),
            )

        result = endpoint({'platform': 'xiaohongshu', 'query': '另一篇'})

        self.assertEqual(result['updated'], 1)

    def test_processing_endpoints_return_job_payloads(self) -> None:
        start_index = _find_route(self.app, '/api/items/processing/index/start', 'POST')
        start_asr = _find_route(self.app, '/api/items/processing/video-asr/start', 'POST')
        list_jobs = _find_route(self.app, '/api/items/processing-jobs', 'GET')
        pause_job = _find_route(self.app, '/api/items/processing-jobs/{job_id}/pause', 'POST')

        index_result = start_index({'platform': 'bilibili'})
        asr_result = start_asr({'platform': 'bilibili'})
        jobs_result = list_jobs(limit=10, job_type='')
        pause_result = pause_job(11)

        self.assertEqual(index_result['job']['job_type'], 'content_index')
        self.assertEqual(asr_result['job']['job_type'], 'video_asr')
        self.assertEqual(jobs_result['count'], 1)
        self.assertTrue(pause_result['job']['paused'])


if __name__ == '__main__':
    unittest.main()
