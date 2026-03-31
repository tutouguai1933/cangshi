"""来源连接和收藏夹记录的仓储实现。"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from packages.core.models import (
    SourceCollectionInput,
    SourceCollectionRecord,
    SourceConnectionInput,
    SourceConnectionRecord,
    utc_now_iso,
)


class SourceRepository:
    def __init__(self, db):
        self._db = db

    def create_connection(self, connection: SourceConnectionInput) -> SourceConnectionRecord:
        now = utc_now_iso()
        sql = """
        INSERT INTO source_connections (
            platform, account_name, auth_mode, status, session_payload_json, profile_path,
            last_checked_at, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        connection_id = self._db.execute(
            sql,
            (
                connection.platform,
                connection.account_name,
                connection.auth_mode,
                connection.status,
                json.dumps(connection.session_payload, ensure_ascii=False),
                connection.profile_path,
                connection.last_checked_at,
                now,
                now,
            ),
        )
        return self.get_connection(connection_id)

    def get_connection(self, connection_id: int) -> Optional[SourceConnectionRecord]:
        row = self._db.fetch_one(
            """
            SELECT id, platform, account_name, auth_mode, status, session_payload_json, profile_path,
                   last_checked_at, created_at, updated_at
            FROM source_connections
            WHERE id = ?
            """,
            (connection_id,),
        )
        if row is None:
            return None
        return self._row_to_connection(row)

    def list_connections(self, platform: str = '', status: str = ''):
        clauses = []
        parameters = []
        if platform:
            clauses.append('platform = ?')
            parameters.append(platform)
        if status:
            clauses.append('status = ?')
            parameters.append(status)

        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        rows = self._db.fetch_all(
            f"""
            SELECT id, platform, account_name, auth_mode, status, session_payload_json, profile_path,
                   last_checked_at, created_at, updated_at
            FROM source_connections
            {where_sql}
            ORDER BY id DESC
            """,
            tuple(parameters),
        )
        return [self._row_to_connection(row) for row in rows]

    def update_connection(
        self,
        connection_id: int,
        *,
        account_name: Optional[str] = None,
        auth_mode: Optional[str] = None,
        status: Optional[str] = None,
        session_payload: Optional[Dict[str, Any]] = None,
        profile_path: Optional[str] = None,
        last_checked_at: Optional[str] = None,
    ) -> Optional[SourceConnectionRecord]:
        updates = []
        parameters = []

        if account_name is not None:
            updates.append('account_name = ?')
            parameters.append(account_name)
        if auth_mode is not None:
            updates.append('auth_mode = ?')
            parameters.append(auth_mode)
        if status is not None:
            updates.append('status = ?')
            parameters.append(status)
        if session_payload is not None:
            updates.append('session_payload_json = ?')
            parameters.append(json.dumps(session_payload, ensure_ascii=False))
        if profile_path is not None:
            updates.append('profile_path = ?')
            parameters.append(profile_path)
        if last_checked_at is not None:
            updates.append('last_checked_at = ?')
            parameters.append(last_checked_at)

        if not updates:
            return self.get_connection(connection_id)

        updates.append('updated_at = ?')
        parameters.append(utc_now_iso())
        parameters.append(connection_id)
        self._db.execute(
            f"UPDATE source_connections SET {', '.join(updates)} WHERE id = ?",
            tuple(parameters),
        )
        return self.get_connection(connection_id)

    def delete_connection(self, connection_id: int) -> bool:
        if self.get_connection(connection_id) is None:
            return False
        self._db.execute('DELETE FROM source_connections WHERE id = ?', (connection_id,))
        return True

    def create_collection(self, collection: SourceCollectionInput) -> SourceCollectionRecord:
        now = utc_now_iso()
        sql = """
        INSERT INTO source_collections (
            source_connection_id, platform, external_id, name, description, item_count,
            sync_status, last_synced_at, raw_payload_json, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        collection_id = self._db.execute(
            sql,
            (
                collection.source_connection_id,
                collection.platform,
                collection.external_id,
                collection.name,
                collection.description,
                collection.item_count,
                collection.sync_status,
                collection.last_synced_at,
                json.dumps(collection.raw_payload, ensure_ascii=False),
                now,
                now,
            ),
        )
        return self.get_collection(collection_id)

    def get_collection(self, collection_id: int) -> Optional[SourceCollectionRecord]:
        row = self._db.fetch_one(
            """
            SELECT id, source_connection_id, platform, external_id, name, description, item_count,
                   sync_status, last_synced_at, raw_payload_json, created_at, updated_at
            FROM source_collections
            WHERE id = ?
            """,
            (collection_id,),
        )
        if row is None:
            return None
        return self._row_to_collection(row)

    def get_collection_by_external_id(self, source_connection_id: int, external_id: str) -> Optional[SourceCollectionRecord]:
        row = self._db.fetch_one(
            """
            SELECT id, source_connection_id, platform, external_id, name, description, item_count,
                   sync_status, last_synced_at, raw_payload_json, created_at, updated_at
            FROM source_collections
            WHERE source_connection_id = ? AND external_id = ?
            """,
            (source_connection_id, external_id),
        )
        if row is None:
            return None
        return self._row_to_collection(row)

    def list_collections(self, source_connection_id: int = 0, platform: str = '', sync_status: str = ''):
        clauses = []
        parameters = []
        if source_connection_id:
            clauses.append('source_connection_id = ?')
            parameters.append(source_connection_id)
        if platform:
            clauses.append('platform = ?')
            parameters.append(platform)
        if sync_status:
            clauses.append('sync_status = ?')
            parameters.append(sync_status)

        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        rows = self._db.fetch_all(
            f"""
            SELECT id, source_connection_id, platform, external_id, name, description, item_count,
                   sync_status, last_synced_at, raw_payload_json, created_at, updated_at
            FROM source_collections
            {where_sql}
            ORDER BY id DESC
            """,
            tuple(parameters),
        )
        return [self._row_to_collection(row) for row in rows]

    def update_collection(
        self,
        collection_id: int,
        *,
        name: Optional[str] = None,
        description: Optional[str] = None,
        item_count: Optional[int] = None,
        sync_status: Optional[str] = None,
        last_synced_at: Optional[str] = None,
        raw_payload: Optional[Dict[str, Any]] = None,
    ) -> Optional[SourceCollectionRecord]:
        updates = []
        parameters = []

        if name is not None:
            updates.append('name = ?')
            parameters.append(name)
        if description is not None:
            updates.append('description = ?')
            parameters.append(description)
        if item_count is not None:
            updates.append('item_count = ?')
            parameters.append(item_count)
        if sync_status is not None:
            updates.append('sync_status = ?')
            parameters.append(sync_status)
        if last_synced_at is not None:
            updates.append('last_synced_at = ?')
            parameters.append(last_synced_at)
        if raw_payload is not None:
            updates.append('raw_payload_json = ?')
            parameters.append(json.dumps(raw_payload, ensure_ascii=False))

        if not updates:
            return self.get_collection(collection_id)

        updates.append('updated_at = ?')
        parameters.append(utc_now_iso())
        parameters.append(collection_id)
        self._db.execute(
            f"UPDATE source_collections SET {', '.join(updates)} WHERE id = ?",
            tuple(parameters),
        )
        return self.get_collection(collection_id)

    def delete_collection(self, collection_id: int) -> bool:
        if self.get_collection(collection_id) is None:
            return False
        self._db.execute('DELETE FROM source_collections WHERE id = ?', (collection_id,))
        return True

    def _row_to_connection(self, row) -> SourceConnectionRecord:
        return SourceConnectionRecord(
            id=row['id'],
            platform=row['platform'],
            account_name=row['account_name'],
            auth_mode=row['auth_mode'],
            status=row['status'],
            session_payload=json.loads(row['session_payload_json']),
            profile_path=row['profile_path'],
            last_checked_at=row['last_checked_at'],
            created_at=row['created_at'],
            updated_at=row['updated_at'],
        )

    def _row_to_collection(self, row) -> SourceCollectionRecord:
        return SourceCollectionRecord(
            id=row['id'],
            source_connection_id=row['source_connection_id'],
            platform=row['platform'],
            external_id=row['external_id'],
            name=row['name'],
            description=row['description'],
            item_count=row['item_count'],
            sync_status=row['sync_status'],
            last_synced_at=row['last_synced_at'],
            raw_payload=json.loads(row['raw_payload_json']),
            created_at=row['created_at'],
            updated_at=row['updated_at'],
        )