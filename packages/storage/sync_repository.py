"""同步任务仓储，负责同步状态记录和最近任务查询。"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from packages.core.models import SyncJobInput, SyncJobRecord, utc_now_iso


class SyncRepository:
    """管理同步任务的创建、更新和查询。"""

    def __init__(self, db):
        self._db = db

    def create_job(self, job: SyncJobInput) -> SyncJobRecord:
        """创建一条新的同步任务。"""
        now = utc_now_iso()
        sql = """
        INSERT INTO sync_jobs (
            source_connection_id, source_collection_id, job_type, status, cursor,
            total_count, processed_count, error_message, started_at, finished_at,
            raw_payload_json, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        job_id = self._db.execute(
            sql,
            (
                job.source_connection_id,
                job.source_collection_id,
                job.job_type,
                job.status,
                job.cursor,
                job.total_count,
                job.processed_count,
                job.error_message,
                job.started_at,
                job.finished_at,
                json.dumps(job.raw_payload, ensure_ascii=False),
                now,
                now,
            ),
        )
        return self.get_job(job_id)

    def get_job(self, job_id: int) -> Optional[SyncJobRecord]:
        """按 ID 读取同步任务。"""
        row = self._db.fetch_one(
            """
            SELECT id, source_connection_id, source_collection_id, job_type, status, cursor,
                   total_count, processed_count, error_message, started_at, finished_at,
                   raw_payload_json, created_at, updated_at
            FROM sync_jobs
            WHERE id = ?
            """,
            (job_id,),
        )
        if row is None:
            return None
        return self._row_to_job(row)

    def get_latest_job(self, source_connection_id: int = 0, source_collection_id: int = 0, job_type: str = ''):
        """读取最新一条同步任务，供页面展示最近状态。"""
        jobs = self.list_jobs(
            source_connection_id=source_connection_id,
            source_collection_id=source_collection_id,
            status='',
            job_type=job_type,
            limit=1,
        )
        return jobs[0] if jobs else None

    def list_jobs(
        self,
        source_connection_id: int = 0,
        source_collection_id: int = 0,
        status: str = '',
        job_type: str = '',
        limit: int = 50,
    ):
        """按条件列出同步任务。"""
        clauses = []
        parameters = []
        if source_connection_id:
            clauses.append('source_connection_id = ?')
            parameters.append(source_connection_id)
        if source_collection_id:
            clauses.append('source_collection_id = ?')
            parameters.append(source_collection_id)
        if status:
            clauses.append('status = ?')
            parameters.append(status)
        if job_type:
            clauses.append('job_type = ?')
            parameters.append(job_type)

        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        rows = self._db.fetch_all(
            f"""
            SELECT id, source_connection_id, source_collection_id, job_type, status, cursor,
                   total_count, processed_count, error_message, started_at, finished_at,
                   raw_payload_json, created_at, updated_at
            FROM sync_jobs
            {where_sql}
            ORDER BY id DESC
            LIMIT ?
            """,
            tuple(parameters + [limit]),
        )
        return [self._row_to_job(row) for row in rows]

    def update_job(
        self,
        job_id: int,
        *,
        status: Optional[str] = None,
        cursor: Optional[str] = None,
        total_count: Optional[int] = None,
        processed_count: Optional[int] = None,
        error_message: Optional[str] = None,
        started_at: Optional[str] = None,
        finished_at: Optional[str] = None,
        raw_payload: Optional[Dict[str, Any]] = None,
    ) -> Optional[SyncJobRecord]:
        """更新同步任务状态。"""
        updates = []
        parameters = []

        if status is not None:
            updates.append('status = ?')
            parameters.append(status)
        if cursor is not None:
            updates.append('cursor = ?')
            parameters.append(cursor)
        if total_count is not None:
            updates.append('total_count = ?')
            parameters.append(total_count)
        if processed_count is not None:
            updates.append('processed_count = ?')
            parameters.append(processed_count)
        if error_message is not None:
            updates.append('error_message = ?')
            parameters.append(error_message)
        if started_at is not None:
            updates.append('started_at = ?')
            parameters.append(started_at)
        if finished_at is not None:
            updates.append('finished_at = ?')
            parameters.append(finished_at)
        if raw_payload is not None:
            updates.append('raw_payload_json = ?')
            parameters.append(json.dumps(raw_payload, ensure_ascii=False))

        if not updates:
            return self.get_job(job_id)

        updates.append('updated_at = ?')
        parameters.append(utc_now_iso())
        parameters.append(job_id)
        self._db.execute(
            f"UPDATE sync_jobs SET {', '.join(updates)} WHERE id = ?",
            tuple(parameters),
        )
        return self.get_job(job_id)

    def mark_job_running(self, job_id: int, started_at: Optional[str] = None) -> Optional[SyncJobRecord]:
        """把任务标记为运行中。"""
        return self.update_job(job_id, status='running', started_at=started_at or utc_now_iso(), error_message='')

    def mark_job_completed(
        self,
        job_id: int,
        *,
        processed_count: Optional[int] = None,
        total_count: Optional[int] = None,
        finished_at: Optional[str] = None,
    ) -> Optional[SyncJobRecord]:
        """把任务标记为完成。"""
        updates: Dict[str, Any] = {'status': 'completed', 'finished_at': finished_at or utc_now_iso(), 'error_message': ''}
        if processed_count is not None:
            updates['processed_count'] = processed_count
        if total_count is not None:
            updates['total_count'] = total_count
        return self.update_job(job_id, **updates)

    def mark_job_failed(self, job_id: int, error_message: str, finished_at: Optional[str] = None) -> Optional[SyncJobRecord]:
        """把任务标记为失败。"""
        return self.update_job(
            job_id,
            status='failed',
            error_message=error_message[:1000],
            finished_at=finished_at or utc_now_iso(),
        )

    def delete_job(self, job_id: int) -> bool:
        """删除同步任务。"""
        if self.get_job(job_id) is None:
            return False
        self._db.execute('DELETE FROM sync_jobs WHERE id = ?', (job_id,))
        return True

    def _row_to_job(self, row) -> SyncJobRecord:
        """把数据库行转换成同步任务对象。"""
        return SyncJobRecord(
            id=row['id'],
            source_connection_id=row['source_connection_id'],
            source_collection_id=row['source_collection_id'],
            job_type=row['job_type'],
            status=row['status'],
            cursor=row['cursor'],
            total_count=row['total_count'],
            processed_count=row['processed_count'],
            error_message=row['error_message'],
            started_at=row['started_at'],
            finished_at=row['finished_at'],
            raw_payload=json.loads(row['raw_payload_json']),
            created_at=row['created_at'],
            updated_at=row['updated_at'],
        )
