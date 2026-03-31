"""SQLite 存储初始化和基础访问封装。"""

from __future__ import annotations

from pathlib import Path
import sqlite3
from typing import Iterable, Optional


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    import_job_id INTEGER NOT NULL DEFAULT 0,
    source_type TEXT NOT NULL,
    source_platform TEXT NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    source_connection_id INTEGER NOT NULL DEFAULT 0,
    source_collection_id INTEGER NOT NULL DEFAULT 0,
    sync_job_id INTEGER NOT NULL DEFAULT 0,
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
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS import_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_type TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_path TEXT NOT NULL,
    status TEXT NOT NULL,
    item_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_connections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    account_name TEXT NOT NULL DEFAULT '',
    auth_mode TEXT NOT NULL DEFAULT 'qr_login',
    status TEXT NOT NULL DEFAULT 'pending',
    session_payload_json TEXT NOT NULL DEFAULT '{}',
    profile_path TEXT NOT NULL DEFAULT '',
    last_checked_at TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_collections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_connection_id INTEGER NOT NULL DEFAULT 0,
    platform TEXT NOT NULL,
    external_id TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    item_count INTEGER NOT NULL DEFAULT 0,
    sync_status TEXT NOT NULL DEFAULT 'pending',
    last_synced_at TEXT NOT NULL DEFAULT '',
    raw_payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(source_connection_id, external_id)
);

CREATE TABLE IF NOT EXISTS sync_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_connection_id INTEGER NOT NULL DEFAULT 0,
    source_collection_id INTEGER NOT NULL DEFAULT 0,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    cursor TEXT NOT NULL DEFAULT '',
    total_count INTEGER NOT NULL DEFAULT 0,
    processed_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT NOT NULL DEFAULT '',
    started_at TEXT NOT NULL DEFAULT '',
    finished_at TEXT NOT NULL DEFAULT '',
    raw_payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL,
    source_platform TEXT NOT NULL,
    source_type TEXT NOT NULL,
    title TEXT NOT NULL,
    content_text TEXT NOT NULL DEFAULT '',
    source_connection_id INTEGER NOT NULL DEFAULT 0,
    source_collection_id INTEGER NOT NULL DEFAULT 0,
    sync_job_id INTEGER NOT NULL DEFAULT 0,
    source_url TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    document_type TEXT NOT NULL DEFAULT 'primary_text',
    status TEXT NOT NULL DEFAULT 'queued',
    raw_payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    knowledge_document_id INTEGER NOT NULL,
    chunk_index INTEGER NOT NULL DEFAULT 0,
    text TEXT NOT NULL,
    token_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'queued',
    embedding_status TEXT NOT NULL DEFAULT 'pending',
    raw_payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS embedding_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    knowledge_document_id INTEGER NOT NULL,
    knowledge_chunk_id INTEGER NOT NULL DEFAULT 0,
    provider TEXT NOT NULL DEFAULT '',
    model_name TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'queued',
    error_message TEXT NOT NULL DEFAULT '',
    vector_dimensions INTEGER NOT NULL DEFAULT 0,
    raw_payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS processing_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    total_count INTEGER NOT NULL DEFAULT 0,
    processed_count INTEGER NOT NULL DEFAULT 0,
    success_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    paused INTEGER NOT NULL DEFAULT 0,
    cancelled INTEGER NOT NULL DEFAULT 0,
    filter_snapshot_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rag_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query_text TEXT NOT NULL,
    answer_text TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'queued',
    raw_payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audio_assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL,
    source_platform TEXT NOT NULL,
    source_url TEXT NOT NULL DEFAULT '',
    asset_type TEXT NOT NULL DEFAULT 'audio_stub',
    title TEXT NOT NULL DEFAULT '',
    local_path TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'queued',
    duration_seconds INTEGER NOT NULL DEFAULT 0,
    error_message TEXT NOT NULL DEFAULT '',
    raw_payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS asr_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL,
    audio_asset_id INTEGER NOT NULL DEFAULT 0,
    provider TEXT NOT NULL DEFAULT '',
    model_name TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'queued',
    transcript_text TEXT NOT NULL DEFAULT '',
    language_code TEXT NOT NULL DEFAULT '',
    error_message TEXT NOT NULL DEFAULT '',
    raw_payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS item_search USING fts5(
    title,
    content_text,
    summary,
    tags,
    category_primary,
    category_secondary,
    tokenize = 'unicode61'
);

