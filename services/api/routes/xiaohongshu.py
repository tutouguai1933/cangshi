"""小红书登录页、当前页面读取和收藏同步接口。"""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import HTTPException
from fastapi.responses import HTMLResponse

from packages.connectors.browser_sessions import BrowserLoginSessionManager
from packages.connectors.xiaohongshu import XiaohongshuService
from packages.storage.item_repository import ItemRepository
from packages.storage.source_repository import SourceRepository
from services.api.routes.xiaohongshu_ui import render_xiaohongshu_wizard_page


def _safe_connection_payload(connection) -> Dict[str, Any]:
    """隐藏敏感会话内容，只保留页面需要的字段。"""
    data = connection.to_dict()
    payload = dict(data.get('session_payload', {}) or {})
    if payload.get('cookies'):
        payload['cookies'] = {'masked': True}
    data['session_payload'] = payload
    return data


def _list_connections(source_repo: SourceRepository) -> List[Dict[str, Any]]:
    """按平台读取并整理连接列表。"""
    return [_safe_connection_payload(item) for item in source_repo.list_connections(platform='xiaohongshu')]


def _get_connection_or_404(source_repo: SourceRepository, connection_id: int):
    """读取连接记录，不存在时返回 404。"""
    connection = source_repo.get_connection(connection_id)
    if connection is None:
        raise HTTPException(status_code=404, detail='连接不存在')
    return connection


