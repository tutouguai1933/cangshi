from __future__ import annotations

from typing import Dict, List, TypedDict


class ImportRequest(TypedDict, total=False):
    source_name: str
    content: str


class SearchResponse(TypedDict):
    query: str
    results: List[Dict[str, object]]
    limit: int
