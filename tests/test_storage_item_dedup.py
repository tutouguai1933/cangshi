from __future__ import annotations

import unittest
from pathlib import Path
from uuid import uuid4

from packages.core.models import ItemInput
from packages.storage.db import Database
from packages.storage.item_repository import ItemRepository


class ItemDedupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'item-dedup-{uuid4().hex}.db'
        self.db = Database(self.db_path)
        self.db.initialize()
        self.repo = ItemRepository(self.db)

    def tearDown(self) -> None:
        try:
            if self.db_path.exists():
                self.db_path.unlink()
        except PermissionError:
            pass

    def _make_item(self) -> ItemInput:
        return ItemInput(
            source_type='xiaohongshu_page_item',
            source_platform='xiaohongshu',
            url='https://www.xiaohongshu.com/explore/duplicate-note',
            title='重复笔记',
            author='tester',
            summary='same',
            content_text='same',
            tags=['xhs'],
            category_primary='收藏',
            category_secondary='笔记',
            scenes=['xhs'],
            raw_payload={'id': 'duplicate-note'},
        )

    def test_create_item_reuses_existing_platform_url_record(self) -> None:
        first = self.repo.create_item(self._make_item())
        second = self.repo.create_item(self._make_item())

        self.assertEqual(first.id, second.id)
        self.assertEqual(self.repo.count_items(platform='xiaohongshu', source_type='xiaohongshu_page_item'), 1)

    def test_database_initialize_keeps_single_platform_url_record(self) -> None:
        first = self.repo.create_item(self._make_item())
        self.db.execute('DROP INDEX IF EXISTS idx_items_platform_url')
        self.db.execute(
            """
            INSERT INTO items (
                import_job_id, source_type, source_platform, url, title,
                source_connection_id, source_collection_id, sync_job_id,
                author, saved_at, published_at,
                content_text, summary, tags_json, category_primary, category_secondary,
                scenes_json, raw_payload_json, status, created_at, updated_at
            )
            VALUES (0, ?, ?, ?, ?, 0, 0, 0, ?, '', '', ?, ?, '[]', '', '', '[]', '{}', 'active', ?, ?)
            """,
            (
                first.source_type,
                first.source_platform,
                first.url,
                first.title,
                first.author,
                first.content_text,
                first.summary,
                first.created_at,
                first.updated_at,
            ),
        )

        self.db.initialize()
        repo = ItemRepository(self.db)

        self.assertEqual(repo.count_items(platform='xiaohongshu', source_type='xiaohongshu_page_item'), 1)
        self.assertEqual(repo.find_item_by_platform_url('xiaohongshu', 'https://www.xiaohongshu.com/explore/duplicate-note').id, 2)


if __name__ == '__main__':
    unittest.main()