def register_xiaohongshu_routes(app, config=None, db=None, manager: BrowserLoginSessionManager | None = None) -> None:
    """注册小红书页面和接口。"""
    source_repo = SourceRepository(db)
    item_repo = ItemRepository(db)
    session_manager = manager or BrowserLoginSessionManager()
    service = XiaohongshuService(session_manager)
    preview_cache: Dict[int, Dict[str, Any]] = {}

    def _clear_preview_cache(connection_id: int) -> None:
        """清理某条连接的预览缓存。"""
        preview_cache.pop(connection_id, None)

    def _refresh_preview(connection_id: int, connection) -> Dict[str, Any]:
        """强制重新抓取一份完整的收藏预览并缓存。"""
        target_url = str(connection.session_payload.get('page_url', '') or '')
        full_result = service.snapshot_current_page(target_url=target_url)
        if full_result.get('status') == 'ok':
            preview_cache[connection_id] = full_result
        else:
            _clear_preview_cache(connection_id)
        return full_result

    def _get_preview_page(connection_id: int, connection, page: int, page_size: int, refresh: bool) -> Dict[str, Any]:
        """读取某条连接的收藏预览页，默认优先复用缓存。"""
        used_refresh = bool(refresh)
        cached_result = None if refresh else preview_cache.get(connection_id)
        if cached_result is None or cached_result.get('status') != 'ok':
            cached_result = _refresh_preview(connection_id, connection)
            used_refresh = True
        paged_result = service.paginate_saved_items_result(cached_result, page=page, page_size=page_size)
        paged_result['cache_status'] = 'refreshed' if used_refresh else 'reused'
        return paged_result

    @app.get('/xiaohongshu', response_class=HTMLResponse)
    def xiaohongshu_page() -> HTMLResponse:
        return HTMLResponse(render_xiaohongshu_wizard_page())

    @app.post('/api/xiaohongshu/login/start')
    def start_login(payload: Dict[str, Any] | None = None) -> Dict[str, Any]:
        body = payload or {}
        browser = str(body.get('browser', 'chrome') or 'chrome')
        start_result = service.start_login(browser=browser)
        return {
            'status': start_result.get('status', 'ready'),
            'platform': 'xiaohongshu',
            'browser': browser,
            'start_result': start_result,
        }

    @app.post('/api/xiaohongshu/login/check')
    def check_login(payload: Dict[str, Any] | None = None) -> Dict[str, Any]:
        body = payload or {}
        target_url = str(body.get('target_url', '') or '').strip()
        login_result = service.check_login()
        favorites_preview = None
        resolved_target_url = ''
        if login_result.get('logged_in'):
            resolved_target_url = service.resolve_favorites_url(login_result, target_url)
            if resolved_target_url:
                favorites_preview = service.list_saved_items(target_url=resolved_target_url)
                if favorites_preview.get('status') == 'ok':
                    login_result = {
                        **login_result,
                        'page_title': favorites_preview.get('page_title', login_result.get('page_title', '')),
                        'page_url': favorites_preview.get('page_url', login_result.get('page_url', '')),
                    }
                    page_title = str(favorites_preview.get('page_title', '') or '')
                    if page_title and '小红书' not in page_title:
                        login_result['account_name'] = page_title.split('的收藏', 1)[0].strip() or login_result.get('account_name', '')
            saved = service.save_connection(source_repo, login_result)
            if saved.get('connection', {}).get('id'):
                _clear_preview_cache(int(saved['connection']['id']))
        else:
            saved = {'connection': None, 'saved': False}
        connections = _list_connections(source_repo)
        return {
            'status': 'connected' if login_result.get('logged_in') else login_result.get('status', 'not_logged_in'),
            'platform': 'xiaohongshu',
            'logged_in': bool(login_result.get('logged_in')),
            'target_url': resolved_target_url,
            'login_result': login_result,
            'favorites_preview': favorites_preview,
            'connection': saved.get('connection'),
            'saved': bool(saved.get('saved')),
            'connections': connections,
            'count': len(connections),
        }

    @app.get('/api/xiaohongshu/connections')
    def list_connections() -> Dict[str, Any]:
        connections = _list_connections(source_repo)
        return {'connections': connections, 'count': len(connections)}

    @app.get('/api/xiaohongshu/connections/{connection_id}/current-page')
    def read_current_page(connection_id: int) -> Dict[str, Any]:
        connection = _get_connection_or_404(source_repo, connection_id)
        page_result = service.snapshot_current_page()
        return {
            'connection': _safe_connection_payload(connection),
            **page_result,
        }

    @app.get('/api/xiaohongshu/connections/{connection_id}/current-page/items')
    def list_current_page_items(connection_id: int, page: int = 1, page_size: int = 20, refresh: bool = False) -> Dict[str, Any]:
        connection = _get_connection_or_404(source_repo, connection_id)
        page_result = _get_preview_page(connection_id, connection, page=page, page_size=page_size, refresh=bool(refresh))
        return {
            'connection': _safe_connection_payload(connection),
            **page_result,
        }

    @app.get('/api/xiaohongshu/connections/{connection_id}/current-page/collections')
    def list_current_page_collections(connection_id: int) -> Dict[str, Any]:
        connection = _get_connection_or_404(source_repo, connection_id)
        target_url = str(connection.session_payload.get('page_url', '') or '')
        page_result = service.list_collections(target_url=target_url)
        return {
            'connection': _safe_connection_payload(connection),
            **page_result,
        }

    @app.post('/api/xiaohongshu/connections/{connection_id}/current-page/sync-items')
    def sync_current_page_items(connection_id: int) -> Dict[str, Any]:
        connection = _get_connection_or_404(source_repo, connection_id)
        cached_preview = preview_cache.get(connection_id)
        if cached_preview and cached_preview.get('status') == 'ok':
            sync_result = service.sync_saved_items_result(item_repo, cached_preview, enrich_details=False)
        else:
            target_url = str(connection.session_payload.get('page_url', '') or '')
            sync_result = service.sync_current_page_items(item_repo, target_url=target_url, enrich_details=False)
        return {
            'connection': _safe_connection_payload(connection),
            **sync_result,
        }

    @app.post('/api/xiaohongshu/connections/{connection_id}/current-page/sync-collections')
    def sync_current_page_collections(connection_id: int) -> Dict[str, Any]:
        connection = _get_connection_or_404(source_repo, connection_id)
        target_url = str(connection.session_payload.get('page_url', '') or '')
        sync_result = service.sync_current_page_collections(item_repo, target_url=target_url)
        return {
            'connection': _safe_connection_payload(connection),
            **sync_result,
        }

