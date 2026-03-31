"""小红书登录、当前页面读取和收藏入库服务。"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List

from packages.connectors.browser_sessions import BrowserLoginSessionManager
from packages.connectors.page_snapshot_parser import parse_snapshot
from packages.core.models import ItemInput, utc_now_iso
from packages.enrichment.rules import enrich_item
from packages.storage.item_repository import ItemRepository
from packages.storage.source_repository import SourceRepository


class XiaohongshuService:
    """封装小红书登录、页面读取和收藏同步的应用层边界。"""

    platform = 'xiaohongshu'
    item_source_type = 'xiaohongshu_page_item'
    collection_source_type = 'xiaohongshu_page_collection'
    favorites_suffix = '?tab=fav&subTab=note'
    preview_page_size = 20
    preview_timeout_seconds = 60
    retry_timeout_seconds = 90
    detail_timeout_seconds = 25
    detail_noise_lines = {
        '评论', '收藏', '分享', '赞', '关注', '私信', '消息', '搜索', '小红书',
        '打开看看', '打开小红书查看更多', '创作中心', '业务合作', '发现', '发布', '通知',
        '说点什么', '精选评论', '相关推荐', '打开 App', '打开APP', '打开看看',
    }

    def __init__(self, manager: BrowserLoginSessionManager) -> None:
        self.manager = manager

    def start_login(self, browser: str = 'chrome') -> Dict[str, Any]:
        """启动小红书专用登录浏览器。"""
        return self.manager.launch_login_browser(self.platform, browser=browser)

    def check_login(self) -> Dict[str, Any]:
        """检测当前登录浏览器是否已完成登录。"""
        return self.manager.check_login(self.platform)

    def save_connection(self, source_repo: SourceRepository, check_result: Dict[str, Any]) -> Dict[str, Any]:
        """把已登录状态保存成来源连接记录。"""
        if not check_result.get('logged_in'):
            return {'connection': None, 'saved': False}
        connection_input = self.manager.build_connection_input(self.platform, check_result)
        connection = source_repo.create_connection(connection_input)
        return {'connection': connection.to_dict(), 'saved': True}

    def resolve_favorites_url(self, login_result: Dict[str, Any], preferred_url: str = '') -> str:
        """优先使用用户指定的收藏页地址，否则从当前账号主页推导。"""
        explicit = str(preferred_url or '').strip()
        if explicit:
            return explicit
        profile_url = str(login_result.get('profile_url', '') or '').strip()
        if not profile_url:
            profile_url = self.manager.infer_profile_url(self.platform, login_result.get('raw_result', {}) or {})
        if not profile_url:
            return ''
        if '?tab=fav&subTab=note' in profile_url:
            return profile_url
        return f'{profile_url}{self.favorites_suffix}'

    def snapshot_current_page(self, target_url: str = '', page: int | None = None, page_size: int | None = None) -> Dict[str, Any]:
        """读取当前浏览器页面，必要时先打开指定地址。"""
        normalized_target = str(target_url or '').strip()
        desired_item_count = 0
        if page is not None and page_size is not None:
            desired_item_count = max(0, int(page) * int(page_size))
        snapshot = self._read_page_snapshot(normalized_target, self.preview_timeout_seconds, desired_item_count=desired_item_count)
        result = self._parse_snapshot_result(snapshot)
        if result.get('status') != 'ok' and normalized_target and 'Runtime.evaluate' in str(result.get('message', '') or ''):
            retry_snapshot = self._read_page_snapshot(normalized_target, self.retry_timeout_seconds, desired_item_count=desired_item_count)
            result = self._parse_snapshot_result(retry_snapshot)
        if result.get('status') != 'ok':
            return result
        if page is None or page_size is None:
            return result
        return self._paginate_entries(result, 'items', page, page_size)

    def list_saved_items(self, target_url: str = '', page: int = 1, page_size: int | None = None) -> Dict[str, Any]:
        """读取当前页面里的收藏内容候选。"""
        size = page_size or self.preview_page_size
        return self.snapshot_current_page(target_url=target_url, page=page, page_size=size)

    def paginate_saved_items_result(self, page_result: Dict[str, Any], page: int = 1, page_size: int | None = None) -> Dict[str, Any]:
        """对已抓到的收藏内容结果做本地分页。"""
        if page_result.get('status') != 'ok':
            return page_result
        size = page_size or self.preview_page_size
        return self._paginate_entries(page_result, 'items', page, size)

    def list_collections(self, target_url: str = '') -> Dict[str, Any]:
        """读取当前页面里的收藏夹候选。"""
        page_result = self.snapshot_current_page(target_url=target_url)
        if page_result.get('status') != 'ok':
            return page_result
        collections = self._filter_entries(page_result.get('entries', []), 'collection')
        return self._wrap_entry_result(page_result, collections, 'collections')

    def sync_current_page_items(self, item_repo: ItemRepository, target_url: str = '', enrich_details: bool = True) -> Dict[str, Any]:
        """把当前页面里的收藏内容同步入库，并按需补抓笔记正文。"""
        page_result = self.snapshot_current_page(target_url=target_url)
        return self.sync_saved_items_result(item_repo, page_result, enrich_details=enrich_details)

    def sync_saved_items_result(self, item_repo: ItemRepository, page_result: Dict[str, Any], enrich_details: bool = True) -> Dict[str, Any]:
        """把已经抓到的收藏内容结果直接同步入库。"""
        if page_result.get('status') != 'ok':
            return page_result
        entries = self._filter_entries(page_result.get('entries', []), 'item')
        original_page_url = str(page_result.get('page_url', '') or '')
        return self._sync_entries(
            item_repo,
            page_result,
            entries,
            self.item_source_type,
            '收藏内容',
            restore_url=original_page_url,
            enrich_details=enrich_details,
        )

    def sync_current_page_collections(self, item_repo: ItemRepository, target_url: str = '') -> Dict[str, Any]:
        """把当前页面里的收藏夹同步入库。"""
        page_result = self.snapshot_current_page(target_url=target_url)
        if page_result.get('status') != 'ok':
            return page_result
        entries = self._filter_entries(page_result.get('entries', []), 'collection')
        return self._sync_entries(item_repo, page_result, entries, self.collection_source_type, '收藏夹')

    def _parse_snapshot_result(self, snapshot: Dict[str, Any]) -> Dict[str, Any]:
        """把浏览器快照转成页面可直接消费的结构。"""
        if snapshot.get('status') != 'ok':
            return {
                'status': snapshot.get('status', 'error'),
                'platform': self.platform,
                'message': snapshot.get('error', '当前页面读取失败。'),
                'entries': [],
                'items': [],
                'collections': [],
                'count': 0,
                'item_count': 0,
                'collection_count': 0,
                'total_count': 0,
                'page_total_count': 0,
                'page': 1,
                'page_size': self.preview_page_size,
                'has_next_page': False,
                'has_previous_page': False,
                'raw_result': snapshot,
            }
        parsed = parse_snapshot(self.platform, snapshot)
        items = self._as_entries(parsed.get('items', []), 'item')
        collections = self._as_entries(parsed.get('collections', []), 'collection')
        item_total = len(items)
        page_total_count = int(parsed.get('page_total_count', item_total) or item_total)
        return {
            'status': 'ok',
            'platform': self.platform,
            'page_mode': parsed.get('page_mode', 'mixed'),
            'page_title': parsed['page']['title'],
            'page_url': parsed['page']['url'],
            'page_text': parsed['page']['text_excerpt'],
            'entries': items + collections,
            'items': items,
            'collections': collections,
            'count': len(items) + len(collections),
            'item_count': len(items),
            'collection_count': len(collections),
            'total_count': item_total,
            'page_total_count': page_total_count,
            'page': 1,
            'page_size': item_total if item_total else self.preview_page_size,
            'has_next_page': False,
            'has_previous_page': False,
            'raw_result': snapshot,
        }

    def _as_entries(self, values: List[Dict[str, Any]], kind: str) -> List[Dict[str, Any]]:
        """把解析结果补齐成页面统一结构。"""
        result: List[Dict[str, Any]] = []
        for item in values:
            result.append(
                {
                    'kind': kind,
                    'title': str(item.get('title', item.get('name', '')) or ''),
                    'url': str(item.get('url', '') or ''),
                    'summary': str(item.get('summary', '') or ''),
                    'content_text': str(item.get('summary', '') or ''),
                    'author': str(item.get('author', '') or ''),
                    'cover': '',
                    'source': 'page_link',
                    'saved_at': utc_now_iso(),
                    'published_at': '',
                    'raw': dict(item),
                }
            )
        return result

    def _filter_entries(self, entries: Iterable[Dict[str, Any]], kind: str) -> List[Dict[str, Any]]:
        """按类型筛选条目。"""
        return [entry for entry in entries if str(entry.get('kind', '') or '') == kind]

    def _wrap_entry_result(self, page_result: Dict[str, Any], entries: List[Dict[str, Any]], key: str) -> Dict[str, Any]:
        """把筛选后的条目包装成页面可直接展示的结果。"""
        return {
            'status': page_result.get('status', 'ok'),
            'platform': self.platform,
            'page_mode': page_result.get('page_mode', 'mixed'),
            'page_title': page_result.get('page_title', ''),
            'page_url': page_result.get('page_url', ''),
            'page_text': page_result.get('page_text', ''),
            'entries': entries,
            key: entries,
            'count': len(entries),
            'total_count': int(page_result.get('total_count', len(entries)) or len(entries)),
            'page_total_count': int(page_result.get('page_total_count', len(entries)) or len(entries)),
            'page': int(page_result.get('page', 1) or 1),
            'page_size': int(page_result.get('page_size', len(entries) or self.preview_page_size) or self.preview_page_size),
            'has_next_page': bool(page_result.get('has_next_page', False)),
            'has_previous_page': bool(page_result.get('has_previous_page', False)),
            'raw_result': page_result.get('raw_result', {}),
        }

    def _read_page_snapshot(self, target_url: str, timeout_seconds: int, desired_item_count: int = 0) -> Dict[str, Any]:
        """按指定超时时间读取收藏页快照。"""
        if target_url:
            return self.manager.open_target_page(self.platform, target_url, timeout_seconds=timeout_seconds, scroll_mode='auto', desired_item_count=desired_item_count)
        return self.manager.snapshot_current_page(self.platform, timeout_seconds=timeout_seconds, scroll_mode='auto', desired_item_count=desired_item_count)

    def _paginate_entries(self, page_result: Dict[str, Any], key: str, page: int, page_size: int) -> Dict[str, Any]:
        """把预览条目按页切片，并补齐分页信息。"""
        requested_page = max(1, int(page or 1))
        normalized_size = max(1, min(100, int(page_size or self.preview_page_size)))
        values = list(page_result.get(key, []))
        total_count = len(values)
        total_pages = max(1, (total_count + normalized_size - 1) // normalized_size)
        normalized_page = min(requested_page, total_pages)
        start = (normalized_page - 1) * normalized_size
        end = start + normalized_size
        paged_values = values[start:end]
        wrapped = self._wrap_entry_result(page_result, paged_values, key)
        wrapped['entries'] = paged_values
        wrapped['count'] = len(paged_values)
        wrapped['page'] = normalized_page
        wrapped['requested_page'] = requested_page
        wrapped['total_pages'] = total_pages
        wrapped['page_size'] = normalized_size
        wrapped['has_previous_page'] = normalized_page > 1
        wrapped['has_next_page'] = normalized_page < total_pages
        return wrapped

    def _sync_entries(
        self,
        item_repo: ItemRepository,
        page_result: Dict[str, Any],
        entries: List[Dict[str, Any]],
        source_type: str,
        label: str,
        restore_url: str = '',
        enrich_details: bool = True,
    ) -> Dict[str, Any]:
        """把页面条目写入内容库。"""
        created_records = []
        skipped_count = 0
        seen_lookup_urls = set()
        try:
            for entry in entries:
                url = str(entry.get('url', '') or '').strip()
                title = str(entry.get('title', '') or '').strip()
                if not title and not url:
                    skipped_count += 1
                    continue
                lookup_url = url or f"{page_result.get('page_url', '')}#{title}"
                if lookup_url in seen_lookup_urls:
                    skipped_count += 1
                    continue
                if lookup_url and item_repo.find_item_by_platform_url(self.platform, lookup_url) is not None:
                    skipped_count += 1
                    seen_lookup_urls.add(lookup_url)
                    continue
                if source_type == self.item_source_type and enrich_details:
                    enriched_entry = self._enrich_item_entry(entry)
                else:
                    enriched_entry = dict(entry)
                item_input = self._build_item_input(enriched_entry, lookup_url, source_type, label)
                created_records.append(item_repo.create_item(item_input))
                if lookup_url:
                    seen_lookup_urls.add(lookup_url)
        finally:
            if restore_url and enrich_details:
                self.manager.open_target_page(self.platform, restore_url, timeout_seconds=self.preview_timeout_seconds)
        return {
            'status': 'ok',
            'platform': self.platform,
            'source_type': source_type,
            'label': label,
            'page_title': page_result.get('page_title', ''),
            'page_url': page_result.get('page_url', ''),
            'items_created': len(created_records),
            'items_skipped': skipped_count,
            'entries_seen': len(entries),
            'recent_items': [self._serialize_item(item) for item in created_records[:10]],
            'items_page_url': f"/items?platform={self.platform}&source_type={source_type}",
            'items_overview_url': '/items',
            'page_snapshot': page_result,
        }

    def _enrich_item_entry(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        """同步笔记时补抓一次详情正文。"""
        enriched = dict(entry)
        url = str(enriched.get('url', '') or '').strip()
        if not url:
            return enriched
        snapshot = self.manager.open_target_page(self.platform, url, timeout_seconds=self.detail_timeout_seconds)
        detail_text = self._extract_detail_text(snapshot, str(enriched.get('title', '') or ''), str(enriched.get('summary', '') or ''))
        if detail_text:
            enriched['content_text'] = detail_text
            if not str(enriched.get('summary', '') or '').strip():
                enriched['summary'] = '\n'.join(detail_text.split('\n')[:2])[:240]
        return enriched

    def _extract_detail_text(self, snapshot: Dict[str, Any], title: str, summary: str) -> str:
        """从详情页全文里尽量挑出更像正文的部分。"""
        lines: List[str] = []
        seen = set()
        raw_text = str(snapshot.get('text', '') or '')
        for chunk in raw_text.replace('\r', '\n').split('\n'):
            line = ' '.join(chunk.split()).strip()
            if not line or line in seen:
                continue
            if line in self.detail_noise_lines:
                continue
            if any(marker in line for marker in ('打开看看', '扫码登录', '登录', '发布 / 通知', '发现 / 发布 / 通知')):
                continue
            seen.add(line)
            lines.append(line)
        if title and title in lines:
            start_index = lines.index(title) + 1
            lines = lines[start_index:]
        if summary:
            summary_line = ' '.join(str(summary).split()).strip()
            lines = [line for line in lines if line != summary_line]
        body = []
        for line in lines:
            if line in {'评论', '精选评论', '说点什么'}:
                break
            if len(line) <= 1:
                continue
            body.append(line)
        return '\n'.join(body[:40]).strip()

    def _build_item_input(self, entry: Dict[str, Any], url: str, source_type: str, label: str) -> ItemInput:
        """把页面条目转成内容项。"""
        title = str(entry.get('title', '') or '').strip() or '小红书条目'
        summary = str(entry.get('summary', '') or '').strip()
        content_text = str(entry.get('content_text', '') or summary).strip()
        kind = str(entry.get('kind', '') or 'item')
        category_primary = '收藏夹' if kind == 'collection' else '收藏内容'
        return enrich_item(
            ItemInput(
                source_type=source_type,
                source_platform=self.platform,
                url=url,
                title=title,
                author=str(entry.get('author', '') or ''),
                saved_at=str(entry.get('saved_at', '') or ''),
                published_at=str(entry.get('published_at', '') or ''),
                content_text=content_text,
                summary=summary,
                tags=['小红书', label, kind],
                category_primary=category_primary,
                category_secondary='小红书',
                scenes=['xiaohongshu', 'browser_page', label.lower()],
                raw_payload=entry,
            )
        )

    def _serialize_item(self, item) -> Dict[str, Any]:
        """把内容项压成页面展示需要的字段。"""
        return {
            'id': item.id,
            'title': item.title,
            'url': item.url,
            'author': item.author,
            'source_platform': item.source_platform,
            'source_type': item.source_type,
            'detail_url': f'/items/{item.id}',
        }
