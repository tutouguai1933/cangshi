from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from packages.core.models import SourceCollectionInput, SourceConnectionInput, SyncJobInput
from packages.storage.db import Database
from packages.storage.item_repository import ItemRepository
from packages.storage.knowledge_repository import KnowledgeRepository
from packages.storage.source_repository import SourceRepository
from packages.storage.sync_repository import SyncRepository
from services.api.routes.bilibili import (
    _build_bilibili_lookup_urls,
    _build_item_from_video,
    _enqueue_existing_bilibili_item_knowledge,
    _serialize_collection_with_job,
    _sort_bilibili_collections,
    _sync_bilibili_collection_items,
)


class _FakeBilibiliService:
    def __init__(self, *_args, **_kwargs):
        pass

    def get_all_favorite_videos(self, media_id):
        return [
            {
                'bvid': 'BV1abc123',
                'title': '测试视频',
                'url': 'https://www.bilibili.com/video/BV1abc123?p=2',
                'author': '作者A',
                'summary': '第一段。第二段。',
                'content_text': '第一段。第二段。',
                'saved_at': '1',
                'published_at': '2',
            }
        ]


class _FakeDuplicateBilibiliService(_FakeBilibiliService):
    def get_all_favorite_videos(self, media_id):
        return [
            {
                'bvid': 'BV1abc123',
                'title': '测试视频',
                'url': 'https://www.bilibili.com/video/BV1abc123?p=2',
                'author': '作者A',
                'summary': '第一段。第二段。',
                'content_text': '第一段。第二段。',
                'saved_at': '1',
                'published_at': '2',
            },
            {
                'bvid': 'BV1abc123',
                'title': '测试视频',
                'url': 'https://www.bilibili.com/video/BV1abc123',
                'author': '作者A',
                'summary': '第一段。第二段。',
                'content_text': '第一段。第二段。',
                'saved_at': '1',
                'published_at': '2',
            },
        ]


class BilibiliHelperTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'bilibili-helper-{uuid4().hex}.db'
        self.db = Database(self.db_path)
        self.db.initialize()
        self.source_repo = SourceRepository(self.db)
        self.sync_repo = SyncRepository(self.db)
        self.item_repo = ItemRepository(self.db)
        self.knowledge_repo = KnowledgeRepository(self.db)
        self.connection = self.source_repo.create_connection(
            SourceConnectionInput(
                platform='bilibili',
                account_name='tester',
                auth_mode='qr_login',
                status='connected',
                session_payload={'user': {'mid': 1}, 'cookies': {'SESSDATA': 'test'}},
            )
        )

    def tearDown(self) -> None:
        try:
            if self.db_path.exists():
                self.db_path.unlink()
        except PermissionError:
            pass

    def test_lookup_urls_prefer_canonical_bvid_link(self) -> None:
        urls = _build_bilibili_lookup_urls({'url': 'https://www.bilibili.com/video/BV1abc123?p=2', 'bvid': 'BV1abc123'})

        self.assertEqual(urls[0], 'https://www.bilibili.com/video/BV1abc123')
        self.assertEqual(len(urls), 1)

    def test_serialize_collection_with_job_exposes_clear_sync_summary(self) -> None:
        collection = self.source_repo.create_collection(
            SourceCollectionInput(
                source_connection_id=self.connection.id,
                platform='bilibili',
                external_id='100',
                name='学习',
                item_count=279,
                raw_payload={'is_default': False},
            )
        )
        job = self.sync_repo.create_job(
            SyncJobInput(
                source_connection_id=self.connection.id,
                source_collection_id=collection.id,
                job_type='bilibili_collection_items_sync',
                status='queued',
            )
        )
        self.sync_repo.update_job(
            job.id,
            status='completed',
            processed_count=279,
            total_count=279,
            raw_payload={'videos_seen': 279, 'items_created': 0, 'items_skipped': 279},
        )

        payload = _serialize_collection_with_job(self.sync_repo, self.connection.id, self.source_repo.get_collection(collection.id))

        self.assertEqual(payload['sync_summary']['items_created'], 0)
        self.assertEqual(payload['sync_summary']['items_skipped'], 279)
        self.assertEqual(payload['sync_summary']['videos_seen'], 279)

    def test_sort_collections_moves_default_folder_first(self) -> None:
        collections = [
            {'id': 10, 'name': '学习', 'raw_payload': {'is_default': False}},
            {'id': 1, 'name': '默认收藏夹', 'raw_payload': {'is_default': True}},
        ]

        ordered = _sort_bilibili_collections(collections)

        self.assertEqual(ordered[0]['id'], 1)
        self.assertEqual(ordered[1]['id'], 10)

    def test_sync_collection_items_creates_item_and_knowledge_document(self) -> None:
        collection = self.source_repo.create_collection(
            SourceCollectionInput(
                source_connection_id=self.connection.id,
                platform='bilibili',
                external_id='100',
                name='学习',
                item_count=1,
                raw_payload={'is_default': False},
            )
        )

        with patch('services.api.routes.bilibili.BilibiliService', _FakeBilibiliService):
            result = _sync_bilibili_collection_items(
                self.source_repo,
                self.sync_repo,
                self.item_repo,
                self.knowledge_repo,
                self.connection,
                collection,
            )

        self.assertEqual(result['items_created'], 1)
        self.assertEqual(result['videos_total'], 1)
        self.assertEqual(len(self.knowledge_repo.list_documents_for_item(result['recent_items'][0]['id'])), 1)
        self.assertEqual(len(self.item_repo.list_items_for_source_collection(collection.id)), 1)

    def test_sync_collection_items_skips_duplicate_video_urls(self) -> None:
        collection = self.source_repo.create_collection(
            SourceCollectionInput(
                source_connection_id=self.connection.id,
                platform='bilibili',
                external_id='100',
                name='学习',
                item_count=2,
                raw_payload={'is_default': False},
            )
        )

        with patch('services.api.routes.bilibili.BilibiliService', _FakeDuplicateBilibiliService):
            result = _sync_bilibili_collection_items(
                self.source_repo,
                self.sync_repo,
                self.item_repo,
                self.knowledge_repo,
                self.connection,
                collection,
            )

        self.assertEqual(result['items_created'], 1)
        self.assertEqual(result['items_skipped'], 1)
        self.assertEqual(self.item_repo.count_items(platform='bilibili', source_type='bilibili_favorite_video'), 1)

    def test_enqueue_existing_bilibili_item_knowledge_is_idempotent(self) -> None:
        collection = self.source_repo.create_collection(
            SourceCollectionInput(
                source_connection_id=self.connection.id,
                platform='bilibili',
                external_id='200',
                name='知识库补录',
                item_count=1,
                raw_payload={'is_default': False},
            )
        )
        item = self.item_repo.create_item(
            _build_item_from_video(
                collection,
                {
                    'bvid': 'BV9xyz000',
                    'title': '补录测试视频',
                    'url': 'https://www.bilibili.com/video/BV9xyz000?p=3',
                    'author': '作者B',
                    'summary': '这是一段摘要。这里还有第二段。',
                    'content_text': '这是一段摘要。这里还有第二段。',
                    'saved_at': '3',
                    'published_at': '4',
                },
            )
        )

        first = _enqueue_existing_bilibili_item_knowledge(
            self.knowledge_repo,
            item,
            collection,
            sync_job_id=0,
        )
        second = _enqueue_existing_bilibili_item_knowledge(
            self.knowledge_repo,
            item,
            collection,
            sync_job_id=0,
        )

        self.assertEqual(first['documents_created'], 1)
        self.assertGreaterEqual(first['chunks_created'], 1)
        self.assertEqual(second['documents_created'], 0)
        self.assertEqual(second['chunks_created'], 0)
        self.assertEqual(len(self.knowledge_repo.list_documents_for_item(item.id)), 1)

    def test_sync_collection_items_backfills_knowledge_for_existing_item(self) -> None:
        collection = self.source_repo.create_collection(
            SourceCollectionInput(
                source_connection_id=self.connection.id,
                platform='bilibili',
                external_id='300',
                name='????',
                item_count=1,
                raw_payload={'is_default': False},
            )
        )
        existing_item = self.item_repo.create_item(
            _build_item_from_video(
                collection,
                {
                    'bvid': 'BV1abc123',
                    'title': '????',
                    'url': 'https://www.bilibili.com/video/BV1abc123',
                    'author': '??A',
                    'summary': '????????',
                    'content_text': '????????',
                    'saved_at': '1',
                    'published_at': '2',
                },
            )
        )

        with patch('services.api.routes.bilibili.BilibiliService', _FakeBilibiliService):
            result = _sync_bilibili_collection_items(
                self.source_repo,
                self.sync_repo,
                self.item_repo,
                self.knowledge_repo,
                self.connection,
                collection,
            )

        self.assertEqual(result['items_created'], 0)
        self.assertEqual(result['items_skipped'], 1)
        self.assertEqual(result['documents_created'], 1)
        self.assertEqual(len(self.knowledge_repo.list_documents_for_item(existing_item.id)), 1)


if __name__ == '__main__':
    unittest.main()
