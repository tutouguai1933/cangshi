"""问答会话仓储，负责保存和读取检索问答记录。"""

from __future__ import annotations

import json

from packages.core.models import RagSessionInput, RagSessionRecord, utc_now_iso


class RagRepository:
    """管理问答会话的持久化和读取。"""

    def __init__(self, db):
        self._db = db

    def create_session(self, session: RagSessionInput) -> RagSessionRecord:
        """创建一条新的问答会话记录。"""
        now = utc_now_iso()
        session_id = self._db.execute(
            """
            INSERT INTO rag_sessions (query_text, answer_text, status, raw_payload_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                session.query_text,
                session.answer_text,
                session.status,
                json.dumps(session.raw_payload, ensure_ascii=False),
                now,
                now,
            ),
        )
        return self.get_session(session_id)

    def get_session(self, session_id: int):
        """按 ID 读取问答会话。"""
        row = self._db.fetch_one('SELECT * FROM rag_sessions WHERE id = ?', (session_id,))
        if row is None:
            return None
        return self._row_to_session(row)

    def find_session_by_request_id(self, request_id: str):
        """按请求 ID 查找已存在的问答会话。"""
        clean_request_id = str(request_id or '').strip()
        if not clean_request_id:
            return None
        rows = self._db.fetch_all('SELECT * FROM rag_sessions ORDER BY id DESC LIMIT 100', ())
        for row in rows:
            payload = json.loads(row['raw_payload_json'])
            if str(payload.get('request_id', '') or '') == clean_request_id:
                return self._row_to_session(row)
        return None

    def list_sessions(self, limit: int = 20, status: str = '') -> list[RagSessionRecord]:
        """读取最近的问答会话。"""
        if status:
            rows = self._db.fetch_all(
                'SELECT * FROM rag_sessions WHERE status = ? ORDER BY id DESC LIMIT ?',
                (status, limit),
            )
        else:
            rows = self._db.fetch_all('SELECT * FROM rag_sessions ORDER BY id DESC LIMIT ?', (limit,))
        return [self._row_to_session(row) for row in rows]

    def _row_to_session(self, row) -> RagSessionRecord:
        return RagSessionRecord(
            id=row['id'],
            query_text=row['query_text'],
            answer_text=row['answer_text'],
            status=row['status'],
            raw_payload=json.loads(row['raw_payload_json']),
            created_at=row['created_at'],
            updated_at=row['updated_at'],
        )
