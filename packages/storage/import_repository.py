from __future__ import annotations

from packages.core.models import ImportJobRecord, utc_now_iso


class ImportRepository:
    def __init__(self, db):
        self._db = db

    def create_job(self, job_type: str, source_name: str, source_path: str) -> int:
        now = utc_now_iso()
        sql = """
        INSERT INTO import_jobs (
            job_type, source_name, source_path, status, item_count, error_message, created_at, updated_at
        )
        VALUES (?, ?, ?, 'running', 0, '', ?, ?)
        """
        return self._db.execute(sql, (job_type, source_name, source_path, now, now))

    def mark_job_completed(self, job_id: int, item_count: int) -> None:
        sql = """
        UPDATE import_jobs
        SET status = 'completed', item_count = ?, error_message = '', updated_at = ?
        WHERE id = ?
        """
        self._db.execute(sql, (item_count, utc_now_iso(), job_id))

    def mark_job_failed(self, job_id: int, error_message: str) -> None:
        sql = """
        UPDATE import_jobs
        SET status = 'failed', error_message = ?, updated_at = ?
        WHERE id = ?
        """
        self._db.execute(sql, (error_message[:1000], utc_now_iso(), job_id))

    def get_job(self, job_id: int):
        row = self._db.fetch_one(
            """
            SELECT id, job_type, source_name, source_path, status, item_count, error_message, created_at, updated_at
            FROM import_jobs
            WHERE id = ?
            """,
            (job_id,),
        )
        if row is None:
            return None
        return ImportJobRecord(
            id=row['id'],
            job_type=row['job_type'],
            source_name=row['source_name'],
            source_path=row['source_path'],
            status=row['status'],
            item_count=row['item_count'],
            error_message=row['error_message'],
            created_at=row['created_at'],
            updated_at=row['updated_at'],
        )

    def latest_completed_job(self):
        row = self._db.fetch_one(
            """
            SELECT id, job_type, source_name, source_path, status, item_count, error_message, created_at, updated_at
            FROM import_jobs
            WHERE status = 'completed'
            ORDER BY id DESC
            LIMIT 1
            """
        )
        if row is None:
            return None
        return ImportJobRecord(
            id=row['id'],
            job_type=row['job_type'],
            source_name=row['source_name'],
            source_path=row['source_path'],
            status=row['status'],
            item_count=row['item_count'],
            error_message=row['error_message'],
            created_at=row['created_at'],
            updated_at=row['updated_at'],
        )

    def list_jobs(self):
        sql = """
        SELECT id, job_type, source_name, source_path, status, item_count, error_message, created_at, updated_at
        FROM import_jobs
        ORDER BY id DESC
        """
        rows = self._db.fetch_all(sql)
        return [
            ImportJobRecord(
                id=row['id'],
                job_type=row['job_type'],
                source_name=row['source_name'],
                source_path=row['source_path'],
                status=row['status'],
                item_count=row['item_count'],
                error_message=row['error_message'],
                created_at=row['created_at'],
                updated_at=row['updated_at'],
            )
            for row in rows
        ]
