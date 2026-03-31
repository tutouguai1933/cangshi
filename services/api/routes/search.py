from __future__ import annotations

import html

from fastapi.responses import HTMLResponse

from packages.search.query import SearchService


def register_search_routes(app, db) -> None:
    search_service = SearchService(db)

    @app.get("/search-page", response_class=HTMLResponse)
    def search_page(q: str = "", limit: int = 20) -> HTMLResponse:
        results = search_service.search(query=q, limit=limit) if q else []
        cards = []
        for result in results:
            cards.append(
                f"""<div style=\"border:1px solid #d1d5db;border-radius:8px;padding:16px;margin-bottom:16px;\">
<h2><a href=\"/items/{result.item_id}\">{html.escape(result.title)}</a></h2>
<p style=\"color:#6b7280;\">{html.escape(result.source_platform)} | {html.escape(result.category_primary or '未分类')}</p>
<p>{html.escape(result.snippet)}</p>
</div>"""
            )
        body = f"""<!doctype html>
<html lang=\"zh-CN\">
<head>
  <meta charset=\"utf-8\">
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">
  <title>搜索页</title>
</head>
<body style=\"font-family:Segoe UI,sans-serif;margin:32px;line-height:1.5;color:#1f2937;\">
<h1>搜索页</h1>
<form method=\"get\" action=\"/search-page\">
  <input name=\"q\" value=\"{html.escape(q)}\" style=\"width:320px;padding:8px;\" />
  <button type=\"submit\">搜索</button>
</form>
<p><a href=\"/\">返回首页</a></p>
{''.join(cards) or '<p style="color:#6b7280;">输入关键词后开始搜索。</p>'}
</body>
</html>"""
        return HTMLResponse(body)

    @app.get("/api/search")
    def search_items(q: str, limit: int = 20) -> dict:
        results = [result.to_dict() for result in search_service.search(query=q, limit=limit)]
        return {"query": q, "results": results, "limit": limit}
