"""内容分类和标签补全规则。"""

from __future__ import annotations

from typing import Any


VIDEO_SOURCE_TYPES = {
    'bilibili_favorite_video',
    'douyin_favorite_video',
}


def _normalize_text(value: Any) -> str:
    """把输入转成便于关键词判断的文本。"""
    return str(value or '').strip().lower()


_KEYWORD_RULES = [
    ('考研', ('学习', '考研', ['学习', '考研'])),
    ('雅思', ('学习', '语言', ['学习', '雅思', '英语'])),
    ('英语', ('学习', '语言', ['学习', '英语'])),
    ('python', ('技术', '编程', ['技术', 'Python'])),
    ('ai', ('技术', '人工智能', ['技术', 'AI'])),
    ('效率', ('成长', '效率', ['成长', '效率'])),
    ('时间管理', ('成长', '效率', ['成长', '时间管理'])),
    ('面试', ('职业', '求职', ['职业', '面试'])),
    ('健身', ('生活', '健康', ['生活', '健身'])),
    ('做饭', ('生活', '饮食', ['生活', '做饭'])),
]


_PLATFORM_DEFAULTS = {
    'bilibili': ('视频', 'B站', ['B站', '视频']),
    'douyin': ('视频', '抖音', ['抖音', '视频']),
    'xiaohongshu': ('收藏', '小红书', ['小红书', '笔记']),
    'chrome': ('收藏', '书签', ['书签']),
    'edge': ('收藏', '书签', ['书签']),
    'custom': ('收藏', '导入', ['导入']),
}


_SOURCE_TYPE_TAGS = {
    'bilibili_favorite_video': ['收藏夹视频'],
    'douyin_favorite_video': ['收藏视频'],
    'xiaohongshu_page_item': ['收藏笔记'],
    'chrome_bookmarks': ['浏览器书签'],
    'json_import': ['导入内容'],
    'browser_snapshot': ['页面快照'],
}


def infer_taxonomy(*, source_platform: str, source_type: str, title: str, summary: str, content_text: str, tags: list[str] | None, category_primary: str, category_secondary: str) -> dict[str, Any]:
    """根据已有字段推断更稳定的分类和标签。"""
    existing_tags = [str(tag).strip() for tag in list(tags or []) if str(tag).strip()]
    platform_key = str(source_platform or '').strip().lower()
    source_type_key = str(source_type or '').strip().lower()
    text = ' '.join([_normalize_text(title), _normalize_text(summary), _normalize_text(content_text)])

    default_primary, default_secondary, default_tags = _PLATFORM_DEFAULTS.get(platform_key, ('收藏', '未分类', ['收藏']))
    final_primary = str(category_primary or '').strip() or default_primary
    final_secondary = str(category_secondary or '').strip() or default_secondary
    merged_tags: list[str] = []

    def add_tag(value: str) -> None:
        clean = str(value or '').strip()
        if clean and clean not in merged_tags:
            merged_tags.append(clean)

    for tag in existing_tags:
        add_tag(tag)
    for tag in default_tags:
        add_tag(tag)
    for tag in _SOURCE_TYPE_TAGS.get(source_type_key, []):
        add_tag(tag)

    matched_primary = False
    matched_secondary = False
    for keyword, (primary, secondary, extra_tags) in _KEYWORD_RULES:
        if keyword in text:
            if not str(category_primary or '').strip() and not matched_primary:
                final_primary = primary
                matched_primary = True
            if not str(category_secondary or '').strip() and not matched_secondary:
                final_secondary = secondary
                matched_secondary = True
            for tag in extra_tags:
                add_tag(tag)

    if '视频' in default_tags and '视频' not in merged_tags:
        add_tag('视频')
    if source_type_key in VIDEO_SOURCE_TYPES and '视频' not in merged_tags:
        add_tag('视频')

    return {
        'category_primary': final_primary,
        'category_secondary': final_secondary,
        'tags': merged_tags,
        'is_inferred': (final_primary != str(category_primary or '').strip())
        or (final_secondary != str(category_secondary or '').strip())
        or (merged_tags != existing_tags),
    }
