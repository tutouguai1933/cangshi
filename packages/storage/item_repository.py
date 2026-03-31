"""内容项仓储，负责内容写入、筛选、状态聚合和分类补全。"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from packages.core.classification import VIDEO_SOURCE_TYPES, infer_taxonomy
from packages.core.models import ItemInput, ItemRecord, utc_now_iso


STATE_FILTERS = {
    'unindexed',
    'indexed',
    'video_pending_asr',
    'video_asr_completed',
    'embedding_running',
}


class ItemRepository:
    """管理内容项的持久化和查询。"""

    def __init__(self, db):
        self._db = db

    def create_items(self, items, import_job_id: int = 0):
        """批量写入内容项。"""
        created = []
        for item in items:
            created.append(self.create_item(item, import_job_id=import_job_id))
        return created

    def create_item(self, item: ItemInput, import_job_id: int = 0) -> ItemRecord:
        """写入单条内容项并建立搜索索引。"""
        normalized_item = self._normalize_item_input(item)
        now = utc_now_iso()
        sql = """
        INSERT INTO items (
            import_job_id, source_type, source_platform, url, title,
            source_connection_id, source_collection_id, sync_job_id,
            author, saved_at, published_at,
            content_text, summary, tags_json, category_primary, category_secondary,
            scenes_json, raw_payload_json, status, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
        """
        try:
            item_id = self._db.execute(
                sql,
                (
                    import_job_id,
                    normalized_item.source_type,
                    normalized_item.source_platform,
                    normalized_item.url,
                    normalized_item.title,
                    normalized_item.source_connection_id,
                    normalized_item.source_collection_id,
                    normalized_item.sync_job_id,
                    normalized_item.author,
                    normalized_item.saved_at,
                    normalized_item.published_at,
                    normalized_item.content_text,
                    normalized_item.summary,
                    json.dumps(normalized_item.tags, ensure_ascii=False),
                    normalized_item.category_primary,
                    normalized_item.category_secondary,
                    json.dumps(normalized_item.scenes, ensure_ascii=False),
                    json.dumps(normalized_item.raw_payload, ensure_ascii=False),
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError:
            existing = self.find_item_by_platform_url(normalized_item.source_platform, normalized_item.url)
            if existing is None:
                raise
            return existing
        self._index_item(item_id=item_id, item=normalized_item)
        return self.get_item(item_id)

    def find_item_by_platform_url(self, platform: str, url: str):
        """按平台和链接查找是否已存在内容项。"""
        row = self._db.fetch_one(
            'SELECT * FROM items WHERE source_platform = ? AND url = ? ORDER BY id DESC LIMIT 1',
            (platform, url),
        )
        if row is None:
            return None
        return self._row_to_record(row)

    def list_items(self, limit: int = 20, offset: int = 0, platform: str = '', category: str = '', source_type: str = '', tag: str = '', query: str = ''):
        """按筛选条件返回内容列表。"""
        clauses, parameters = self._build_basic_filters(
            platform=platform,
            category=category,
            source_type=source_type,
            tag=tag,
            query=query,
            alias='',
        )
        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        sql = f"""
        SELECT *
        FROM items
        {where_sql}
        ORDER BY id DESC
        LIMIT ? OFFSET ?
        """
        parameters.extend([limit, offset])
        rows = self._db.fetch_all(sql, tuple(parameters))
        return [self._row_to_record(row) for row in rows]

    def list_item_library_rows(self, limit: int = 20, offset: int = 0, platform: str = '', category: str = '', source_type: str = '', tag: str = '', query: str = '', state: str = '') -> list[dict[str, Any]]:
        """返回内容库工作台需要的聚合状态。"""
        clauses, parameters = self._build_basic_filters(
            platform=platform,
            category=category,
            source_type=source_type,
            tag=tag,
            query=query,
            alias='i',
        )
        state_clause, state_parameters = self._build_state_filter(state)
        if state_clause:
            clauses.append(state_clause)
            parameters.extend(state_parameters)
        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        sql = f"""
        SELECT
            i.*,
            EXISTS(SELECT 1 FROM knowledge_documents kd WHERE kd.item_id = i.id) AS has_document,
            EXISTS(
                SELECT 1
                FROM embedding_jobs ej
                INNER JOIN knowledge_documents kd ON kd.id = ej.knowledge_document_id
                WHERE kd.item_id = i.id AND ej.status = 'completed'
            ) AS has_completed_embedding,
            EXISTS(
                SELECT 1
                FROM embedding_jobs ej
                INNER JOIN knowledge_documents kd ON kd.id = ej.knowledge_document_id
                WHERE kd.item_id = i.id AND ej.status = 'running'
            ) AS has_running_embedding,
            EXISTS(
                SELECT 1
                FROM embedding_jobs ej
                INNER JOIN knowledge_documents kd ON kd.id = ej.knowledge_document_id
                WHERE kd.item_id = i.id AND ej.status = 'failed'
            ) AS has_failed_embedding,
            EXISTS(SELECT 1 FROM asr_jobs aj WHERE aj.item_id = i.id AND aj.status = 'completed') AS has_completed_asr,
            EXISTS(SELECT 1 FROM asr_jobs aj WHERE aj.item_id = i.id AND aj.status = 'running') AS has_running_asr,
            EXISTS(SELECT 1 FROM asr_jobs aj WHERE aj.item_id = i.id AND aj.status = 'failed') AS has_failed_asr
        FROM items i
        {where_sql}
        ORDER BY i.id DESC
        LIMIT ? OFFSET ?
        """
        parameters.extend([limit, offset])
        rows = self._db.fetch_all(sql, tuple(parameters))
        return [self._row_to_library_row(row) for row in rows]

    def count_items(self, platform: str = '', category: str = '', source_type: str = '', tag: str = '', query: str = '', state: str = '') -> int:
        """统计筛选条件下的内容数量。"""
        clauses, parameters = self._build_basic_filters(
            platform=platform,
            category=category,
            source_type=source_type,
            tag=tag,
            query=query,
            alias='i',
        )
        state_clause, state_parameters = self._build_state_filter(state)
        if state_clause:
            clauses.append(state_clause)
            parameters.extend(state_parameters)
        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        row = self._db.fetch_one(f'SELECT COUNT(*) AS count FROM items i {where_sql}', tuple(parameters))
        return int(row['count']) if row else 0

    def list_item_ids_for_processing(self, *, platform: str = '', category: str = '', source_type: str = '', tag: str = '', query: str = '', state: str = '', only_video: bool = False, limit: int = 0) -> list[int]:
        """按当前筛选条件返回可批量处理的内容 ID。"""
        clauses, parameters = self._build_basic_filters(
            platform=platform,
            category=category,
            source_type=source_type,
            tag=tag,
            query=query,
            alias='i',
        )
        if only_video:
            video_clauses = [f"LOWER(i.source_type) = ?" for _ in VIDEO_SOURCE_TYPES]
            clauses.append('(' + ' OR '.join(video_clauses) + ')')
            parameters.extend(sorted(VIDEO_SOURCE_TYPES))
        state_clause, state_parameters = self._build_state_filter(state)
        if state_clause:
            clauses.append(state_clause)
            parameters.extend(state_parameters)
        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        limit_sql = f' LIMIT {int(limit)}' if int(limit or 0) > 0 else ''
        rows = self._db.fetch_all(
            f'SELECT i.id FROM items i {where_sql} ORDER BY i.id DESC{limit_sql}',
            tuple(parameters),
        )
        return [int(row['id']) for row in rows]

    def list_recent_items(self, limit: int = 5, platform: str = '', source_type: str = ''):
        """读取最近入库的内容，供同步结果摘要使用。"""
        clauses = []
        parameters = []

        if platform:
            clauses.append('source_platform = ?')
            parameters.append(platform)
        if source_type:
            clauses.append('source_type = ?')
            parameters.append(source_type)

        where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        rows = self._db.fetch_all(
            f"""
            SELECT *
            FROM items
            {where_sql}
            ORDER BY id DESC
            LIMIT ?
            """,
            tuple(parameters + [limit]),
        )
        return [self._row_to_record(row) for row in rows]

    def list_recent_items_by_platform_and_source_type(self, platform: str, source_type: str, limit: int = 5):
        """按平台和来源类型读取最近入库的内容。"""
        return self.list_recent_items(limit=limit, platform=platform, source_type=source_type)

    def list_recent_items_for_job(self, import_job_id: int, limit: int = 5):
        """读取某个导入任务最近生成的内容。"""
        rows = self._db.fetch_all(
            """
            SELECT *
            FROM items
            WHERE import_job_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (import_job_id, limit),
        )
        return [self._row_to_record(row) for row in rows]

    def list_items_for_source_collection(self, source_collection_id: int, limit: int = 100):
        """按来源收藏夹读取内容。"""
        rows = self._db.fetch_all(
            'SELECT * FROM items WHERE source_collection_id = ? ORDER BY id DESC LIMIT ?',
            (source_collection_id, limit),
        )
        return [self._row_to_record(row) for row in rows]

    def list_platforms(self):
        """列出已有平台。"""
        rows = self._db.fetch_all("SELECT DISTINCT source_platform FROM items WHERE source_platform <> '' ORDER BY source_platform ASC")
        return [row['source_platform'] for row in rows]

    def list_categories(self):
        """列出已有一级分类。"""
        rows = self._db.fetch_all("SELECT DISTINCT category_primary FROM items WHERE category_primary <> '' ORDER BY category_primary ASC")
        return [row['category_primary'] for row in rows]

    def list_source_types(self):
        """列出已有来源类型。"""
        rows = self._db.fetch_all("SELECT DISTINCT source_type FROM items WHERE source_type <> '' ORDER BY source_type ASC")
        return [row['source_type'] for row in rows]

    def get_item(self, item_id: int):
        """按 ID 读取内容项。"""
        row = self._db.fetch_one('SELECT * FROM items WHERE id = ?', (item_id,))
        if row is None:
            return None
        return self._row_to_record(row)

    def update_item_text(self, item_id: int, content_text: str, summary: str = ''):
        """更新内容项正文，并重新写入搜索索引。"""
        existing = self.get_item(item_id)
        if existing is None:
            return None
        now = utc_now_iso()
        final_summary = summary or existing.summary
        self._db.execute(
            'UPDATE items SET content_text = ?, summary = ?, updated_at = ? WHERE id = ?',
            (content_text, final_summary, now, item_id),
        )
        item = self.get_item(item_id)
        if item is not None:
            self._index_item(item_id, item)
        return item

    def update_item_taxonomy(self, item_id: int, *, tags: list[str] | None = None, category_primary: str = '', category_secondary: str = ''):
        """更新内容项的标签和分类。"""
        existing = self.get_item(item_id)
        if existing is None:
            return None
        final_tags = [str(tag).strip() for tag in list(tags or existing.tags) if str(tag).strip()]
        final_primary = str(category_primary or existing.category_primary).strip()
        final_secondary = str(category_secondary or existing.category_secondary).strip()
        now = utc_now_iso()
        self._db.execute(
            'UPDATE items SET tags_json = ?, category_primary = ?, category_secondary = ?, updated_at = ? WHERE id = ?',
            (json.dumps(final_tags, ensure_ascii=False), final_primary, final_secondary, now, item_id),
        )
        item = self.get_item(item_id)
        if item is not None:
            self._index_item(item_id, item)
        return item

    def repair_missing_taxonomy(self, limit: int = 1000, platform: str = '') -> dict[str, int]:
        """为缺少分类或标签的内容补全建议分类。"""
        clauses = ["(tags_json = '[]' OR tags_json = '' OR category_primary = '' OR category_secondary = '')"]
        parameters: list[Any] = []
        if platform:
            clauses.append('source_platform = ?')
            parameters.append(platform)
        where_sql = ' AND '.join(clauses)
        rows = self._db.fetch_all(
            f'SELECT * FROM items WHERE {where_sql} ORDER BY id ASC LIMIT ?',
            tuple(parameters + [limit]),
        )
        updated = 0
        scanned = 0
        for row in rows:
            scanned += 1
            record = self._row_to_record(row)
            original_tags = list(record.tags)
            original_primary = record.category_primary
            original_secondary = record.category_secondary
            normalized = self._normalize_item_record(record)
            if normalized.tags != original_tags or normalized.category_primary != original_primary or normalized.category_secondary != original_secondary:
                self.update_item_taxonomy(
                    record.id,
                    tags=normalized.tags,
                    category_primary=normalized.category_primary,
                    category_secondary=normalized.category_secondary,
                )
                updated += 1
        return {'scanned': scanned, 'updated': updated}

    def repair_taxonomy_for_item_ids(self, item_ids: list[int]) -> dict[str, int]:
        """只为指定内容补全分类和标签。"""
        cleaned_ids = [int(value) for value in list(item_ids or []) if int(value) > 0]
        if not cleaned_ids:
            return {'scanned': 0, 'updated': 0}
        placeholders = ','.join('?' for _ in cleaned_ids)
        rows = self._db.fetch_all(
            f'SELECT * FROM items WHERE id IN ({placeholders}) ORDER BY id ASC',
            tuple(cleaned_ids),
        )
        updated = 0
        scanned = 0
        for row in rows:
            scanned += 1
            record = self._row_to_record(row)
            original_tags = list(record.tags)
            original_primary = record.category_primary
            original_secondary = record.category_secondary
            normalized = self._normalize_item_record(record)
            if normalized.tags != original_tags or normalized.category_primary != original_primary or normalized.category_secondary != original_secondary:
                self.update_item_taxonomy(
                    record.id,
                    tags=normalized.tags,
                    category_primary=normalized.category_primary,
                    category_secondary=normalized.category_secondary,
                )
                updated += 1
        return {'scanned': scanned, 'updated': updated}

    def _build_basic_filters(self, *, platform: str, category: str, source_type: str, tag: str, query: str, alias: str = '') -> tuple[list[str], list[Any]]:
        clauses: list[str] = []
        parameters: list[Any] = []
        prefix = f'{alias}.' if alias else ''
        if platform:
            clauses.append(f'{prefix}source_platform = ?')
            parameters.append(platform)
        if category:
            clauses.append(f'{prefix}category_primary = ?')
            parameters.append(category)
        if source_type:
            clauses.append(f'{prefix}source_type = ?')
            parameters.append(source_type)
        if tag:
            clauses.append(f'{prefix}tags_json LIKE ?')
            parameters.append(f'%{tag}%')
        if query:
            clauses.append(f'({prefix}title LIKE ? OR {prefix}content_text LIKE ? OR {prefix}summary LIKE ?)')
            like = f'%{query}%'
            parameters.extend([like, like, like])
        return clauses, parameters

    def _build_state_filter(self, state: str) -> tuple[str, list[Any]]:
        clean_state = str(state or '').strip()
        if clean_state not in STATE_FILTERS:
            return '', []
        if clean_state == 'unindexed':
            return "NOT EXISTS (SELECT 1 FROM embedding_jobs ej INNER JOIN knowledge_documents kd ON kd.id = ej.knowledge_document_id WHERE kd.item_id = i.id AND ej.status = 'completed')", []
        if clean_state == 'indexed':
            return "EXISTS (SELECT 1 FROM embedding_jobs ej INNER JOIN knowledge_documents kd ON kd.id = ej.knowledge_document_id WHERE kd.item_id = i.id AND ej.status = 'completed')", []
        if clean_state == 'video_pending_asr':
            placeholders = ','.join('?' for _ in VIDEO_SOURCE_TYPES)
            return f"LOWER(i.source_type) IN ({placeholders}) AND NOT EXISTS (SELECT 1 FROM asr_jobs aj WHERE aj.item_id = i.id AND aj.status = 'completed')", sorted(VIDEO_SOURCE_TYPES)
        if clean_state == 'video_asr_completed':
            placeholders = ','.join('?' for _ in VIDEO_SOURCE_TYPES)
            return f"LOWER(i.source_type) IN ({placeholders}) AND EXISTS (SELECT 1 FROM asr_jobs aj WHERE aj.item_id = i.id AND aj.status = 'completed')", sorted(VIDEO_SOURCE_TYPES)
        if clean_state == 'embedding_running':
            return "EXISTS (SELECT 1 FROM embedding_jobs ej INNER JOIN knowledge_documents kd ON kd.id = ej.knowledge_document_id WHERE kd.item_id = i.id AND ej.status = 'running')", []
        return '', []

    def _normalize_item_input(self, item: ItemInput) -> ItemInput:
        taxonomy = infer_taxonomy(
            source_platform=item.source_platform,
            source_type=item.source_type,
            title=item.title,
            summary=item.summary,
            content_text=item.content_text,
            tags=item.tags,
            category_primary=item.category_primary,
            category_secondary=item.category_secondary,
        )
        return ItemInput(
            source_type=item.source_type,
            source_platform=item.source_platform,
            url=item.url,
            title=item.title,
            source_connection_id=item.source_connection_id,
            source_collection_id=item.source_collection_id,
            sync_job_id=item.sync_job_id,
            author=item.author,
            saved_at=item.saved_at,
            published_at=item.published_at,
            content_text=item.content_text,
            summary=item.summary,
            tags=taxonomy['tags'],
            category_primary=taxonomy['category_primary'],
            category_secondary=taxonomy['category_secondary'],
            scenes=item.scenes,
            raw_payload=item.raw_payload,
        )

    def _normalize_item_record(self, item: ItemRecord) -> ItemRecord:
        taxonomy = infer_taxonomy(
            source_platform=item.source_platform,
            source_type=item.source_type,
            title=item.title,
            summary=item.summary,
            content_text=item.content_text,
            tags=item.tags,
            category_primary=item.category_primary,
            category_secondary=item.category_secondary,
        )
        item.tags = taxonomy['tags']
        item.category_primary = taxonomy['category_primary']
        item.category_secondary = taxonomy['category_secondary']
        return item

    def _row_to_library_row(self, row) -> dict[str, Any]:
        item = self._normalize_item_record(self._row_to_record(row))
        source_type = str(item.source_type or '').strip().lower()
        is_video = source_type in VIDEO_SOURCE_TYPES
        has_document = bool(int(row['has_document'] or 0))
        has_completed_embedding = bool(int(row['has_completed_embedding'] or 0))
        has_running_embedding = bool(int(row['has_running_embedding'] or 0))
        has_failed_embedding = bool(int(row['has_failed_embedding'] or 0))
        has_completed_asr = bool(int(row['has_completed_asr'] or 0))
        has_running_asr = bool(int(row['has_running_asr'] or 0))
        has_failed_asr = bool(int(row['has_failed_asr'] or 0))

        retrieval_status = '未检索'
        if has_completed_embedding:
            retrieval_status = '已检索'
        elif has_running_embedding:
            retrieval_status = '检索中'
        elif has_document:
            retrieval_status = '待向量化'
        elif has_failed_embedding:
            retrieval_status = '检索失败'

        embedding_status = '未开始'
        if has_completed_embedding:
            embedding_status = '已完成'
        elif has_running_embedding:
            embedding_status = '运行中'
        elif has_failed_embedding:
            embedding_status = '失败'
        elif has_document:
            embedding_status = '待处理'

        if not is_video:
            asr_status = '不适用'
        elif has_completed_asr:
            asr_status = '已语音识别'
        elif has_running_asr:
            asr_status = '识别中'
        elif has_failed_asr:
            asr_status = '识别失败'
        elif item.source_platform != 'bilibili':
            asr_status = '暂未支持'
        else:
            asr_status = '未语音识别'

        return {
            'item': item,
            'is_video': is_video,
            'retrieval_status': retrieval_status,
            'embedding_status': embedding_status,
            'asr_status': asr_status,
            'has_document': has_document,
            'has_completed_embedding': has_completed_embedding,
            'has_running_embedding': has_running_embedding,
            'has_completed_asr': has_completed_asr,
            'has_running_asr': has_running_asr,
            'effective_tags': item.tags,
            'effective_category_primary': item.category_primary or '未分类',
            'effective_category_secondary': item.category_secondary or '未分类',
        }

    def _index_item(self, item_id: int, item: ItemInput) -> None:
        """把内容写进 FTS 索引。"""
        self._db.execute('DELETE FROM item_search WHERE rowid = ?', (item_id,))
        self._db.execute(
            """
            INSERT INTO item_search (
                rowid, title, content_text, summary, tags, category_primary, category_secondary
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item_id,
                item.title,
                item.content_text,
                item.summary,
                ' '.join(item.tags),
                item.category_primary,
                item.category_secondary,
            ),
        )

    def _row_to_record(self, row) -> ItemRecord:
        """把数据库行转换成内容记录对象。"""
        return ItemRecord(
            id=row['id'],
            import_job_id=row['import_job_id'],
            source_type=row['source_type'],
            source_platform=row['source_platform'],
            url=row['url'],
            title=row['title'],
            source_connection_id=row['source_connection_id'],
            source_collection_id=row['source_collection_id'],
            sync_job_id=row['sync_job_id'],
            author=row['author'],
            saved_at=row['saved_at'],
            published_at=row['published_at'],
            content_text=row['content_text'],
            summary=row['summary'],
            tags=json.loads(row['tags_json']),
            category_primary=row['category_primary'],
            category_secondary=row['category_secondary'],
            scenes=json.loads(row['scenes_json']),
            raw_payload=json.loads(row['raw_payload_json']),
            status=row['status'],
            created_at=row['created_at'],
            updated_at=row['updated_at'],
        )
