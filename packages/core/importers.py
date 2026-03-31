from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List

from packages.core.models import ItemInput
from packages.enrichment.rules import enrich_item


def _iter_chrome_nodes(node: Dict[str, Any]) -> Iterable[Dict[str, Any]]:
    if node.get("type") == "url":
        yield node

    for child in node.get("children", []):
        yield from _iter_chrome_nodes(child)


def import_chrome_bookmarks(content: str) -> List[ItemInput]:
    payload = json.loads(content)
    roots = payload.get("roots", {})
    items: List[ItemInput] = []

    for root in roots.values():
        for node in _iter_chrome_nodes(root):
            item = ItemInput(
                source_type="chrome_bookmarks",
                source_platform="chrome",
                url=node.get("url", ""),
                title=node.get("name", "").strip() or node.get("url", ""),
                author="",
                saved_at=node.get("date_added", ""),
                raw_payload=node,
            )
            items.append(enrich_item(item))

    return items


def import_json_items(content: str) -> List[ItemInput]:
    payload = json.loads(content)
    raw_items = payload.get("items", [])
    items: List[ItemInput] = []

    for raw in raw_items:
        item = ItemInput(
            source_type=raw.get("source_type", "json_import"),
            source_platform=raw.get("source_platform", raw.get("platform", "custom")),
            url=raw.get("url", ""),
            title=raw.get("title", "").strip() or raw.get("url", ""),
            author=raw.get("author", ""),
            saved_at=raw.get("saved_at", ""),
            published_at=raw.get("published_at", ""),
            content_text=raw.get("content_text", ""),
            summary=raw.get("summary", ""),
            tags=list(raw.get("tags", [])),
            category_primary=raw.get("category_primary", ""),
            category_secondary=raw.get("category_secondary", ""),
            scenes=list(raw.get("scenes", [])),
            raw_payload=raw,
        )
        items.append(enrich_item(item))

    return items