"""

INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_source_connections_platform ON source_connections(platform);
CREATE INDEX IF NOT EXISTS idx_source_collections_connection ON source_collections(source_connection_id);
CREATE INDEX IF NOT EXISTS idx_source_collections_status ON source_collections(sync_status);
CREATE INDEX IF NOT EXISTS idx_sync_jobs_connection ON sync_jobs(source_connection_id);
CREATE INDEX IF NOT EXISTS idx_sync_jobs_collection ON sync_jobs(source_collection_id);
CREATE INDEX IF NOT EXISTS idx_sync_jobs_status ON sync_jobs(status);
CREATE INDEX IF NOT EXISTS idx_items_source_collection ON items(source_collection_id);
CREATE INDEX IF NOT EXISTS idx_items_sync_job ON items(sync_job_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_documents_item ON knowledge_documents(item_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_documents_status ON knowledge_documents(status);
CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_document ON knowledge_chunks(knowledge_document_id);
CREATE INDEX IF NOT EXISTS idx_embedding_jobs_document ON embedding_jobs(knowledge_document_id);
CREATE INDEX IF NOT EXISTS idx_embedding_jobs_status ON embedding_jobs(status);
CREATE INDEX IF NOT EXISTS idx_rag_sessions_status ON rag_sessions(status);
CREATE INDEX IF NOT EXISTS idx_audio_assets_item ON audio_assets(item_id);
CREATE INDEX IF NOT EXISTS idx_audio_assets_status ON audio_assets(status);
CREATE INDEX IF NOT EXISTS idx_asr_jobs_item ON asr_jobs(item_id);
CREATE INDEX IF NOT EXISTS idx_asr_jobs_asset ON asr_jobs(audio_asset_id);
CREATE INDEX IF NOT EXISTS idx_asr_jobs_status ON asr_jobs(status);
CREATE INDEX IF NOT EXISTS idx_processing_jobs_status ON processing_jobs(status);
CREATE INDEX IF NOT EXISTS idx_processing_jobs_job_type ON processing_jobs(job_type);
CREATE INDEX IF NOT EXISTS idx_processing_jobs_created_at ON processing_jobs(created_at);
"""


