"""知识文档、切块和向量任务仓储。"""

from __future__ import annotations

import json
import sqlite3

from packages.core.models import (
    EmbeddingJobInput,
    EmbeddingJobRecord,
    KnowledgeChunkInput,
    KnowledgeChunkRecord,
    KnowledgeDocumentInput,
    KnowledgeDocumentRecord,
    utc_now_iso,
)


class KnowledgeRepository:
    """管理知识处理相关的持久化和读取。"""

    def __init__(self, db):
        self._db = db

    def create_document(self, document: KnowledgeDocumentInput) -> KnowledgeDocumentRecord:
        """?????????????????????"""
        now = utc_now_iso()
        try:
            document_id = self._db.execute(
                """
                INSERT INTO knowledge_documents (
                    item_id, source_platform, source_type, title, content_text,
                    source_connection_id, source_collection_id, sync_job_id, source_url,
                    summary, document_type, status, raw_payload_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    document.item_id,
                    document.source_platform,
                    document.source_type,
                    document.title,
                    document.content_text,
                    document.source_connection_id,
                    document.source_collection_id,
                    document.sync_job_id,
                    document.source_url,
                    document.summary,
                    document.document_type,
                    document.status,
                    json.dumps(document.raw_payload, ensure_ascii=False),
                    now,
                    now,
                ),
            )
            return self.get_document(document_id)
        except sqlite3.IntegrityError:
            existing = self.find_document_for_item(document.item_id, document.document_type)
            if existing is None:
                raise
            return existing

    def get_document(self, document_id: int):
        """按 ID 读取知识文档。"""
        row = self._db.fetch_one('SELECT * FROM knowledge_documents WHERE id = ?', (document_id,))
        if row is None:
            return None
        return self._row_to_document(row)

    def list_documents_for_item(self, item_id: int):
        """读取某个内容项下的知识文档。"""
        rows = self._db.fetch_all(
            'SELECT * FROM knowledge_documents WHERE item_id = ? ORDER BY id ASC',
            (item_id,),
        )
        return [self._row_to_document(row) for row in rows]

    def find_document_for_item(self, item_id: int, document_type: str = 'primary_text'):
        """??????????????????"""
        row = self._db.fetch_one(
            'SELECT * FROM knowledge_documents WHERE item_id = ? AND document_type = ? ORDER BY id ASC LIMIT 1',
            (item_id, document_type),
        )
        if row is None:
            return None
        return self._row_to_document(row)

    def list_recent_documents(self, limit: int = 10, platform: str = ''):
        """读取最近进入知识处理的文档。"""
        clauses = []
        parameters = []
        if platform:
            clauses.append('source_platform = ?')
            parameters.append(platform)
        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        rows = self._db.fetch_all(
            f'SELECT * FROM knowledge_documents {where_sql} ORDER BY id DESC LIMIT ?',
            tuple(parameters + [limit]),
        )
        return [self._row_to_document(row) for row in rows]

    def count_documents(self, platform: str = '', status: str = '') -> int:
        """统计知识文档数量。"""
        clauses = []
        parameters = []
        if platform:
            clauses.append('source_platform = ?')
            parameters.append(platform)
        if status:
            clauses.append('status = ?')
            parameters.append(status)
        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        row = self._db.fetch_one(f'SELECT COUNT(*) AS count FROM knowledge_documents {where_sql}', tuple(parameters))
        return int(row['count']) if row else 0

    def replace_chunks(self, knowledge_document_id: int, chunks: list[KnowledgeChunkInput]):
        """替换一份文档下的全部切块。"""
        self._db.execute('DELETE FROM knowledge_chunks WHERE knowledge_document_id = ?', (knowledge_document_id,))
        created = []
        for chunk in chunks:
            created.append(self.create_chunk(chunk))
        return created

    def create_chunk(self, chunk: KnowledgeChunkInput) -> KnowledgeChunkRecord:
        """创建一条知识切块。"""
        now = utc_now_iso()
        chunk_id = self._db.execute(
            """
            INSERT INTO knowledge_chunks (
                knowledge_document_id, chunk_index, text, token_count,
                status, embedding_status, raw_payload_json, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                chunk.knowledge_document_id,
                chunk.chunk_index,
                chunk.text,
                chunk.token_count,
                chunk.status,
                chunk.embedding_status,
                json.dumps(chunk.raw_payload, ensure_ascii=False),
                now,
                now,
            ),
        )
        return self.get_chunk(chunk_id)

    def get_chunk(self, chunk_id: int):
        """按 ID 读取知识切块。"""
        row = self._db.fetch_one('SELECT * FROM knowledge_chunks WHERE id = ?', (chunk_id,))
        if row is None:
            return None
        return self._row_to_chunk(row)

    def list_chunks(self, knowledge_document_id: int):
        """读取某份文档下的全部切块。"""
        rows = self._db.fetch_all(
            'SELECT * FROM knowledge_chunks WHERE knowledge_document_id = ? ORDER BY chunk_index ASC, id ASC',
            (knowledge_document_id,),
        )
        return [self._row_to_chunk(row) for row in rows]

    def count_chunks(self, knowledge_document_id: int = 0, platform: str = '') -> int:
        """统计知识切块数量。"""
        if knowledge_document_id:
            row = self._db.fetch_one(
                'SELECT COUNT(*) AS count FROM knowledge_chunks WHERE knowledge_document_id = ?',
                (knowledge_document_id,),
            )
            return int(row['count']) if row else 0
        if platform:
            row = self._db.fetch_one(
                """
                SELECT COUNT(*) AS count
                FROM knowledge_chunks kc
                INNER JOIN knowledge_documents kd ON kd.id = kc.knowledge_document_id
                WHERE kd.source_platform = ?
                """,
                (platform,),
            )
            return int(row['count']) if row else 0
        row = self._db.fetch_one('SELECT COUNT(*) AS count FROM knowledge_chunks')
        return int(row['count']) if row else 0

    def create_embedding_job(self, job: EmbeddingJobInput) -> EmbeddingJobRecord:
        """创建向量任务，重复提交时按当前状态决定是否重新排队。"""
        now = utc_now_iso()
        try:
            job_id = self._db.execute(
                """
                INSERT INTO embedding_jobs (
                    knowledge_document_id, knowledge_chunk_id, provider, model_name,
                    status, error_message, vector_dimensions, raw_payload_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job.knowledge_document_id,
                    job.knowledge_chunk_id,
                    job.provider,
                    job.model_name,
                    job.status,
                    job.error_message,
                    job.vector_dimensions,
                    json.dumps(job.raw_payload, ensure_ascii=False),
                    now,
                    now,
                ),
            )
            return self.get_embedding_job(job_id)
        except sqlite3.IntegrityError:
            row = self._db.fetch_one(
                'SELECT * FROM embedding_jobs WHERE knowledge_document_id = ? AND knowledge_chunk_id = ? AND provider = ? AND model_name = ? ORDER BY id ASC LIMIT 1',
                (job.knowledge_document_id, job.knowledge_chunk_id, job.provider, job.model_name),
            )
            if row is None:
                raise
            existing = self._row_to_embedding_job(row)
            if job.status == 'queued' and existing.status != 'queued':
                merged_payload = dict(existing.raw_payload or {})
                merged_payload.update(job.raw_payload or {})
                self._db.execute(
                    'UPDATE embedding_jobs SET status = ?, error_message = ?, vector_dimensions = ?, raw_payload_json = ?, updated_at = ? WHERE id = ?',
                    (
                        'queued',
                        '',
                        0,
                        json.dumps(merged_payload, ensure_ascii=False),
                        now,
                        existing.id,
                    ),
                )
                refreshed = self.get_embedding_job(existing.id)
                if refreshed is not None:
                    return refreshed
            return existing

    def get_embedding_job(self, job_id: int):
        """按 ID 读取向量任务。"""
        row = self._db.fetch_one('SELECT * FROM embedding_jobs WHERE id = ?', (job_id,))
        if row is None:
            return None
        return self._row_to_embedding_job(row)

    def list_embedding_jobs(self, knowledge_document_id: int = 0, status: str = '', limit: int = 50, platform: str = ''):
        """按条件读取向量任务。"""
        clauses = []
        parameters = []
        join_sql = ''
        if knowledge_document_id:
            clauses.append('ej.knowledge_document_id = ?')
            parameters.append(knowledge_document_id)
        if status:
            clauses.append('ej.status = ?')
            parameters.append(status)
        if platform:
            join_sql = 'INNER JOIN knowledge_documents kd ON kd.id = ej.knowledge_document_id'
            clauses.append('kd.source_platform = ?')
            parameters.append(platform)
        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        rows = self._db.fetch_all(
            f'SELECT ej.* FROM embedding_jobs ej {join_sql} {where_sql} ORDER BY ej.id DESC LIMIT ?',
            tuple(parameters + [limit]),
        )
        return [self._row_to_embedding_job(row) for row in rows]

    def update_embedding_job(self, job_id: int, *, provider: str = '', model_name: str = '', status: str = '', error_message: str = '', vector_dimensions: int | None = None, raw_payload: dict | None = None):
        """更新向量任务状态。"""
        existing = self.get_embedding_job(job_id)
        if existing is None:
            return None
        merged_payload = dict(existing.raw_payload or {})
        if raw_payload:
            merged_payload.update(raw_payload)
        now = utc_now_iso()
        self._db.execute(
            'UPDATE embedding_jobs SET provider = ?, model_name = ?, status = ?, error_message = ?, vector_dimensions = ?, raw_payload_json = ?, updated_at = ? WHERE id = ?',
            (
                provider or existing.provider,
                model_name or existing.model_name,
                status or existing.status,
                error_message,
                int(existing.vector_dimensions if vector_dimensions is None else vector_dimensions),
                json.dumps(merged_payload, ensure_ascii=False),
                now,
                job_id,
            ),
        )
        return self.get_embedding_job(job_id)

    def count_embedding_jobs(self, status: str = '', platform: str = '') -> int:
        """统计向量任务数量。"""
        clauses = []
        parameters = []
        if status:
            clauses.append('ej.status = ?')
            parameters.append(status)
        if platform:
            clauses.append('kd.source_platform = ?')
            parameters.append(platform)
        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        row = self._db.fetch_one(
            f'''
            SELECT COUNT(*) AS count
            FROM embedding_jobs ej
            INNER JOIN knowledge_documents kd ON kd.id = ej.knowledge_document_id
            {where_sql}
            ''',
            tuple(parameters),
        )
        return int(row['count']) if row else 0

    def update_document_content(self, document_id: int, content_text: str, summary: str = '', status: str = '', raw_payload: dict | None = None):
        """????????????"""
        existing = self.get_document(document_id)
        if existing is None:
            return None
        now = utc_now_iso()
        merged_payload = dict(existing.raw_payload or {})
        if raw_payload:
            merged_payload.update(raw_payload)
        self._db.execute(
            'UPDATE knowledge_documents SET content_text = ?, summary = ?, status = ?, raw_payload_json = ?, updated_at = ? WHERE id = ?',
            (
                content_text,
                summary or existing.summary,
                status or existing.status,
                json.dumps(merged_payload, ensure_ascii=False),
                now,
                document_id,
            ),
        )
        return self.get_document(document_id)

    def _row_to_document(self, row) -> KnowledgeDocumentRecord:
        return KnowledgeDocumentRecord(
            id=row['id'],
            item_id=row['item_id'],
            source_platform=row['source_platform'],
            source_type=row['source_type'],
            title=row['title'],
            content_text=row['content_text'],
            source_connection_id=row['source_connection_id'],
            source_collection_id=row['source_collection_id'],
            sync_job_id=row['sync_job_id'],
            source_url=row['source_url'],
            summary=row['summary'],
            document_type=row['document_type'],
            status=row['status'],
            raw_payload=json.loads(row['raw_payload_json']),
            created_at=row['created_at'],
            updated_at=row['updated_at'],
        )

    def _row_to_chunk(self, row) -> KnowledgeChunkRecord:
        return KnowledgeChunkRecord(
            id=row['id'],
            knowledge_document_id=row['knowledge_document_id'],
            chunk_index=row['chunk_index'],
            text=row['text'],
            token_count=row['token_count'],
            status=row['status'],
            embedding_status=row['embedding_status'],
            raw_payload=json.loads(row['raw_payload_json']),
            created_at=row['created_at'],
            updated_at=row['updated_at'],
        )

    def _row_to_embedding_job(self, row) -> EmbeddingJobRecord:
        return EmbeddingJobRecord(
            id=row['id'],
            knowledge_document_id=row['knowledge_document_id'],
            knowledge_chunk_id=row['knowledge_chunk_id'],
            provider=row['provider'],
            model_name=row['model_name'],
            status=row['status'],
            error_message=row['error_message'],
            vector_dimensions=row['vector_dimensions'],
            raw_payload=json.loads(row['raw_payload_json']),
            created_at=row['created_at'],
            updated_at=row['updated_at'],
        )
