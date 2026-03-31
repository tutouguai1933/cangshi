from __future__ import annotations

import unittest
from pathlib import Path
from uuid import uuid4

from packages.connectors.page_snapshot_parser import parse_snapshot
from packages.connectors.xiaohongshu.service import XiaohongshuService
from packages.storage.db import Database
from packages.storage.item_repository import ItemRepository


class _RetryManager:
    def __init__(self, item_count: int = 35, fail_favorites_once: bool = False) -> None:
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

    def infer_profile_url(self, platform: str, snapshot):
        return 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578'

    def _snapshot(self, target_url: str, timeout_seconds: int):
        if self.fail_favorites_once and 'subTab=note' in target_url and timeout_seconds <= 60:
            self.fail_favorites_once = False
            return {
                'status': 'error',
                'error': 'CDP 命令超时: Runtime.evaluate',
            }
        if target_url and '/explore/abc0' in target_url:
            return {
                'status': 'ok',
                'title': '雅思二战上岸经验 - 小红书',
                'url': target_url,
                'text': '雅思二战上岸经验\n从 6 分到 7.5 的完整复盘\n正文第一段\n正文第二段\n评论\n收藏\n分享',
                'html': '<html><body></body></html>',
            }
        visible_cards = []
        for index in range(self.item_count):
            visible_cards.append(
                {
                    'href': f'https://www.xiaohongshu.com/explore/abc{index}',
                    'title': f'雅思备考笔记 {index}',
                    'summary': f'第 {index} 条摘要',
                    'author': 'Mina',
                    'containerText': f'雅思备考笔记 {index}\n第 {index} 条摘要\nMina',
                    'kind': 'item',
                }
            )
        return {
            'status': 'ok',
            'title': '小红书收藏内容',
            'url': 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578?tab=fav&subTab=note',
            'text': f'收藏内容\n共 {self.item_count} 条笔记',
            'html': '<html><body><div id="root"></div></body></html>',
            'visible_cards': visible_cards,
        }


class XiaohongshuPaginationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'xhs-pagination-{uuid4().hex}.db'
        self.db = Database(self.db_path)
        self.db.initialize()
        self.item_repo = ItemRepository(self.db)

    def tearDown(self) -> None:
        try:
            if self.db_path.exists():
                self.db_path.unlink()
        except PermissionError:
            pass

    def test_parser_extracts_page_total_count(self) -> None:
        snapshot = {
            'title': '没错是Icarus😀 的收藏 - 小红书',
            'url': 'https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578?tab=fav&subTab=note',
            'text': '收藏内容\n共 972 条笔记',
            'html': '<html><body><div>收藏内容</div><div>972</div></body></html>',
            'visible_cards': [
                {
                    'href': 'https://www.xiaohongshu.com/explore/abc123',
                    'title': '雅思二战上岸经验',
                    'summary': '从 6 分到 7.5 的完整复盘',
                    'containerText': '雅思二战上岸经验\n从 6 分到 7.5 的完整复盘',
                    'kind': 'item',
                }
            ],
        }

        result = parse_snapshot('xiaohongshu', snapshot)

        self.assertEqual(result['count'], 1)
        self.assertEqual(result['page_total_count'], 972)

    def test_snapshot_current_page_supports_pagination_and_total_count(self) -> None:
        manager = _RetryManager(item_count=35)
        service = XiaohongshuService(manager)

        result = service.snapshot_current_page(page=2, page_size=10)

        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['count'], 10)
        self.assertEqual(result['total_count'], 35)
        self.assertEqual(result['page_total_count'], 35)
        self.assertEqual(result['page'], 2)
        self.assertTrue(result['has_next_page'])
        self.assertEqual(result['items'][0]['title'], '雅思备考笔记 10')
        self.assertEqual(manager.snapshot_options[0]['desired_item_count'], 20)
        self.assertEqual(manager.snapshot_options[0]['scroll_mode'], 'auto')

    def test_sync_current_page_items_retries_after_runtime_evaluate_timeout(self) -> None:
        manager = _RetryManager(item_count=1, fail_favorites_once=True)
        service = XiaohongshuService(manager)

        result = service.sync_current_page_items(
            self.item_repo,
            target_url='https://www.xiaohongshu.com/user/profile/64398e2a000000000d019578?tab=fav&subTab=note',
        )

        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['items_created'], 1)
        self.assertGreaterEqual(max(manager.requested_timeouts), 60)


if __name__ == '__main__':
    unittest.main()