class Database:
    def __init__(self, database_path: Path):
        self.database_path = Path(database_path)

    def initialize(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)
            self._apply_migrations(conn)
            conn.executescript(INDEX_SQL)
            conn.commit()

    def _apply_migrations(self, conn: sqlite3.Connection) -> None:
        item_columns = {row['name'] for row in conn.execute('PRAGMA table_info(items)').fetchall()}
        if 'import_job_id' not in item_columns:
            conn.execute("ALTER TABLE items ADD COLUMN import_job_id INTEGER NOT NULL DEFAULT 0")
        if 'source_connection_id' not in item_columns:
            conn.execute("ALTER TABLE items ADD COLUMN source_connection_id INTEGER NOT NULL DEFAULT 0")
        if 'source_collection_id' not in item_columns:
            conn.execute("ALTER TABLE items ADD COLUMN source_collection_id INTEGER NOT NULL DEFAULT 0")
        if 'sync_job_id' not in item_columns:
            conn.execute("ALTER TABLE items ADD COLUMN sync_job_id INTEGER NOT NULL DEFAULT 0")
        self._deduplicate_items_by_platform_url(conn)
        self._deduplicate_knowledge_documents(conn)
        self._deduplicate_audio_assets(conn)
        self._deduplicate_asr_jobs(conn)
        self._deduplicate_embedding_jobs(conn)
        processing_columns = {row['name'] for row in conn.execute('PRAGMA table_info(processing_jobs)').fetchall()}
        if 'job_type' not in processing_columns:
            conn.execute("ALTER TABLE processing_jobs ADD COLUMN job_type TEXT NOT NULL DEFAULT ''")
        if 'status' not in processing_columns:
            conn.execute("ALTER TABLE processing_jobs ADD COLUMN status TEXT NOT NULL DEFAULT 'queued'")
        if 'total_count' not in processing_columns:
            conn.execute("ALTER TABLE processing_jobs ADD COLUMN total_count INTEGER NOT NULL DEFAULT 0")
        if 'processed_count' not in processing_columns:
            conn.execute("ALTER TABLE processing_jobs ADD COLUMN processed_count INTEGER NOT NULL DEFAULT 0")
        if 'success_count' not in processing_columns:
            conn.execute("ALTER TABLE processing_jobs ADD COLUMN success_count INTEGER NOT NULL DEFAULT 0")
        if 'failed_count' not in processing_columns:
            conn.execute("ALTER TABLE processing_jobs ADD COLUMN failed_count INTEGER NOT NULL DEFAULT 0")
        if 'paused' not in processing_columns:
            conn.execute("ALTER TABLE processing_jobs ADD COLUMN paused INTEGER NOT NULL DEFAULT 0")
        if 'cancelled' not in processing_columns:
            conn.execute("ALTER TABLE processing_jobs ADD COLUMN cancelled INTEGER NOT NULL DEFAULT 0")
        if 'filter_snapshot_json' not in processing_columns:
            conn.execute("ALTER TABLE processing_jobs ADD COLUMN filter_snapshot_json TEXT NOT NULL DEFAULT '{}'")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_items_platform_url ON items(source_platform, url) WHERE url <> ''")
        conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_knowledge_documents_item_type ON knowledge_documents(item_id, document_type)')
        conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_audio_assets_item_type ON audio_assets(item_id, asset_type)')
        conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_asr_jobs_item_asset_provider_model ON asr_jobs(item_id, audio_asset_id, provider, model_name)')
        conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_embedding_jobs_document_chunk_provider_model ON embedding_jobs(knowledge_document_id, knowledge_chunk_id, provider, model_name)')

    def _deduplicate_items_by_platform_url(self, conn: sqlite3.Connection) -> None:
        """?????????????????"""
        duplicate_rows = conn.execute(
            """
            SELECT older.id
            FROM items AS older
            JOIN items AS newer
              ON older.source_platform = newer.source_platform
             AND older.url = newer.url
             AND older.url <> ''
             AND older.id < newer.id
            """
        ).fetchall()
        duplicate_ids = [int(row['id']) for row in duplicate_rows]
        if not duplicate_ids:
            return
        placeholders = ','.join('?' for _ in duplicate_ids)
        conn.execute(f'DELETE FROM items WHERE id IN ({placeholders})', tuple(duplicate_ids))
        conn.execute(f'DELETE FROM item_search WHERE rowid IN ({placeholders})', tuple(duplicate_ids))

    def _deduplicate_knowledge_documents(self, conn: sqlite3.Connection) -> None:
        """??????????????????"""
        groups = conn.execute(
            """
            SELECT item_id, document_type, MIN(id) AS keep_id
            FROM knowledge_documents
            GROUP BY item_id, document_type
            HAVING COUNT(*) > 1
            """
        ).fetchall()
        for row in groups:
            keep_id = int(row['keep_id'])
            duplicates = conn.execute(
                'SELECT id FROM knowledge_documents WHERE item_id = ? AND document_type = ? AND id <> ?',
                (int(row['item_id']), row['document_type'], keep_id),
            ).fetchall()
            for duplicate in duplicates:
                duplicate_id = int(duplicate['id'])
                conn.execute('UPDATE knowledge_chunks SET knowledge_document_id = ? WHERE knowledge_document_id = ?', (keep_id, duplicate_id))
                conn.execute('UPDATE embedding_jobs SET knowledge_document_id = ? WHERE knowledge_document_id = ?', (keep_id, duplicate_id))
                conn.execute('DELETE FROM knowledge_documents WHERE id = ?', (duplicate_id,))

    def _deduplicate_audio_assets(self, conn: sqlite3.Connection) -> None:
        """??????????????????"""
        groups = conn.execute(
            """
            SELECT item_id, asset_type, MIN(id) AS keep_id
            FROM audio_assets
            GROUP BY item_id, asset_type
            HAVING COUNT(*) > 1
            """
        ).fetchall()
        for row in groups:
            keep_id = int(row['keep_id'])
            duplicates = conn.execute(
                'SELECT id FROM audio_assets WHERE item_id = ? AND asset_type = ? AND id <> ?',
                (int(row['item_id']), row['asset_type'], keep_id),
            ).fetchall()
            for duplicate in duplicates:
                duplicate_id = int(duplicate['id'])
                conn.execute('UPDATE asr_jobs SET audio_asset_id = ? WHERE audio_asset_id = ?', (keep_id, duplicate_id))
                conn.execute('DELETE FROM audio_assets WHERE id = ?', (duplicate_id,))

    def _deduplicate_asr_jobs(self, conn: sqlite3.Connection) -> None:
        """??????????????????????"""
        groups = conn.execute(
            """
            SELECT item_id, audio_asset_id, provider, model_name, MIN(id) AS keep_id
            FROM asr_jobs
            GROUP BY item_id, audio_asset_id, provider, model_name
            HAVING COUNT(*) > 1
            """
        ).fetchall()
        for row in groups:
            keep_id = int(row['keep_id'])
            duplicates = conn.execute(
                'SELECT id FROM asr_jobs WHERE item_id = ? AND audio_asset_id = ? AND provider = ? AND model_name = ? AND id <> ?',
                (int(row['item_id']), int(row['audio_asset_id']), row['provider'], row['model_name'], keep_id),
            ).fetchall()
            for duplicate in duplicates:
                conn.execute('DELETE FROM asr_jobs WHERE id = ?', (int(duplicate['id']),))

    def _deduplicate_embedding_jobs(self, conn: sqlite3.Connection) -> None:
        """????????????????"""
        groups = conn.execute(
            """
            SELECT knowledge_document_id, knowledge_chunk_id, provider, model_name, MIN(id) AS keep_id
            FROM embedding_jobs
            GROUP BY knowledge_document_id, knowledge_chunk_id, provider, model_name
            HAVING COUNT(*) > 1
            """
        ).fetchall()
        for row in groups:
            keep_id = int(row['keep_id'])
            duplicates = conn.execute(
                'SELECT id FROM embedding_jobs WHERE knowledge_document_id = ? AND knowledge_chunk_id = ? AND provider = ? AND model_name = ? AND id <> ?',
                (int(row['knowledge_document_id']), int(row['knowledge_chunk_id']), row['provider'], row['model_name'], keep_id),
            ).fetchall()
            for duplicate in duplicates:
                conn.execute('DELETE FROM embedding_jobs WHERE id = ?', (int(duplicate['id']),))

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.database_path))
        conn.row_factory = sqlite3.Row
        return conn

    def execute(self, sql: str, parameters: Iterable = ()) -> int:
        with self.connect() as conn:
            cursor = conn.execute(sql, tuple(parameters))
            conn.commit()
            return int(cursor.lastrowid)

    def execute_many(self, sql: str, rows: Iterable[Iterable]) -> None:
        with self.connect() as conn:
            conn.executemany(sql, list(rows))
            conn.commit()

    def fetch_all(self, sql: str, parameters: Iterable = ()): 
        with self.connect() as conn:
            return conn.execute(sql, tuple(parameters)).fetchall()

    def fetch_one(self, sql: str, parameters: Iterable = ()) -> Optional[sqlite3.Row]:
        with self.connect() as conn:
            return conn.execute(sql, tuple(parameters)).fetchone()



