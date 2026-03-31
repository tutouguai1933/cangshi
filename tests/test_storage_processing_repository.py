"""批量处理任务仓储的单元测试。"""

from __future__ import annotations

import shutil
import sqlite3
import unittest
from pathlib import Path
from uuid import uuid4

from packages.core.models import ProcessingJobInput
from packages.storage.db import Database
from packages.storage.processing_repository import ProcessingRepository


class ProcessingRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workdir = Path('tests') / f'processing-repo-{uuid4().hex}'
        self.workdir.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.workdir, ignore_errors=True)

    def test_round_trip_and_state_transitions(self) -> None:
        db = Database(self.workdir / 'app.db')
        db.initialize()

        tables = {row['name'] for row in db.fetch_all("SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.assertIn('processing_jobs', tables)

        repo = ProcessingRepository(db)
        created = repo.create_job(
            ProcessingJobInput(
                job_type='content_library_batch',
                status='queued',
                total_count=10,
                processed_count=0,
                success_count=0,
                failed_count=0,
                paused=False,
                cancelled=False,
                filter_snapshot={'platform': 'bilibili', 'status': 'active'},
            )
        )
        self.assertIsNotNone(created)
        self.assertGreater(created.id, 0)
        self.assertEqual(created.filter_snapshot['platform'], 'bilibili')

        fetched = repo.get_job(created.id)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.id, created.id)
        self.assertEqual(fetched.job_type, 'content_library_batch')

        updated = repo.update_progress(
            created.id,
            processed_count=3,
            success_count=2,
            failed_count=1,
            total_count=10,
        )
        self.assertIsNotNone(updated)
        self.assertEqual(updated.processed_count, 3)
        self.assertEqual(updated.success_count, 2)
        self.assertEqual(updated.failed_count, 1)

        paused = repo.pause_job(created.id)
        self.assertIsNotNone(paused)
        self.assertTrue(paused.paused)
        self.assertEqual(paused.status, 'paused')

        resumed = repo.resume_job(created.id)
        self.assertIsNotNone(resumed)
        self.assertFalse(resumed.paused)
        self.assertEqual(resumed.status, 'running')

        cancelled = repo.cancel_job(created.id)
        self.assertIsNotNone(cancelled)
        self.assertTrue(cancelled.cancelled)
        self.assertEqual(cancelled.status, 'cancelled')

    def test_lists_recent_jobs_newest_first(self) -> None:
        db = Database(self.workdir / 'app.db')
        db.initialize()

        repo = ProcessingRepository(db)
        first = repo.create_job(ProcessingJobInput(job_type='content_library_batch', status='queued'))
        second = repo.create_job(ProcessingJobInput(job_type='content_library_batch', status='queued'))
        third = repo.create_job(ProcessingJobInput(job_type='knowledge_batch', status='queued'))

        recent = repo.list_recent_jobs(limit=2)
        self.assertEqual([job.id for job in recent], [third.id, second.id])

        filtered = repo.list_recent_jobs(limit=10, job_type='content_library_batch')
        self.assertEqual([job.id for job in filtered], [second.id, first.id])


    def test_update_progress_preserves_pause_and_cancel_flags(self) -> None:
        db = Database(self.workdir / 'preserve.db')
        db.initialize()

        repo = ProcessingRepository(db)
        created = repo.create_job(ProcessingJobInput(job_type='content_library_batch', status='queued', total_count=5))
        repo.pause_job(created.id)
        paused = repo.update_progress(created.id, processed_count=2, success_count=2, failed_count=0)
        self.assertIsNotNone(paused)
        self.assertTrue(paused.paused)
        self.assertEqual(paused.status, 'paused')

        repo.cancel_job(created.id)
        cancelled = repo.update_progress(created.id, processed_count=3, success_count=2, failed_count=1)
        self.assertIsNotNone(cancelled)
        self.assertTrue(cancelled.cancelled)
        self.assertEqual(cancelled.status, 'cancelled')

    def test_initialize_upgrades_legacy_processing_jobs_table(self) -> None:
        db_path = self.workdir / 'legacy.db'
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            """
            CREATE TABLE processing_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_type TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                total_count INTEGER NOT NULL DEFAULT 0,
                processed_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()
        conn.close()

        db = Database(db_path)
        db.initialize()

        check = sqlite3.connect(str(db_path))
        columns = [row[1] for row in check.execute('PRAGMA table_info(processing_jobs)').fetchall()]
        check.close()

        self.assertIn('success_count', columns)
        self.assertIn('failed_count', columns)
        self.assertIn('paused', columns)
        self.assertIn('cancelled', columns)
        self.assertIn('filter_snapshot_json', columns)


if __name__ == '__main__':
    unittest.main()
