from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI

from packages.core.models import ItemInput, SourceConnectionInput
from packages.storage.db import Database
from packages.storage.item_repository import ItemRepository
from services.api.routes.xiaohongshu import register_xiaohongshu_routes
from services.api.routes.xiaohongshu_ui import render_xiaohongshu_wizard_page


class _FakeManager:
    pass


class _FakeXiaohongshuService:
    def __init__(self, *_args, **_kwargs):
        self.current_target_url = 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578?tab=fav&subTab=note'
        self.items = [
            {
                'kind': 'item',
                'title': '收藏内容A',
                'url': 'https://www.xiaohongshu.com/note/1',
                'summary': '这是正文摘要',
                'content_text': '这是正文摘要',
                'source': 'page_link',
                'author': '作者A',
            }
        ]
        self.snapshot_calls = 0
        self.sync_from_cached_calls = 0
        self.sync_enrich_details = []

    def _full_result(self, target: str):
        return {
            'status': 'ok',
            'platform': 'xiaohongshu',
            'page_title': '测试账号的收藏',
            'page_url': target,
            'page_text': '收藏页摘要',
            'entries': list(self.items),
            'items': list(self.items),
            'collections': [],
            'count': len(self.items),
            'item_count': len(self.items),
            'collection_count': 0,
            'total_count': len(self.items),
            'page_total_count': 972,
            'page': 1,
            'page_size': len(self.items) if self.items else 20,
            'has_next_page': False,
            'has_previous_page': False,
            'raw_result': {'status': 'ok'},
        }

    def start_login(self, browser: str = 'chrome'):
        return {
            'status': 'ready',
            'platform': 'xiaohongshu',
            'browser': browser,
            'login_url': 'https://www.xiaohongshu.com/explore',
            'page_title': '小红书',
            'page_url': 'https://www.xiaohongshu.com/explore',
            'profile': {'profile_path': 'D:/profiles/xiaohongshu-login-profile'},
        }

    def check_login(self):
        return {
            'status': 'connected',
            'platform': 'xiaohongshu',
            'logged_in': True,
            'account_name': '测试小红书账号',
            'profile_url': 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578',
            'cookies': [{'name': 'a1', 'value': 'abc'}],
            'cookie_header': 'a1=abc',
            'profile_path': 'D:/profiles/xiaohongshu-login-profile',
            'page_title': '测试小红书账号',
            'page_url': 'https://www.xiaohongshu.com/explore',
            'raw_result': {'status': 'ok'},
        }

    def resolve_favorites_url(self, login_result, preferred_url: str = ''):
        return preferred_url or self.current_target_url

    def save_connection(self, source_repo, check_result):
        connection_input = SourceConnectionInput(
            platform='xiaohongshu',
            account_name=check_result['account_name'],
            auth_mode='browser_profile',
            status='connected',
            session_payload={'cookie_header': check_result['cookie_header'], 'page_url': check_result['page_url']},
            profile_path=check_result['profile_path'],
            last_checked_at='2026-03-30T00:00:00+00:00',
        )
        connection = source_repo.create_connection(connection_input)
        return {'connection': connection.to_dict(), 'saved': True}

    def snapshot_current_page(self, target_url: str = '', page: int = 1, page_size: int = 20):
        self.snapshot_calls += 1
        target = target_url or self.current_target_url
        return self._full_result(target)

    def paginate_saved_items_result(self, page_result, page: int = 1, page_size: int = 20):
        page_size = max(1, int(page_size or 20))
        total_pages = max(1, (len(self.items) + page_size - 1) // page_size)
        normalized_page = min(max(1, int(page or 1)), total_pages)
        start = (normalized_page - 1) * page_size
        page_items = list(self.items)[start:start + page_size]
        return {
            **page_result,
            'entries': page_items,
            'items': page_items,
            'count': len(page_items),
            'total_count': len(self.items),
            'page_total_count': 972,
            'page': normalized_page,
            'requested_page': int(page),
            'total_pages': total_pages,
            'page_size': page_size,
            'has_next_page': normalized_page < total_pages,
            'has_previous_page': normalized_page > 1,
        }

    def list_saved_items(self, target_url: str = '', page: int = 1, page_size: int = 20):
        return self.paginate_saved_items_result(self.snapshot_current_page(target_url=target_url), page=page, page_size=page_size)

    def list_collections(self, target_url: str = ''):
        return {'status': 'ok', 'platform': 'xiaohongshu', 'collections': [], 'count': 0, 'raw_result': {'status': 'ok'}}

    def sync_saved_items_result(self, item_repo: ItemRepository, page_result, enrich_details: bool = True):
        self.sync_from_cached_calls += 1
        self.sync_enrich_details.append(enrich_details)
        created_ids = []
        for item in page_result.get('items', []):
            created = item_repo.create_item(
                ItemInput(
                    source_type='xiaohongshu_page_item',
                    source_platform='xiaohongshu',
                    url=item['url'],
                    title=item['title'],
                    author=item.get('author', ''),
                    content_text=item.get('content_text', ''),
                    summary=item.get('summary', ''),
                    tags=['小红书', '收藏内容'],
                    category_primary='收藏内容',
                    category_secondary='小红书',
                    scenes=['xiaohongshu', 'browser_page'],
                    raw_payload={'title': item['title']},
                )
            )
            created_ids.append(created.id)
        return {
            'status': 'ok',
            'platform': 'xiaohongshu',
            'source_type': 'xiaohongshu_page_item',
            'label': '收藏内容',
            'page_title': page_result['page_title'],
            'page_url': page_result['page_url'],
            'items_created': len(created_ids),
            'items_skipped': 0,
            'entries_seen': len(page_result.get('items', [])),
            'recent_items': [{'id': item_id, 'title': '收藏内容A', 'url': 'https://www.xiaohongshu.com/note/1', 'detail_url': f'/items/{item_id}'} for item_id in created_ids[:10]],
            'items_page_url': '/items?platform=xiaohongshu&source_type=xiaohongshu_page_item',
            'items_overview_url': '/items',
            'page_snapshot': {'status': 'ok'},
        }

    def sync_current_page_items(self, item_repo: ItemRepository, target_url: str = '', enrich_details: bool = True):
        return self.sync_saved_items_result(item_repo, self.snapshot_current_page(target_url=target_url), enrich_details=enrich_details)

    def sync_current_page_collections(self, item_repo: ItemRepository, target_url: str = ''):
        return {
            'status': 'ok',
            'platform': 'xiaohongshu',
            'source_type': 'xiaohongshu_page_collection',
            'label': '收藏夹',
            'page_title': '测试账号的收藏',
            'page_url': target_url or self.current_target_url,
            'items_created': 0,
            'items_skipped': 0,
            'entries_seen': 0,
            'recent_items': [],
            'items_page_url': '/items',
            'items_overview_url': '/items',
            'page_snapshot': {'status': 'ok'},
        }


def _find_route(app: FastAPI, path: str, method: str):
    for route in app.routes:
        if getattr(route, 'path', None) == path and method.upper() in getattr(route, 'methods', set()):
            return route.endpoint
    raise AssertionError(f'找不到路由: {method} {path}')


class XiaohongshuRoutesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'xhs-test-{uuid4().hex}.db'
        self.db = Database(self.db_path)
        self.db.initialize()
        self.item_repo = ItemRepository(self.db)
        self.app = FastAPI()
        self.fake_service = _FakeXiaohongshuService()
        self._patcher = patch('services.api.routes.xiaohongshu.XiaohongshuService', return_value=self.fake_service)
        self._patcher.start()
        register_xiaohongshu_routes(self.app, db=self.db, manager=_FakeManager())

    def tearDown(self) -> None:
        self._patcher.stop()
        try:
            if self.db_path.exists():
                self.db_path.unlink()
        except PermissionError:
            pass

    def test_page_route_registered_and_returns_html(self) -> None:
        endpoint = _find_route(self.app, '/xiaohongshu', 'GET')
        response = endpoint()
        self.assertEqual(response.status_code, 200)
        html = response.body.decode('utf-8')
        self.assertIn('小红书登录与收藏同步', html)
        self.assertIn('收藏页地址', html)
        self.assertIn('收藏内容预览', html)
        self.assertIn('查看内容库', html)
        self.assertIn('查看本次同步结果', html)
        self.assertIn('加载已保存连接', html)
        self.assertNotIn('读取当前页面', html)
        self.assertNotIn('收藏夹预览', html)
        self.assertNotIn('同步收藏夹', html)
        page = render_xiaohongshu_wizard_page()
        self.assertIn('setActionButtonStates', page)
        self.assertIn('syncSummary', page)
        self.assertIn('renderSavedConnectionStatus', page)
        self.assertIn("window.open(target, '_blank', 'noopener')", page)
        self.assertIn('loadFavoritesPreview(true)', page)

    def test_login_check_returns_target_url_and_preview(self) -> None:
        check_endpoint = _find_route(self.app, '/api/xiaohongshu/login/check', 'POST')

        payload = check_endpoint({'target_url': 'https://www.xiaohongshu.com/user/profile/custom?tab=fav&subTab=note'})

        self.assertTrue(payload['logged_in'])
        self.assertTrue(payload['saved'])
        self.assertEqual(payload['target_url'], 'https://www.xiaohongshu.com/user/profile/custom?tab=fav&subTab=note')
        self.assertEqual(payload['favorites_preview']['count'], 1)

    def test_items_route_supports_cached_pagination(self) -> None:
        self.fake_service.items = [
            {
                'kind': 'item',
                'title': f'收藏内容{i}',
                'url': f'https://www.xiaohongshu.com/note/{i}',
                'summary': '这是正文摘要',
                'content_text': '这是正文摘要',
                'source': 'page_link',
                'author': '作者A',
            }
            for i in range(3)
        ]
        check_endpoint = _find_route(self.app, '/api/xiaohongshu/login/check', 'POST')
        items_endpoint = _find_route(self.app, '/api/xiaohongshu/connections/{connection_id}/current-page/items', 'GET')

        payload = check_endpoint({'target_url': self.fake_service.current_target_url})
        connection_id = payload['connection']['id']
        first = items_endpoint(connection_id, page=1, page_size=1, refresh=True)
        snapshot_calls_after_first = self.fake_service.snapshot_calls
        second = items_endpoint(connection_id, page=2, page_size=1, refresh=False)

        self.assertEqual(first['count'], 1)
        self.assertEqual(second['count'], 1)
        self.assertEqual(second['total_count'], 3)
        self.assertEqual(second['page_total_count'], 972)
        self.assertEqual(second['page'], 2)
        self.assertTrue(second['has_next_page'])
        self.assertEqual(snapshot_calls_after_first, 2)
        self.assertEqual(self.fake_service.snapshot_calls, snapshot_calls_after_first)

    def test_items_route_clamps_page_to_total_pages(self) -> None:
        self.fake_service.items = [
            {
                'kind': 'item',
                'title': f'收藏内容{i}',
                'url': f'https://www.xiaohongshu.com/note/{i}',
                'summary': '这是正文摘要',
                'content_text': '这是正文摘要',
                'source': 'page_link',
                'author': '作者A',
            }
            for i in range(3)
        ]
        check_endpoint = _find_route(self.app, '/api/xiaohongshu/login/check', 'POST')
        items_endpoint = _find_route(self.app, '/api/xiaohongshu/connections/{connection_id}/current-page/items', 'GET')

        payload = check_endpoint({'target_url': self.fake_service.current_target_url})
        connection_id = payload['connection']['id']
        result = items_endpoint(connection_id, page=99, page_size=2, refresh=True)

        self.assertEqual(result['page'], 2)
        self.assertEqual(result['requested_page'], 99)
        self.assertEqual(result['total_pages'], 2)
        self.assertFalse(result['has_next_page'])

    def test_sync_route_prefers_cached_preview(self) -> None:
        self.fake_service.items = [
            {
                'kind': 'item',
                'title': '收藏内容A',
                'url': 'https://www.xiaohongshu.com/note/1',
                'summary': '这是正文摘要',
                'content_text': '这是正文摘要',
                'source': 'page_link',
                'author': '作者A',
            }
        ]
        check_endpoint = _find_route(self.app, '/api/xiaohongshu/login/check', 'POST')
        items_endpoint = _find_route(self.app, '/api/xiaohongshu/connections/{connection_id}/current-page/items', 'GET')
        sync_items_endpoint = _find_route(self.app, '/api/xiaohongshu/connections/{connection_id}/current-page/sync-items', 'POST')

        payload = check_endpoint({'target_url': self.fake_service.current_target_url})
        connection_id = payload['connection']['id']
        items_endpoint(connection_id, page=1, page_size=20, refresh=True)
        snapshot_calls_before_sync = self.fake_service.snapshot_calls
        item_sync = sync_items_endpoint(connection_id)

        self.assertEqual(item_sync['items_created'], 1)
        self.assertEqual(snapshot_calls_before_sync, 2)
        self.assertEqual(self.fake_service.snapshot_calls, snapshot_calls_before_sync)
        self.assertEqual(self.fake_service.sync_from_cached_calls, 1)
        self.assertEqual(self.fake_service.sync_enrich_details, [False])
        self.assertEqual(self.item_repo.count_items(platform='xiaohongshu', source_type='xiaohongshu_page_item'), 1)

    def test_start_login_returns_structured_payload(self) -> None:
        start_endpoint = _find_route(self.app, '/api/xiaohongshu/login/start', 'POST')
        payload = start_endpoint({'browser': 'chrome'})
        self.assertEqual(payload['status'], 'ready')
        self.assertEqual(payload['platform'], 'xiaohongshu')
        self.assertEqual(payload['start_result']['page_title'], '小红书')


if __name__ == '__main__':
    unittest.main()

