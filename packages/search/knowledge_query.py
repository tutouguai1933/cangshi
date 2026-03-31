from __future__ import annotations


class KnowledgeSearchService:
    def __init__(self, db):
        self._db = db

    def search(self, query: str, limit: int = 20, platform: str = ''):
        clauses = ['(kd.title LIKE ? OR kd.content_text LIKE ? OR kd.summary LIKE ? OR kc.text LIKE ?)']
        parameters = [f'%{query}%', f'%{query}%', f'%{query}%', f'%{query}%']
        if platform:
            clauses.append('kd.source_platform = ?')
            parameters.append(platform)
        where_sql = ' AND '.join(clauses)
        rows = self._db.fetch_all(
            f"""
            SELECT
                kd.id AS knowledge_document_id,
                kd.item_id AS item_id,
                kd.title AS title,
                kd.source_platform AS source_platform,
                kd.source_type AS source_type,
                kd.source_url AS source_url,
                kc.text AS chunk_text,
                i.author AS author,
                i.category_primary AS category_primary,
                i.summary AS item_summary,
                i.content_text AS item_content
            FROM knowledge_documents kd
            LEFT JOIN knowledge_chunks kc ON kc.knowledge_document_id = kd.id
            LEFT JOIN items i ON i.id = kd.item_id
            WHERE {where_sql}
            ORDER BY kd.id DESC, kc.chunk_index ASC
            LIMIT ?
            """,
            tuple(parameters + [limit]),
        )
        results = []
        seen_document_ids = set()
        for row in rows:
            document_id = int(row['knowledge_document_id'])
            if document_id in seen_document_ids:
                continue
            seen_document_ids.add(document_id)
            snippet = row['chunk_text'] or row['item_summary'] or row['item_content'] or row['title'] or ''
            results.append(
                {
                    'knowledge_document_id': document_id,
                    'item_id': int(row['item_id'] or 0),
                    'title': row['title'] or '',
                    'source_platform': row['source_platform'] or '',
                    'source_type': row['source_type'] or '',
                    'source_url': row['source_url'] or '',
                    'author': row['author'] or '',
                    'category_primary': row['category_primary'] or '',
                    'snippet': snippet[:200],
                    'detail_url': f"/items/{int(row['item_id'] or 0)}" if int(row['item_id'] or 0) else '',
                }
            )
        return results
