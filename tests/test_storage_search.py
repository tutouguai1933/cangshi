from __future__ import annotations

from pathlib import Path

from packages.core.models import ItemInput
from packages.search.query import SearchService
from packages.storage.db import Database
from packages.storage.item_repository import ItemRepository


def test_sqlite_storage_and_fts_search(tmp_path: Path):
    db = Database(tmp_path / "app.db")
    db.initialize()

    repo = ItemRepository(db)
    created = repo.create_item(
        ItemInput(
            source_type="json_import",
            source_platform="custom",
            url="https://example.com/recipe",
            title="周末做饭菜谱",
            content_text="这是一篇关于红烧肉做法的收藏内容。",
            tags=["做饭"],
            category_primary="生活",
            category_secondary="做饭",
        )
    )

    assert created.id > 0

    search_service = SearchService(db)
    results = search_service.search("做饭")

    assert len(results) == 1
    assert results[0].item_id == created.id
