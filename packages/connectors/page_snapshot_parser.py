"""页面快照解析工具。

这个文件负责把浏览器当前页的 HTML 快照整理成：
1. 当前页面的基础信息
2. 可预览的内容条目
3. 可提示用户识别的收藏夹或合集链接
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from typing import Any, Dict, List
from urllib.parse import parse_qs, urljoin, urlparse


class _AnchorCollector(HTMLParser):
    """提取页面里的链接和文字。"""

    def __init__(self, base_url: str) -> None:
        super().__init__()
        self.base_url = base_url
        self.links: List[Dict[str, str]] = []
        self._current_href = ''
        self._current_text: List[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        """在遇到链接起始标签时记录 href。"""
        if tag.lower() != 'a':
            return
        attr_map = {str(key).lower(): str(value) for key, value in attrs if key and value}
        self._current_href = attr_map.get('href', '').strip()
        self._current_text = []

    def handle_data(self, data: str) -> None:
        """收集链接里的可见文字。"""
        if self._current_href:
            text = str(data or '').strip()
            if text:
                self._current_text.append(text)

    def handle_endtag(self, tag: str) -> None:
        """链接结束时落盘一条结构化记录。"""
        if tag.lower() != 'a' or not self._current_href:
            return
        href = urljoin(self.base_url, self._current_href)
        text = _clean_text(' '.join(self._current_text))
        if href:
            self.links.append({'href': href, 'text': text, 'containerText': text})
        self._current_href = ''
        self._current_text = []


def _clean_text(value: str) -> str:
    """压缩空白字符，避免页面文本太乱。"""
    return ' '.join(str(value or '').split()).strip()


def _clean_multiline_text(value: str) -> str:
    """保留换行层级，但压缩每一行内部的空白。"""
    lines = []
    for chunk in str(value or '').replace('\r', '\n').split('\n'):
        line = _clean_text(chunk)
        if line:
            lines.append(line)
    return '\n'.join(lines)


def _dedupe_entries(entries: List[Dict[str, Any]], key: str = 'href') -> List[Dict[str, Any]]:
    """按 key 去重，保留最先出现的条目。"""
    seen = set()
    result: List[Dict[str, Any]] = []
    for entry in entries:
        marker = str(entry.get(key, '') or '')
        if not marker or marker in seen:
            continue
        seen.add(marker)
        result.append(entry)
    return result


def extract_links(html: str, base_url: str) -> List[Dict[str, str]]:
    """从 HTML 中提取可见链接。"""
    collector = _AnchorCollector(base_url)
    collector.feed(str(html or ''))
    return _dedupe_entries(collector.links)


def _split_container_lines(text: str) -> List[str]:
    """把卡片文本拆成更适合做标题和摘要的几行。"""
    lines = []
    for chunk in str(text or '').replace('\r', '\n').split('\n'):
        line = _clean_text(chunk)
        if not line:
            continue
        if lines and line == lines[-1]:
            continue
        lines.append(line)
    return lines


def _is_probably_id_text(value: str) -> bool:
    """判断一段文字是否更像平台内部 ID 而不是人能读懂的标题。"""
    text = _clean_text(value)
    if not text:
        return False
    if len(text) < 8 or len(text) > 40:
        return False
    return all(char.isdigit() or ('a' <= char.lower() <= 'f') for char in text)


def _pick_title(primary_text: str, lines: List[str], fallback: str) -> str:
    """优先选择更像标题的文本，而不是链接里的内部 ID。"""
    text = _clean_text(primary_text)
    if text and not _is_probably_id_text(text):
        return text
    for line in lines:
        if not _is_probably_id_text(line):
            return line
    return text or fallback


def _normalize_visible_links(snapshot: Dict[str, Any], base_url: str) -> List[Dict[str, str]]:
    """优先使用浏览器直接提取的可见链接，没有时再退回 HTML 解析。"""
    raw_links = snapshot.get('visible_links') or []
    links: List[Dict[str, str]] = []
    if isinstance(raw_links, list):
        for item in raw_links:
            if not isinstance(item, dict):
                continue
            href = urljoin(base_url, str(item.get('href', '') or '').strip())
            text = _clean_text(str(item.get('text', '') or ''))
            container_text = _clean_multiline_text(str(item.get('containerText', '') or ''))
            if href:
                links.append({'href': href, 'text': text, 'containerText': container_text or text})
    if links:
        return _dedupe_entries(links)
    return extract_links(str(snapshot.get('html', '') or ''), base_url)


def _normalize_visible_cards(snapshot: Dict[str, Any], base_url: str) -> List[Dict[str, str]]:
    """把浏览器直接提取的卡片信息压成统一结构。"""
    raw_cards = snapshot.get('visible_cards') or []
    cards: List[Dict[str, str]] = []
    if not isinstance(raw_cards, list):
        return cards
    for item in raw_cards:
        if not isinstance(item, dict):
            continue
        href = urljoin(base_url, str(item.get('href', '') or '').strip())
        if not href:
            continue
        title = _clean_text(str(item.get('title', '') or ''))
        summary = _clean_text(str(item.get('summary', '') or ''))
        author = _clean_text(str(item.get('author', '') or ''))
        container_text = _clean_multiline_text(str(item.get('containerText', '') or ''))
        kind = _clean_text(str(item.get('kind', '') or ''))
        cards.append(
            {
                'href': href,
                'title': title,
                'summary': summary,
                'author': author,
                'containerText': container_text,
                'kind': kind,
            }
        )
    return _dedupe_entries(cards)


def _normalize_state_cards(snapshot: Dict[str, Any], base_url: str) -> List[Dict[str, str]]:
    """把页面运行时里累积出来的卡片信息压成统一结构。"""
    raw_cards = snapshot.get('state_cards') or []
    cards: List[Dict[str, str]] = []
    if not isinstance(raw_cards, list):
        return cards
    for item in raw_cards:
        if not isinstance(item, dict):
            continue
        href = urljoin(base_url, str(item.get('href', '') or '').strip())
        if not href:
            continue
        title = _clean_text(str(item.get('title', '') or ''))
        summary = _clean_text(str(item.get('summary', '') or ''))
        author = _clean_text(str(item.get('author', '') or ''))
        container_text = _clean_multiline_text(str(item.get('containerText', '') or ''))
        kind = _clean_text(str(item.get('kind', '') or ''))
        cards.append(
            {
                'href': href,
                'title': title,
                'summary': summary,
                'author': author,
                'containerText': container_text,
                'kind': kind,
            }
        )
    return _dedupe_entries(cards)


def _is_xiaohongshu_item_link(href: str) -> bool:
    parsed = urlparse(href)
    return 'xiaohongshu.com' in parsed.netloc and ('/explore/' in parsed.path or '/discovery/item/' in parsed.path)


def _is_xiaohongshu_collection_link(href: str) -> bool:
    parsed = urlparse(href)
    return 'xiaohongshu.com' in parsed.netloc and any(part in parsed.path for part in ('/collection/', '/board/', '/album/'))


def _is_douyin_item_link(href: str) -> bool:
    parsed = urlparse(href)
    return 'douyin.com' in parsed.netloc and ('/video/' in parsed.path or '/note/' in parsed.path)


def _is_douyin_collection_link(href: str) -> bool:
    parsed = urlparse(href)
    return 'douyin.com' in parsed.netloc and '/collection/' in parsed.path


def _looks_like_collection_link(platform: str, href: str, text: str) -> bool:
    """用保守规则识别收藏夹或合集入口。"""
    combined = f'{href}\n{text}'.lower()
    if platform == 'xiaohongshu':
        return _is_xiaohongshu_collection_link(href) or any(keyword in combined for keyword in ('收藏夹', '专辑', '合集', 'album', 'board'))
    if platform == 'douyin':
        return _is_douyin_collection_link(href) or any(keyword in combined for keyword in ('收藏夹', '合集', 'collection', 'favorite'))
    return False


def _looks_like_xiaohongshu_noise(href: str, title: str, summary: str, container_text: str) -> bool:
    """过滤掉创作中心、发现、直播这类明显不是收藏笔记的导航卡片。"""
    if _is_xiaohongshu_item_link(href) or _is_xiaohongshu_collection_link(href):
        return False
    parsed = urlparse(href)
    combined = f'{title}\n{summary}\n{container_text}\n{href}'.lower()
    if parsed.path in {'/explore', '/livelist', '/notification', '/message'}:
        return True
    noise_keywords = ('创作中心', '业务合作', '发现', '直播', '发布', '通知', '消息', '首页推荐', '推荐关注')
    return any(keyword in combined for keyword in noise_keywords)


def _looks_like_douyin_noise(href: str, title: str, summary: str, container_text: str) -> bool:
    """过滤掉抖音收藏页里的导航、标签和页面切换入口。"""
    if _is_douyin_item_link(href) or _is_douyin_collection_link(href):
        return False
    parsed = urlparse(href)
    combined = f'{title}\n{summary}\n{container_text}\n{href}'.lower()
    if parsed.path in {'/user/self', '/discover', '/message'}:
        return True
    noise_keywords = ('首页', '推荐', '朋友', '消息', '我', '收藏', '合集', '作品', '喜欢', '稍后再看', '历史记录', '切换标签')
    return any(keyword in combined for keyword in noise_keywords)


def _is_douyin_metric_text(value: str) -> bool:
    """识别抖音卡片里只有热度数字的噪音行。"""
    text = _clean_text(value)
    if not text:
        return False
    patterns = (
        r'^\d+(?:\.\d+)?(?:万|w)?$',
        r'^\d+(?:\.\d+)?(?:万|w)?(?:点赞|收藏|评论|分享)$',
        r'^(?:点赞|收藏|评论|分享)\s*\d+(?:\.\d+)?(?:万|w)?$',
    )
    return any(re.match(pattern, text, re.IGNORECASE) for pattern in patterns)


def _clean_douyin_summary(summary_text: str, title: str) -> str:
    """去掉抖音摘要里的纯热度数字，保留真正的文案。"""
    pieces: List[str] = []
    for raw_piece in re.split(r'/|\n', str(summary_text or '')):
        piece = _clean_text(raw_piece)
        if not piece or piece == title or _is_douyin_metric_text(piece):
            continue
        if piece in pieces:
            continue
        pieces.append(piece)
    return ' / '.join(pieces[:3])


def _page_mode(platform: str, page_url: str) -> str:
    """识别当前页面更像“收藏内容页”还是“收藏夹页”。"""
    parsed = urlparse(page_url)
    query = parse_qs(parsed.query)
    if platform == 'xiaohongshu':
        if query.get('tab', [''])[0] == 'fav' and query.get('subTab', [''])[0] == 'note':
            return 'items_only'
        if query.get('tab', [''])[0] == 'fav' and query.get('subTab', [''])[0] in {'board', 'album'}:
            return 'collections_only'
    if platform == 'douyin':
        show_tab = query.get('showTab', [''])[0]
        show_sub_tab = query.get('showSubTab', [''])[0]
        if show_sub_tab in {'video', 'note'}:
            return 'items_only'
        if show_sub_tab in {'collection', 'mix_collection'}:
            return 'collections_only'
        if show_tab in {'favorite', 'favorite_note'}:
            return 'items_only'
        if show_tab in {'favorite_collection', 'collection'}:
            return 'collections_first'
    return 'mixed'


def _build_item(platform: str, href: str, text: str, container_text: str, summary_text: str = '', author: str = '') -> Dict[str, str]:
    """把可见卡片转成预览内容结构。"""
    parsed = urlparse(href)
    lines = _split_container_lines(container_text)
    fallback = parsed.path.rsplit('/', 1)[-1] or href
    title = _pick_title(text, lines, fallback)
    summary_lines = [line for line in lines if line != title]
    if platform == 'douyin':
        summary_lines = [line for line in summary_lines if not _is_douyin_metric_text(line)]
    summary = _clean_text(summary_text) if summary_text else ' / '.join(summary_lines[:3])
    if platform == 'douyin':
        summary = _clean_douyin_summary(summary, title) or ' / '.join(summary_lines[:3])
    item_id = parsed.path.strip('/').replace('/', '-') or href
    return {
        'external_id': item_id,
        'title': title[:120],
        'url': href,
        'author': _clean_text(author),
        'summary': summary[:240],
        'platform': platform,
    }


def _build_collection(platform: str, href: str, text: str, container_text: str, summary_text: str = '') -> Dict[str, str]:
    """把可见收藏夹或合集卡片转成结构化结果。"""
    lines = _split_container_lines(container_text)
    title = _pick_title(text, lines, href)
    summary_lines = [line for line in lines if line != title][:2]
    summary = _clean_text(summary_text) or ' / '.join(summary_lines)
    return {
        'name': title[:120],
        'url': href,
        'summary': summary[:240],
        'platform': platform,
    }


def _infer_collection_name(platform: str, title: str, url: str) -> str:
    """根据当前页面给一个人能理解的收藏页名字。"""
    clean_title = _clean_text(title)
    if clean_title:
        return clean_title[:120]
    host = urlparse(url).netloc or platform
    label = '收藏页' if platform == 'xiaohongshu' else '合集页' if platform == 'douyin' else '当前页'
    return f'{host} {label}'


def _decode_embedded_json_string(value: str) -> str:
    """解码页面脚本里转义过的字符串字段。"""
    raw = str(value or '')
    if not raw:
        return ''
    try:
        return _clean_text(json.loads(f'"{raw}"'))
    except json.JSONDecodeError:
        return _clean_text(raw.replace('\\u002F', '/').replace('\\/', '/'))


def _extract_note_card_field(note_blob: str, keys: tuple[str, ...]) -> str:
    """从 noteCard 片段里按顺序提取一个字符串字段。"""
    for key in keys:
        match = re.search(rf'"{re.escape(key)}"\s*:\s*"((?:\\.|[^"])*)"', note_blob)
        if not match:
            continue
        value = _decode_embedded_json_string(match.group(1))
        if value:
            return value
    return ''


def _extract_braced_object(content: str, start_index: int) -> str:
    """从指定位置开始，截出一个完整的 JSON 风格对象。"""
    if start_index < 0 or start_index >= len(content) or content[start_index] != '{':
        return ''
    depth = 0
    in_string = False
    escaped = False
    for index in range(start_index, len(content)):
        char = content[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
            continue
        if char == '{':
            depth += 1
        elif char == '}':
            depth -= 1
            if depth == 0:
                return content[start_index:index + 1]
    return ''


def _extract_xiaohongshu_note_cards_from_html(html: str) -> List[Dict[str, str]]:
    """从小红书收藏页脚本数据里提取笔记。"""
    content = str(html or '')
    if 'noteCard' not in content:
        return []
    pattern = re.compile(r'"id"\s*:\s*"([^"]+)".*?"noteCard"\s*:\s*\{', re.S)
    items: List[Dict[str, str]] = []
    seen_ids = set()
    for match in pattern.finditer(content):
        note_id = match.group(1)
        if not note_id or note_id in seen_ids:
            continue
        note_start = match.end() - 1
        note_blob = _extract_braced_object(content, note_start)
        if not note_blob:
            continue
        title = _extract_note_card_field(note_blob, ('displayTitle', 'title', 'noteTitle'))
        summary = _extract_note_card_field(note_blob, ('desc', 'displayDesc', 'description', 'content'))
        author = _extract_note_card_field(note_blob, ('nickname', 'nickName'))
        if not title and not summary:
            continue
        seen_ids.add(note_id)
        items.append(
            {
                'external_id': note_id,
                'title': title or note_id,
                'url': f'https://www.xiaohongshu.com/explore/{note_id}',
                'author': author,
                'summary': summary,
                'platform': 'xiaohongshu',
            }
        )
    return _dedupe_entries(items, key='url')



def _extract_xiaohongshu_total_count(page_text: str, html: str) -> int:
    """尽量从收藏页文本里提取平台显示的总数量。"""
    combined = f"{page_text}\n{html}"
    patterns = (
        r'共\s*(\d{1,6})\s*条(?:笔记|内容)?',
        r'(\d{1,6})\s*条(?:笔记|内容)',
        r'(\d{1,6})\s*篇笔记',
        r'收藏(?:内容|笔记)?\s*(\d{1,6})',
    )
    for pattern in patterns:
        match = re.search(pattern, combined)
        if not match:
            continue
        try:
            return int(match.group(1))
        except ValueError:
            continue
    return 0

def _extract_douyin_total_count(page_text: str, html: str) -> int:
    """尽量从抖音收藏页文本里提取平台显示的总数量。"""
    combined = f"{page_text}\n{html}"
    patterns = (
        r'收藏(?:视频)?\s*(\d{1,6})',
        r'共\s*(\d{1,6})\s*个视频',
        r'(\d{1,6})\s*个视频',
        r'视频\s*(\d{1,6})',
    )
    for pattern in patterns:
        match = re.search(pattern, combined)
        if not match:
            continue
        try:
            return int(match.group(1))
        except ValueError:
            continue
    return 0

def parse_snapshot(platform: str, snapshot: Dict[str, Any], item_limit: int = 2000, collection_limit: int = 200) -> Dict[str, object]:
    """把页面快照整理成当前页、内容列表和收藏夹提示。"""
    page_url = str(snapshot.get('url', '') or '')
    page_title = _clean_text(str(snapshot.get('title', '') or ''))
    page_text = _clean_text(str(snapshot.get('text', '') or ''))
    mode = _page_mode(platform, page_url)

    cards = _normalize_visible_cards(snapshot, page_url) + _normalize_state_cards(snapshot, page_url)
    links = _normalize_visible_links(snapshot, page_url)
    items: List[Dict[str, str]] = []
    collections: List[Dict[str, str]] = []

    if cards:
        for card in cards:
            href = str(card.get('href', '') or '')
            title = _clean_text(str(card.get('title', '') or ''))
            summary = _clean_text(str(card.get('summary', '') or ''))
            author = _clean_text(str(card.get('author', '') or ''))
            container_text = str(card.get('containerText', '') or '')
            kind = _clean_text(str(card.get('kind', '') or ''))
            if platform == 'xiaohongshu' and _looks_like_xiaohongshu_noise(href, title, summary, container_text):
                continue
            if platform == 'douyin' and _looks_like_douyin_noise(href, title, summary, container_text):
                continue
            is_item = (_is_xiaohongshu_item_link(href) if platform == 'xiaohongshu' else _is_douyin_item_link(href) if platform == 'douyin' else kind == 'item')
            is_collection = (_is_xiaohongshu_collection_link(href) if platform == 'xiaohongshu' else _is_douyin_collection_link(href) if platform == 'douyin' else kind == 'collection') or _looks_like_collection_link(platform, href, container_text or title)
            if mode == 'items_only':
                if is_item:
                    items.append(_build_item(platform, href, title, container_text, summary, author))
                continue
            if mode == 'collections_only':
                if is_collection:
                    collections.append(_build_collection(platform, href, title, container_text, summary))
                continue
            if mode == 'collections_first' and is_collection:
                collections.append(_build_collection(platform, href, title, container_text, summary))
                continue
            if is_item:
                items.append(_build_item(platform, href, title, container_text, summary, author))
                continue
            if is_collection:
                collections.append(_build_collection(platform, href, title, container_text, summary))

    if not items and not collections:
        for link in links:
            href = str(link.get('href', '') or '')
            text = _clean_text(str(link.get('text', '') or ''))
            container_text = str(link.get('containerText', '') or text)
            if platform == 'xiaohongshu' and _looks_like_xiaohongshu_noise(href, text, '', container_text):
                continue
            if platform == 'douyin' and _looks_like_douyin_noise(href, text, '', container_text):
                continue
            is_item = _is_xiaohongshu_item_link(href) if platform == 'xiaohongshu' else _is_douyin_item_link(href) if platform == 'douyin' else False
            is_collection = _looks_like_collection_link(platform, href, container_text or text)
            if mode == 'items_only':
                if is_item:
                    items.append(_build_item(platform, href, text, container_text))
                continue
            if mode == 'collections_only':
                if is_collection:
                    collections.append(_build_collection(platform, href, text, container_text))
                continue
            if mode == 'collections_first' and is_collection:
                collections.append(_build_collection(platform, href, text, container_text))
                continue
            if is_item:
                items.append(_build_item(platform, href, text, container_text))
                continue
            if is_collection:
                collections.append(_build_collection(platform, href, text, container_text))

    if platform == 'xiaohongshu' and mode != 'collections_only':
        script_items = _extract_xiaohongshu_note_cards_from_html(str(snapshot.get('html', '') or ''))
        if script_items:
            items.extend(script_items)

    items = _dedupe_entries(items, key='url')[:item_limit]
    collections = _dedupe_entries(collections, key='url')[:collection_limit]
    page_total_count = 0
    if platform == 'xiaohongshu' and mode == 'items_only':
        page_total_count = _extract_xiaohongshu_total_count(page_text, str(snapshot.get('html', '') or ''))
    if platform == 'douyin' and mode == 'items_only':
        page_total_count = _extract_douyin_total_count(page_text, str(snapshot.get('html', '') or ''))
    if page_total_count <= 0:
        page_total_count = len(items)
    current_collection = {
        'external_id': page_url or f'{platform}-current-page',
        'name': _infer_collection_name(platform, page_title, page_url),
        'description': '从当前浏览器页面读取',
        'item_count': page_total_count,
        'url': page_url,
    }
    return {
        'page': {
            'title': page_title,
            'url': page_url,
            'text_excerpt': page_text[:400],
        },
        'page_mode': mode,
        'current_collection': current_collection,
        'collections': collections,
        'items': items,
        'count': len(items),
        'page_total_count': page_total_count,
    }



