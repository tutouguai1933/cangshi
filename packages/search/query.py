from __future__ import annotations

from packages.core.models import SearchResult


class SearchService:
    def __init__(self, db):
        self._db = db

    def search(self, query: str, limit: int = 20):
        rows = self._db.fetch_all(
            """
            SELECT
                i.id,
                i.title,
                i.source_platform,
                i.category_primary,
                bm25(item_search) AS score,
                snippet(item_search, 1, '[', ']', '...', 12) AS snippet_text
            FROM item_search
            JOIN items i ON i.id = item_search.rowid
            WHERE item_search MATCH ?
            ORDER BY score
            LIMIT ?
            """,
            (query, limit),
        )

        if not rows:
            rows = self._db.fetch_all(
                """
                SELECT
                    id,
                    title,
                    source_platform,
                    category_primary,
                    0.0 AS score,
                    substr(COALESCE(content_text, summary, title, ''), 1, 160) AS snippet_text
                FROM items
                WHERE title LIKE ? OR content_text LIKE ? OR summary LIKE ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (f"%{query}%", f"%{query}%", f"%{query}%", limit),
            )

        return [
            SearchResult(
                item_id=row["id"],
                title=row["title"],
                source_platform=row["source_platform"],
                category_primary=row["category_primary"],
                score=row["score"],
                snippet=row["snippet_text"] or "",
            )
            for row in rows
        ]
