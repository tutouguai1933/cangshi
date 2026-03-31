from __future__ import annotations

import json

from packages.core.importers import import_chrome_bookmarks, import_json_items


def test_import_chrome_bookmarks_extracts_urls():
    payload = {
        "roots": {
            "bookmark_bar": {
                "children": [
                    {"type": "url", "name": "FastAPI", "url": "https://fastapi.tiangolo.com/"},
                    {
                        "type": "folder",
                        "name": "Nested",
                        "children": [
                            {"type": "url", "name": "SQLite", "url": "https://www.sqlite.org/"}
                        ],
                    },
                ]
            }
        }
    }

    items = import_chrome_bookmarks(json.dumps(payload, ensure_ascii=False))

    assert len(items) == 2
    assert items[0].source_platform == "chrome"
    assert items[1].url == "https://www.sqlite.org/"


def test_import_json_items_applies_rule_enrichment():
    payload = {
        "items": [
            {
                "title": "AI Agent 学习笔记",
                "url": "https://example.com/ai",
                "content_text": "这是一篇关于 AI agent 与自动化的文章。",
            }
        ]
    }

    items = import_json_items(json.dumps(payload, ensure_ascii=False))

    assert len(items) == 1
    assert "AI" in items[0].tags
    assert items[0].category_primary == "学习"
