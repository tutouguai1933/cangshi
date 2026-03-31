"""音频资产和转写任务仓储。"""

from __future__ import annotations

import json
import sqlite3

from packages.core.models import AsrJobInput, AsrJobRecord, AudioAssetInput, AudioAssetRecord, utc_now_iso


class MediaRepository:
    """管理音频资产和 ASR 任务。"""

    def __init__(self, db):
        self._db = db

    def create_audio_asset(self, asset: AudioAssetInput) -> AudioAssetRecord:
        """???????????????????????"""
        now = utc_now_iso()
        try:
            asset_id = self._db.execute(
                """
                INSERT INTO audio_assets (
                    item_id, source_platform, source_url, asset_type, title, local_path,
                    status, duration_seconds, error_message, raw_payload_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    asset.item_id,
                    asset.source_platform,
                    asset.source_url,
                    asset.asset_type,
                    asset.title,
                    asset.local_path,
                    asset.status,
                    asset.duration_seconds,
                    asset.error_message,
                    json.dumps(asset.raw_payload, ensure_ascii=False),
                    now,
                    now,
                ),
            )
            return self.get_audio_asset(asset_id)
        except sqlite3.IntegrityError:
            existing = self.find_audio_asset_by_item_and_type(asset.item_id, asset.asset_type)
            if existing is None:
                raise
            return existing

    def get_audio_asset(self, asset_id: int):
        """按 ID 读取音频资产。"""
        row = self._db.fetch_one('SELECT * FROM audio_assets WHERE id = ?', (asset_id,))
        if row is None:
            return None
        return self._row_to_audio_asset(row)

    def find_audio_asset_by_item(self, item_id: int):
        """按内容项查找最近一条音频资产。"""
        row = self._db.fetch_one('SELECT * FROM audio_assets WHERE item_id = ? ORDER BY id DESC LIMIT 1', (item_id,))
        if row is None:
            return None
        return self._row_to_audio_asset(row)

    def find_audio_asset_by_item_and_type(self, item_id: int, asset_type: str):
        """????????????????"""
        row = self._db.fetch_one(
            'SELECT * FROM audio_assets WHERE item_id = ? AND asset_type = ? ORDER BY id ASC LIMIT 1',
            (item_id, asset_type),
        )
        if row is None:
            return None
        return self._row_to_audio_asset(row)

    def count_audio_assets(self, platform: str = '', status: str = '') -> int:
        """统计音频资产数量。"""
        clauses = []
        parameters = []
        if platform:
            clauses.append('source_platform = ?')
            parameters.append(platform)
        if status:
            clauses.append('status = ?')
            parameters.append(status)
        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        row = self._db.fetch_one(f'SELECT COUNT(*) AS count FROM audio_assets {where_sql}', tuple(parameters))
        return int(row['count']) if row else 0

    def create_asr_job(self, job: AsrJobInput) -> AsrJobRecord:
        """???? ASR ???????????????"""
        now = utc_now_iso()
        try:
            job_id = self._db.execute(
                """
                INSERT INTO asr_jobs (
                    item_id, audio_asset_id, provider, model_name, status,
                    transcript_text, language_code, error_message, raw_payload_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job.item_id,
                    job.audio_asset_id,
                    job.provider,
                    job.model_name,
                    job.status,
                    job.transcript_text,
                    job.language_code,
                    job.error_message,
                    json.dumps(job.raw_payload, ensure_ascii=False),
                    now,
                    now,
                ),
            )
            return self.get_asr_job(job_id)
        except sqlite3.IntegrityError:
            existing = self.find_asr_job(job.item_id, job.audio_asset_id, job.provider, job.model_name)
            if existing is None:
                raise
            return existing

    def get_asr_job(self, job_id: int):
        """按 ID 读取 ASR 任务。"""
        row = self._db.fetch_one('SELECT * FROM asr_jobs WHERE id = ?', (job_id,))
        if row is None:
            return None
        return self._row_to_asr_job(row)

    def find_latest_asr_job_for_item(self, item_id: int):
        """按内容项查找最近的 ASR 任务。"""
        row = self._db.fetch_one('SELECT * FROM asr_jobs WHERE item_id = ? ORDER BY id DESC LIMIT 1', (item_id,))
        if row is None:
            return None
        return self._row_to_asr_job(row)

    def find_asr_job(self, item_id: int, audio_asset_id: int, provider: str, model_name: str):
        """???????????????"""
        row = self._db.fetch_one(
            'SELECT * FROM asr_jobs WHERE item_id = ? AND audio_asset_id = ? AND provider = ? AND model_name = ? ORDER BY id ASC LIMIT 1',
            (item_id, audio_asset_id, provider, model_name),
        )
        if row is None:
            return None
        return self._row_to_asr_job(row)

    def count_asr_jobs(self, platform: str = '', status: str = '') -> int:
        """统计 ASR 任务数量。"""
        clauses = []
        parameters = []
        join_sql = ''
        if platform:
            join_sql = 'INNER JOIN audio_assets aa ON aa.id = aj.audio_asset_id'
            clauses.append('aa.source_platform = ?')
            parameters.append(platform)
        if status:
            clauses.append('aj.status = ?')
            parameters.append(status)
        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        row = self._db.fetch_one(
            f'SELECT COUNT(*) AS count FROM asr_jobs aj {join_sql} {where_sql}',
            tuple(parameters),
        )
        return int(row['count']) if row else 0

    def list_asr_jobs(self, limit: int = 20, status: str = '', platform: str = ''):
        """按条件读取最近的 ASR 任务。"""
        clauses = []
        parameters = []
        join_sql = ''
        if platform:
            join_sql = 'INNER JOIN audio_assets aa ON aa.id = aj.audio_asset_id'
            clauses.append('aa.source_platform = ?')
            parameters.append(platform)
        if status:
            clauses.append('aj.status = ?')
            parameters.append(status)
        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        rows = self._db.fetch_all(
            f'SELECT aj.* FROM asr_jobs aj {join_sql} {where_sql} ORDER BY aj.id DESC LIMIT ?',
            tuple(parameters + [limit]),
        )
        return [self._row_to_asr_job(row) for row in rows]

    def update_audio_asset(self, asset_id: int, *, local_path: str = '', status: str = '', duration_seconds: int | None = None, error_message: str = '', raw_payload: dict | None = None):
        """????????????"""
        existing = self.get_audio_asset(asset_id)
        if existing is None:
            return None
        merged_payload = dict(existing.raw_payload or {})
        if raw_payload:
            merged_payload.update(raw_payload)
        now = utc_now_iso()
        self._db.execute(
            'UPDATE audio_assets SET local_path = ?, status = ?, duration_seconds = ?, error_message = ?, raw_payload_json = ?, updated_at = ? WHERE id = ?',
            (
                local_path or existing.local_path,
                status or existing.status,
                int(existing.duration_seconds if duration_seconds is None else duration_seconds),
                error_message,
                json.dumps(merged_payload, ensure_ascii=False),
                now,
                asset_id,
            ),
        )
        return self.get_audio_asset(asset_id)

    def update_asr_job(self, job_id: int, *, provider: str = '', model_name: str = '', status: str = '', transcript_text: str = '', language_code: str = '', error_message: str = '', raw_payload: dict | None = None):
        """????????????"""
        existing = self.get_asr_job(job_id)
        if existing is None:
            return None
        merged_payload = dict(existing.raw_payload or {})
        if raw_payload:
            merged_payload.update(raw_payload)
        now = utc_now_iso()
        self._db.execute(
            'UPDATE asr_jobs SET provider = ?, model_name = ?, status = ?, transcript_text = ?, language_code = ?, error_message = ?, raw_payload_json = ?, updated_at = ? WHERE id = ?',
            (
                provider or existing.provider,
                model_name or existing.model_name,
                status or existing.status,
                transcript_text or existing.transcript_text,
                language_code or existing.language_code,
                error_message,
                json.dumps(merged_payload, ensure_ascii=False),
                now,
                job_id,
            ),
        )
        return self.get_asr_job(job_id)

    def _row_to_audio_asset(self, row) -> AudioAssetRecord:
        return AudioAssetRecord(
            id=row['id'],
            item_id=row['item_id'],
            source_platform=row['source_platform'],
            source_url=row['source_url'],
            asset_type=row['asset_type'],
            title=row['title'],
            local_path=row['local_path'],
            status=row['status'],
            duration_seconds=row['duration_seconds'],
            error_message=row['error_message'],
            raw_payload=json.loads(row['raw_payload_json']),
            created_at=row['created_at'],
            updated_at=row['updated_at'],
        )

    def _row_to_asr_job(self, row) -> AsrJobRecord:
        return AsrJobRecord(
            id=row['id'],
            item_id=row['item_id'],
            audio_asset_id=row['audio_asset_id'],
            provider=row['provider'],
            model_name=row['model_name'],
            status=row['status'],
            transcript_text=row['transcript_text'],
            language_code=row['language_code'],
            error_message=row['error_message'],
            raw_payload=json.loads(row['raw_payload_json']),
            created_at=row['created_at'],
            updated_at=row['updated_at'],
        )
