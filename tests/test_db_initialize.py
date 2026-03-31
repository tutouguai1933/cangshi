from __future__ import annotations

import sqlite3
import unittest
from pathlib import Path
from uuid import uuid4

from packages.storage.db import Database


class DatabaseInitializeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'db-init-{uuid4().hex}.db'

    def tearDown(self) -> None:
        try:
            if self.db_path.exists():
                self.db_path.unlink()
        except PermissionError:
            pass

    def test_initialize_upgrades_legacy_items_table_before_creating_indexes(self) -> None:
        conn = sqlite3.connect(str(self.db_path))
        conn.execute(
            """
            CREATE TABLE items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_type TEXT NOT NULL,
                source_platform TEXT NOT NULL,
                url TEXT NOT NULL,
                title TEXT NOT NULL,
                author TEXT NOT NULL DEFAULT '',
                saved_at TEXT NOT NULL DEFAULT '',
                published_at TEXT NOT NULL DEFAULT '',
                content_text TEXT NOT NULL DEFAULT '',
                summary TEXT NOT NULL DEFAULT '',
                tags_json TEXT NOT NULL DEFAULT '[]',
                category_primary TEXT NOT NULL DEFAULT '',
                category_secondary TEXT NOT NULL DEFAULT '',
                scenes_json TEXT NOT NULL DEFAULT '[]',
                raw_payload_json TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                import_job_id INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()
        conn.close()

        db = Database(self.db_path)
        db.initialize()

        check = sqlite3.connect(str(self.db_path))
        columns = [row[1] for row in check.execute('PRAGMA table_info(items)').fetchall()]
        indexes = [row[1] for row in check.execute("PRAGMA index_list('items')").fetchall()]
        check.close()

        self.assertIn('source_collection_id', columns)
        self.assertIn('source_connection_id', columns)
        self.assertIn('sync_job_id', columns)
        self.assertIn('idx_items_source_collection', indexes)
        self.assertIn('idx_items_platform_url', indexes)


if __name__ == '__main__':
    unittest.main()
