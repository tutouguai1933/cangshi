from __future__ import annotations

import unittest
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI

from packages.core.models import SourceCollectionInput, SourceConnectionInput
from packages.storage.db import Database
from packages.storage.item_repository import ItemRepository
from packages.storage.source_repository import SourceRepository
from services.api.routes.bilibili import _build_item_from_video, register_bilibili_routes


def _find_route(app: FastAPI, path: str, method: str):
    for route in app.routes:
        if getattr(route, 'path', None) == path and method.upper() in getattr(route, 'methods', set()):
            return route.endpoint
    raise AssertionError(f'找不到路由: {method} {path}')


class BilibiliRagRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'bilibili-rag-route-{uuid4().hex}.db'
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
                name='测试收藏夹',
                item_count=1,
                raw_payload={'is_default': True},
            )
        )
        self.item = self.item_repo.create_item(
            _build_item_from_video(
                self.collection,
                {
                    'bvid': 'BV1route123',
                    'title': '路由测试视频',
                    'url': 'https://www.bilibili.com/video/BV1route123?p=8',
                    'author': '作者C',
                    'summary': '这是路由测试摘要。',
                    'content_text': '这是路由测试摘要。第二句。',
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

    def test_enqueue_rag_route_creates_document_once(self) -> None:
        endpoint = _find_route(self.app, '/api/bilibili/items/{item_id}/enqueue-rag', 'POST')

        first = endpoint(item_id=self.item.id)
        second = endpoint(item_id=self.item.id)

        self.assertEqual(first['status'], 'created')
        self.assertEqual(first['documents_created'], 1)
        self.assertGreaterEqual(first['chunks_created'], 1)
        self.assertEqual(second['status'], 'already_enqueued')
        self.assertEqual(second['documents_created'], 0)

    def test_bilibili_page_contains_knowledge_button(self) -> None:
        endpoint = _find_route(self.app, '/bilibili', 'GET')

        response = endpoint()
        body = response.body.decode('utf-8')

        self.assertIn('btn-open-knowledge', body)
        self.assertIn('openKnowledgePage()', body)
        self.assertIn('去知识检索看处理结果', body)


if __name__ == '__main__':
    unittest.main()
