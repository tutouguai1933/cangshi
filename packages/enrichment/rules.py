from __future__ import annotations

from packages.core.models import ItemInput


RULES = [
    ("做饭", "生活", "做饭", ["菜谱", "烹饪", "下厨"]),
    ("AI", "学习", "AI", ["人工智能", "agent", "llm"]),
    ("职场", "工作", "职场", ["沟通", "表达", "汇报"]),
    ("编程", "学习", "编程", ["python", "fastapi", "sqlite"]),
]


def enrich_item(item: ItemInput) -> ItemInput:
    haystack = " ".join(
        [
            item.title.lower(),
            item.content_text.lower(),
            item.summary.lower(),
            " ".join(tag.lower() for tag in item.tags),
        ]
    )

    for primary_label, category_primary, category_secondary, keywords in RULES:
        if primary_label.lower() in haystack or any(keyword in haystack for keyword in keywords):
            if primary_label not in item.tags:
                item.tags.append(primary_label)
            if not item.category_primary:
                item.category_primary = category_primary
            if not item.category_secondary:
                item.category_secondary = category_secondary

    if not item.summary and item.content_text:
        item.summary = item.content_text[:160]

    return item
