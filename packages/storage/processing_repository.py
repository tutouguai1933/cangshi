"""批量处理任务仓储，负责内容库批处理任务的创建和状态流转。"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from packages.core.models import ProcessingJobInput, ProcessingJobRecord, utc_now_iso


class ProcessingRepository:
    """管理内容库批量处理任务的创建、查询和状态更新。"""

    def __init__(self, db):
        self._db = db

    def create_job(self, job: ProcessingJobInput) -> ProcessingJobRecord:
        """创建一条新的批量处理任务。"""
        now = utc_now_iso()
        sql = """
        INSERT INTO processing_jobs (
            job_type, status, total_count, processed_count, success_count,
            failed_count, paused, cancelled, filter_snapshot_json, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        job_id = self._db.execute(
            sql,
            (
                job.job_type,
                job.status,
                job.total_count,
                job.processed_count,
                job.success_count,
                job.failed_count,
                1 if job.paused else 0,
                1 if job.cancelled else 0,
                json.dumps(job.filter_snapshot, ensure_ascii=False),
                now,
                now,
            ),
        )
        return self.get_job(job_id)

    def get_job(self, job_id: int) -> Optional[ProcessingJobRecord]:
        """按 ID 读取批量处理任务。"""
        row = self._db.fetch_one(
            """
            SELECT id, job_type, status, total_count, processed_count, success_count,
                   failed_count, paused, cancelled, filter_snapshot_json, created_at, updated_at
            FROM processing_jobs
            WHERE id = ?
            """,
            (job_id,),
        )
        if row is None:
            return None
        return self._row_to_job(row)

    def list_recent_jobs(self, limit: int = 20, job_type: str = '') -> list[ProcessingJobRecord]:
        """列出最近的批量处理任务。"""
        clauses = []
        parameters = []
        if job_type:
            clauses.append('job_type = ?')
            parameters.append(job_type)
        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        rows = self._db.fetch_all(
            f"""
            SELECT id, job_type, status, total_count, processed_count, success_count,
                   failed_count, paused, cancelled, filter_snapshot_json, created_at, updated_at
            FROM processing_jobs
            {where_sql}
            ORDER BY id DESC
            LIMIT ?
            """,
            tuple(parameters + [limit]),
        )
        return [self._row_to_job(row) for row in rows]

    def update_progress(
        self,
        job_id: int,
        *,
        total_count: Optional[int] = None,
        processed_count: Optional[int] = None,
        success_count: Optional[int] = None,
        failed_count: Optional[int] = None,
    ) -> Optional[ProcessingJobRecord]:
        """更新任务进度，同时保留暂停和取消标记。"""
        existing = self.get_job(job_id)
        if existing is None:
            return None
        status = 'running'
        if existing.cancelled:
            status = 'cancelled'
        elif existing.paused:
            status = 'paused'
        updates = ['status = ?']
        parameters = [status]
        if total_count is not None:
            updates.append('total_count = ?')
            parameters.append(total_count)
        if processed_count is not None:
            updates.append('processed_count = ?')
            parameters.append(processed_count)
        if success_count is not None:
            updates.append('success_count = ?')
            parameters.append(success_count)
        if failed_count is not None:
            updates.append('failed_count = ?')
            parameters.append(failed_count)
        updates.append('updated_at = ?')
        parameters.append(utc_now_iso())
        parameters.append(job_id)
        self._db.execute(
            f"UPDATE processing_jobs SET {', '.join(updates)} WHERE id = ?",
            tuple(parameters),
        )
        return self.get_job(job_id)

    def pause_job(self, job_id: int) -> Optional[ProcessingJobRecord]:
        """把任务标记为暂停。"""
        return self._set_status(job_id, status='paused', paused=True, cancelled=False)

    def resume_job(self, job_id: int) -> Optional[ProcessingJobRecord]:
        """把任务从暂停恢复为运行中。"""
        return self._set_status(job_id, status='running', paused=False, cancelled=False)

    def cancel_job(self, job_id: int) -> Optional[ProcessingJobRecord]:
        """把任务标记为取消。"""
        return self._set_status(job_id, status='cancelled', paused=False, cancelled=True)

    def fail_job(self, job_id: int) -> Optional[ProcessingJobRecord]:
        """把任务标记为失败。"""
        return self._set_status(job_id, status='failed', paused=False, cancelled=False)

    def complete_job(
        self,
        job_id: int,
        *,
        total_count: Optional[int] = None,
        processed_count: Optional[int] = None,
        success_count: Optional[int] = None,
        failed_count: Optional[int] = None,
    ) -> Optional[ProcessingJobRecord]:
        """把任务标记为完成。"""
        updates = ["status = 'completed'", 'paused = 0', 'cancelled = 0']
        parameters = []
        if total_count is not None:
            updates.append('total_count = ?')
            parameters.append(total_count)
        if processed_count is not None:
            updates.append('processed_count = ?')
            parameters.append(processed_count)
        if success_count is not None:
            updates.append('success_count = ?')
            parameters.append(success_count)
        if failed_count is not None:
            updates.append('failed_count = ?')
            parameters.append(failed_count)
        updates.append('updated_at = ?')
        parameters.append(utc_now_iso())
        parameters.append(job_id)
        self._db.execute(
            f"UPDATE processing_jobs SET {', '.join(updates)} WHERE id = ?",
            tuple(parameters),
        )
        return self.get_job(job_id)

    def _set_status(
        self,
        job_id: int,
        *,
        status: str,
        paused: bool,
        cancelled: bool,
    ) -> Optional[ProcessingJobRecord]:
        """更新任务状态开关。"""
        self._db.execute(
            """
            UPDATE processing_jobs
            SET status = ?, paused = ?, cancelled = ?, updated_at = ?
            WHERE id = ?
            """,
            (status, 1 if paused else 0, 1 if cancelled else 0, utc_now_iso(), job_id),
        )
        return self.get_job(job_id)

    def _row_to_job(self, row) -> ProcessingJobRecord:
        """把数据库行转换成批量处理任务对象。"""
        return ProcessingJobRecord(
            id=row['id'],
            job_type=row['job_type'],
            status=row['status'],
            total_count=row['total_count'],
            processed_count=row['processed_count'],
            success_count=row['success_count'],
            failed_count=row['failed_count'],
            paused=bool(row['paused']),
            cancelled=bool(row['cancelled']),
            filter_snapshot=json.loads(row['filter_snapshot_json']),
            created_at=row['created_at'],
            updated_at=row['updated_at'],
        )
