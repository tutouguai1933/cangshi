from __future__ import annotations

import unittest
from pathlib import Path
from uuid import uuid4

from packages.connectors.douyin.service import DouyinService
from packages.storage.db import Database
from packages.storage.item_repository import ItemRepository


class _FakeManager:
    def __init__(self, item_count: int = 1, fail_favorites_once: bool = False) -> None:
        self.item_count = item_count
        self.fail_favorites_once = fail_favorites_once
        self.snapshot_calls = []
        self.requested_timeouts = []
        self.snapshot_options = []

    def snapshot_current_page(self, platform: str, timeout_seconds: int = 30, scroll_mode: str = 'auto', desired_item_count: int = 0):
        self.requested_timeouts.append(timeout_seconds)
        self.snapshot_options.append({'scroll_mode': scroll_mode, 'desired_item_count': desired_item_count})
        return self._snapshot('', timeout_seconds)

    def open_target_page(self, platform: str, target_url: str, timeout_seconds: int = 30, scroll_mode: str = 'auto', desired_item_count: int = 0):
        self.snapshot_calls.append(target_url)
        self.requested_timeouts.append(timeout_seconds)
        self.snapshot_options.append({'scroll_mode': scroll_mode, 'desired_item_count': desired_item_count})
        return self._snapshot(target_url, timeout_seconds)

    def _snapshot(self, target_url: str, timeout_seconds: int):
        if self.fail_favorites_once and 'showTab=favorite_collection' in target_url and timeout_seconds <= 60:
            self.fail_favorites_once = False
            return {
                'status': 'error',
                'error': 'CDP 命令超时: Runtime.evaluate',
            }
        visible_cards = []
        for index in range(self.item_count):
            visible_cards.append(
                {
                    'href': f'https://www.douyin.com/video/{index}',
                    'title': f'高效学习法 {index}',
                    'summary': f'第 {index} 条摘要',
                    'author': '抖音作者',
                    'containerText': f'高效学习法 {index}\n第 {index} 条摘要\n抖音作者',
                    'kind': 'item',
                }
            )
        return {
            'status': 'ok',
            'title': '抖音收藏视频',
            'url': 'https://www.douyin.com/user/self?from_tab_name=main&showSubTab=video&showTab=favorite_collection',
            'text': f'收藏视频\n共 {self.item_count} 个视频',
            'html': '<html><body><div id="root"></div></body></html>',
            'visible_cards': visible_cards,
        }


class DouyinServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'douyin-service-{uuid4().hex}.db'
        self.db = Database(self.db_path)
        self.db.initialize()
        self.item_repo = ItemRepository(self.db)

    def tearDown(self) -> None:
        try:
            if self.db_path.exists():
                self.db_path.unlink()
        except PermissionError:
            pass

    def test_favorites_page_returns_real_items(self) -> None:
        service = DouyinService(_FakeManager())

        result = service.snapshot_current_page(target_url='https://www.douyin.com/user/self?from_tab_name=main&showSubTab=video&showTab=favorite_collection')

        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['item_count'], 1)
        self.assertEqual(result['collection_count'], 0)
        self.assertEqual(result['items'][0]['title'], '高效学习法 0')

    def test_resolve_favorites_url_prefers_explicit_target(self) -> None:
        service = DouyinService(_FakeManager())
        login_result = {'page_url': 'https://www.douyin.com/user/self'}

        url = service.resolve_favorites_url(login_result, 'https://www.douyin.com/user/self?from_tab_name=main&showSubTab=video&showTab=favorite_collection')

        self.assertEqual(url, 'https://www.douyin.com/user/self?from_tab_name=main&showSubTab=video&showTab=favorite_collection')

    def test_snapshot_current_page_supports_pagination_and_total_count(self) -> None:
        manager = _FakeManager(item_count=35)
        service = DouyinService(manager)

        result = service.snapshot_current_page(
            target_url='https://www.douyin.com/user/self?from_tab_name=main&showSubTab=video&showTab=favorite_collection',
            page=2,
            page_size=10,
        )

        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['count'], 10)
        self.assertEqual(result['total_count'], 35)
        self.assertEqual(result['page_total_count'], 35)
        self.assertEqual(result['page'], 2)
        self.assertTrue(result['has_next_page'])
        self.assertEqual(result['items'][0]['title'], '高效学习法 10')
        self.assertEqual(manager.snapshot_options[0]['desired_item_count'], 20)
        self.assertEqual(manager.snapshot_options[0]['scroll_mode'], 'auto')

    def test_snapshot_current_page_clamps_requested_page(self) -> None:
        service = DouyinService(_FakeManager(item_count=35))

        result = service.snapshot_current_page(
            target_url='https://www.douyin.com/user/self?from_tab_name=main&showSubTab=video&showTab=favorite_collection',
            page=99,
            page_size=20,
        )

        self.assertEqual(result['page'], 2)
        self.assertEqual(result['requested_page'], 99)
        self.assertEqual(result['total_pages'], 2)
        self.assertFalse(result['has_next_page'])

    def test_sync_saved_items_result_deduplicates_same_batch(self) -> None:
        service = DouyinService(_FakeManager())
        page_result = service.snapshot_current_page(target_url='https://www.douyin.com/user/self?from_tab_name=main&showSubTab=video&showTab=favorite_collection')
        duplicate_item = dict(page_result['items'][0])
        page_result['entries'] = [duplicate_item, dict(duplicate_item)]
        page_result['items'] = [duplicate_item, dict(duplicate_item)]

        result = service.sync_saved_items_result(self.item_repo, page_result, enrich_details=False)

        self.assertEqual(result['items_created'], 1)
        self.assertEqual(result['items_skipped'], 1)
        self.assertEqual(self.item_repo.count_items(platform='douyin', source_type='douyin_page_item'), 1)

    def test_sync_current_page_items_retries_after_runtime_evaluate_timeout(self) -> None:
        manager = _FakeManager(item_count=1, fail_favorites_once=True)
        service = DouyinService(manager)

        result = service.sync_current_page_items(
            self.item_repo,
            target_url='https://www.douyin.com/user/self?from_tab_name=main&showSubTab=video&showTab=favorite_collection',
        )

        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['items_created'], 1)
        self.assertGreaterEqual(max(manager.requested_timeouts), 60)


if __name__ == '__main__':
    unittest.main()
