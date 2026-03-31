from __future__ import annotations

import unittest
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI
try:
    from fastapi.testclient import TestClient
except RuntimeError:
    TestClient = None

from packages.storage.db import Database
from services.api.routes.chat import register_chat_routes


class _FakeRagService:
    def __init__(self) -> None:
        self._sessions = [
            {
                'id': 2,
                'query_text': '第二个问题',
                'answer_text': '这是第二个回答。',
                'status': 'completed',
                'platform': 'bilibili',
                'source_count': 1,
                'sources': [
                    {
                        'title': '时间管理视频',
                        'source_platform': 'bilibili',
                        'source_url': 'https://www.bilibili.com/video/BV1rag123',
                        'detail_url': '/items/1',
                        'snippet': '先列优先级，再做时间分块。',
                        'score': 0.93,
                    }
                ],
                'created_at': '2026-03-31T00:00:00+00:00',
                'updated_at': '2026-03-31T00:00:00+00:00',
            }
        ]

    def ask(self, query_text: str, limit: int = 5, platform: str = '', request_id: str = '') -> dict:
        return {
            'id': 3,
            'query_text': query_text,
            'answer_text': '这是新的问答结果。',
            'status': 'completed',
            'platform': platform,
            'source_count': 1,
            'sources': [
                {
                    'title': '时间管理视频',
                    'source_platform': 'bilibili',
                    'source_url': 'https://www.bilibili.com/video/BV1rag123',
                    'detail_url': '/items/1',
                    'snippet': '先列优先级，再做时间分块。',
                    'score': 0.93,
                }
            ],
            'created_at': '2026-03-31T00:00:00+00:00',
            'updated_at': '2026-03-31T00:00:00+00:00',
        }

    def list_sessions(self, limit: int = 10, status: str = '') -> list[dict]:
        rows = list(self._sessions)
        if status:
            rows = [row for row in rows if row['status'] == status]
        return rows[:limit]


def _find_route(app: FastAPI, path: str, method: str):
    for route in app.routes:
        if getattr(route, 'path', None) == path and method.upper() in getattr(route, 'methods', set()):
            return route.endpoint
    raise AssertionError(f'找不到路由: {method} {path}')


class ChatRoutesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'chat-route-{uuid4().hex}.db'
        self.db = Database(self.db_path)
        self.db.initialize()
        self.app = FastAPI()
        register_chat_routes(self.app, db=self.db, rag_service=_FakeRagService())

    def tearDown(self) -> None:
        try:
            if self.db_path.exists():
                self.db_path.unlink()
        except PermissionError:
            pass

    def test_chat_page_contains_form_and_recent_sessions(self) -> None:
        endpoint = _find_route(self.app, '/chat', 'GET')

        response = endpoint(q='时间管理怎么做', limit=5, platform='bilibili', request_id='req-1')
        body = response.body.decode('utf-8')

        self.assertIn('问答检索', body)
        self.assertIn('开始提问', body)
        self.assertIn('最近问答记录', body)
        self.assertIn('这是新的问答结果。', body)
        self.assertIn('时间管理视频', body)
        self.assertIn('chatAskStatus', body)
        self.assertIn('整理回答中...', body)
        self.assertIn('name="request_id"', body)

    def test_ask_api_returns_completed_session(self) -> None:
        endpoint = _find_route(self.app, '/api/chat/ask', 'POST')

        result = endpoint(query_text='时间管理怎么做', limit=5, platform='bilibili')

        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['session']['query_text'], '时间管理怎么做')
        self.assertEqual(result['session']['source_count'], 1)

    def test_sessions_api_returns_recent_sessions(self) -> None:
        endpoint = _find_route(self.app, '/api/chat/sessions', 'GET')

        result = endpoint(limit=10, status='completed')

        self.assertEqual(result['count'], 1)
        self.assertEqual(result['sessions'][0]['query_text'], '第二个问题')

    @unittest.skipIf(TestClient is None, '缺少 httpx，暂时跳过 HTTP 冒烟测试。')
    def test_http_chat_page_is_available(self) -> None:
        client = TestClient(self.app)

        response = client.get('/chat')

        self.assertEqual(response.status_code, 200)
        self.assertIn('问答检索', response.text)


if __name__ == '__main__':
    unittest.main()
