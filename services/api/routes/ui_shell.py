"""统一页面外壳，提供个人知识馆风格的布局和组件。"""

from __future__ import annotations

import html


def build_page_shell(
    *,
    title: str,
    hero_title: str,
    hero_subtitle: str,
    body: str,
    active_nav: str = '',
    extra_head: str = '',
    extra_script: str = '',
) -> str:
    """生成统一风格的 HTML 页面。"""
    nav_items = [
        ('/', '总馆', 'home'),
        ('/items', '内容库', 'items'),
        ('/knowledge', '知识检索', 'knowledge'),
        ('/chat', '研究问答', 'chat'),
        ('/bilibili', 'B 站分馆', 'bilibili'),
        ('/xiaohongshu', '小红书分馆', 'xiaohongshu'),
        ('/douyin', '抖音分馆', 'douyin'),
    ]
    nav_markup = ''.join(
        f'<a class="cs-nav-link{" is-active" if key == active_nav else ""}" href="{html.escape(href)}">{html.escape(label)}</a>'
        for href, label, key in nav_items
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <style>
    :root {{
      --paper: #f4eee2;
      --paper-deep: #ebe1d1;
      --ink: #1f1a17;
      --ink-soft: #64574b;
      --line: rgba(69, 55, 45, 0.18);
      --accent: #2f6f68;
      --accent-soft: rgba(47, 111, 104, 0.12);
      --warn: #9b6b3c;
      --warn-soft: rgba(155, 107, 60, 0.12);
      --danger: #9f4545;
      --danger-soft: rgba(159, 69, 69, 0.12);
      --card: rgba(255, 251, 245, 0.84);
      --shadow: 0 24px 60px rgba(49, 35, 22, 0.08);
      --radius-xl: 28px;
      --radius-lg: 20px;
      --radius-md: 14px;
      --radius-sm: 10px;
      --content-width: 1180px;
    }}

    * {{ box-sizing: border-box; }}
    html {{ background: linear-gradient(180deg, #f6f1e7 0%, #efe6d8 100%); }}
    body {{
      margin: 0;
      color: var(--ink);
      background:
        radial-gradient(circle at top left, rgba(47, 111, 104, 0.08), transparent 30%),
        radial-gradient(circle at 85% 10%, rgba(142, 108, 61, 0.08), transparent 24%),
        linear-gradient(180deg, #f6f1e7 0%, #efe6d8 100%);
      font-family: "Source Han Serif SC", "Noto Serif SC", "STSong", serif;
      line-height: 1.6;
      min-height: 100vh;
    }}
    a {{ color: inherit; text-decoration: none; }}
    button, input, select, textarea {{ font: inherit; }}
    .cs-page {{ width: min(var(--content-width), calc(100vw - 32px)); margin: 0 auto; padding: 28px 0 40px; }}
    .cs-topbar {{ display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 24px; padding: 12px 16px; border: 1px solid var(--line); border-radius: 999px; background: rgba(255, 249, 241, 0.7); backdrop-filter: blur(10px); box-shadow: 0 16px 32px rgba(49, 35, 22, 0.06); position: sticky; top: 12px; z-index: 20; }}
    .cs-brand {{ display: flex; align-items: center; gap: 12px; min-width: 0; }}
    .cs-brand-mark {{ width: 44px; height: 44px; border-radius: 14px; background: linear-gradient(135deg, rgba(47, 111, 104, 0.94), rgba(31, 58, 55, 0.92)); display: grid; place-items: center; color: #f8f1e7; font-size: 18px; font-weight: 700; letter-spacing: 0.16em; box-shadow: inset 0 1px 0 rgba(255,255,255,0.25); }}
    .cs-brand-copy {{ min-width: 0; }}
    .cs-brand-title {{ margin: 0; font-size: 15px; letter-spacing: 0.18em; text-transform: uppercase; }}
    .cs-brand-subtitle {{ margin: 2px 0 0; color: var(--ink-soft); font-size: 12px; }}
    .cs-nav {{ display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }}
    .cs-nav-link {{ padding: 10px 14px; border-radius: 999px; color: var(--ink-soft); transition: background-color .18s ease, color .18s ease, transform .18s ease; }}
    .cs-nav-link:hover {{ background: rgba(47, 111, 104, 0.08); color: var(--ink); transform: translateY(-1px); }}
    .cs-nav-link.is-active {{ background: var(--accent); color: #f8f1e7; }}
    .cs-hero {{ display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(260px, 0.9fr); gap: 20px; margin-bottom: 22px; }}
    .cs-hero-main, .cs-hero-side, .cs-panel {{ border: 1px solid var(--line); border-radius: var(--radius-xl); background: var(--card); box-shadow: var(--shadow); position: relative; overflow: hidden; }}
    .cs-hero-main {{ padding: 30px; }}
    .cs-hero-main::before {{ content: ""; position: absolute; inset: 0; background: linear-gradient(145deg, rgba(47, 111, 104, 0.12), transparent 42%), linear-gradient(180deg, rgba(255,255,255,0.22), transparent 38%); pointer-events: none; }}
    .cs-eyebrow {{ display: inline-flex; align-items: center; gap: 8px; padding: 6px 12px; border-radius: 999px; background: var(--accent-soft); color: var(--accent); font-size: 12px; letter-spacing: 0.12em; text-transform: uppercase; }}
    .cs-hero-title {{ margin: 18px 0 12px; font-size: clamp(34px, 5vw, 54px); line-height: 1.04; letter-spacing: -0.04em; }}
    .cs-hero-subtitle {{ max-width: 60ch; margin: 0; color: var(--ink-soft); font-size: 16px; }}
    .cs-hero-side {{ padding: 24px 22px; display: grid; gap: 14px; align-content: start; background: linear-gradient(180deg, rgba(255, 251, 245, 0.88), rgba(244, 236, 222, 0.84)); }}
    .cs-side-label {{ color: var(--ink-soft); font-size: 12px; letter-spacing: 0.12em; text-transform: uppercase; }}
    .cs-side-stat {{ display: grid; gap: 2px; padding-bottom: 12px; border-bottom: 1px dashed var(--line); }}
    .cs-side-stat:last-child {{ padding-bottom: 0; border-bottom: 0; }}
    .cs-side-value {{ font-size: 28px; font-weight: 700; }}
    .cs-layout {{ display: grid; gap: 20px; }}
    .cs-grid-2 {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px; }}
    .cs-grid-3 {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }}
    .cs-panel {{ padding: 24px; }}
    .cs-panel-title {{ margin: 0 0 10px; font-size: 22px; letter-spacing: -0.02em; }}
    .cs-panel-subtitle {{ margin: 0 0 18px; color: var(--ink-soft); font-size: 14px; }}
    .cs-card-list {{ display: grid; gap: 12px; }}
    .cs-record, .cs-search-result {{ border: 1px solid rgba(69, 55, 45, 0.12); border-radius: var(--radius-lg); padding: 16px 18px; background: rgba(255, 251, 245, 0.9); transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease; }}
    .cs-record:hover, .cs-search-result:hover {{ transform: translateY(-2px); box-shadow: 0 18px 30px rgba(49, 35, 22, 0.08); border-color: rgba(47, 111, 104, 0.26); }}
    .cs-record-title {{ margin: 0 0 6px; font-size: 18px; }}
    .cs-meta {{ color: var(--ink-soft); font-size: 13px; }}
    .cs-copy {{ margin: 10px 0 0; color: var(--ink); font-size: 14px; }}
    .cs-chip-row {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }}
    .cs-chip {{ display: inline-flex; align-items: center; gap: 6px; padding: 6px 10px; border-radius: 999px; background: rgba(100, 87, 75, 0.08); color: var(--ink-soft); font-size: 12px; }}
    .cs-chip.is-accent {{ background: var(--accent-soft); color: var(--accent); }}
    .cs-chip.is-running {{ background: var(--warn-soft); color: var(--warn); }}
    .cs-chip.is-failed {{ background: var(--danger-soft); color: var(--danger); }}
    .cs-chip.is-done {{ background: rgba(72, 117, 82, 0.12); color: #487552; }}
    .cs-actions {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 16px; }}
    .cs-toolbar {{ display: flex; flex-wrap: wrap; gap: 12px; justify-content: space-between; align-items: center; }}
    .cs-stack {{ display: grid; gap: 12px; }}
    .cs-progress-track {{ width: 100%; height: 10px; border-radius: 999px; background: rgba(69, 55, 45, 0.10); overflow: hidden; }}
    .cs-progress-bar {{ height: 100%; border-radius: 999px; background: linear-gradient(90deg, var(--accent), #4f9389); transition: width .24s ease; }}
    .cs-progress-bar.is-paused {{ background: linear-gradient(90deg, var(--warn), #c08b55); }}
    .cs-progress-bar.is-cancelled, .cs-progress-bar.is-failed {{ background: linear-gradient(90deg, var(--danger), #c56b6b); }}
    .cs-button-danger {{ border: 0; border-radius: 999px; padding: 11px 16px; cursor: pointer; background: rgba(159, 69, 69, 0.10); color: var(--danger); transition: transform .18s ease, opacity .18s ease, background-color .18s ease; }}
    .cs-button-danger:hover {{ transform: translateY(-1px); }}
    .cs-button-danger[disabled] {{ opacity: 0.55; cursor: wait; transform: none; }}
    .cs-button, .cs-button-ghost {{ border: 0; border-radius: 999px; padding: 11px 16px; cursor: pointer; transition: transform .18s ease, opacity .18s ease, background-color .18s ease; }}
    .cs-button {{ background: var(--accent); color: #f8f1e7; box-shadow: 0 10px 18px rgba(47, 111, 104, 0.18); }}
    .cs-button:hover, .cs-button-ghost:hover {{ transform: translateY(-1px); }}
    .cs-button[disabled], .cs-button-ghost[disabled] {{ opacity: 0.55; cursor: wait; transform: none; }}
    .cs-button-ghost {{ background: rgba(69, 55, 45, 0.07); color: var(--ink); }}
    .cs-form {{ display: grid; gap: 14px; }}
    .cs-form-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }}
    .cs-field {{ display: grid; gap: 8px; }}
    .cs-label {{ color: var(--ink-soft); font-size: 13px; }}
    .cs-input, .cs-select, .cs-textarea {{ width: 100%; padding: 12px 14px; border-radius: 14px; border: 1px solid rgba(69, 55, 45, 0.14); background: rgba(255, 250, 243, 0.96); color: var(--ink); outline: none; transition: border-color .18s ease, box-shadow .18s ease, background-color .18s ease; }}
    .cs-input:focus, .cs-select:focus, .cs-textarea:focus {{ border-color: rgba(47, 111, 104, 0.38); box-shadow: 0 0 0 4px rgba(47, 111, 104, 0.10); background: rgba(255, 252, 247, 1); }}
    .cs-empty {{ padding: 18px; border-radius: var(--radius-lg); background: rgba(69, 55, 45, 0.04); color: var(--ink-soft); font-size: 14px; }}
    .cs-kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; }}
    .cs-kpi {{ padding: 16px; border-radius: var(--radius-lg); background: rgba(255, 251, 245, 0.78); border: 1px solid rgba(69, 55, 45, 0.12); }}
    .cs-kpi-label {{ color: var(--ink-soft); font-size: 12px; letter-spacing: 0.08em; text-transform: uppercase; }}
    .cs-kpi-value {{ margin-top: 6px; font-size: 28px; font-weight: 700; }}
    .cs-split {{ display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(320px, 0.8fr); gap: 20px; }}
    .cs-answer {{ white-space: pre-wrap; font-size: 15px; }}
    .cs-note {{ margin-top: 8px; color: var(--ink-soft); font-size: 13px; }}
    @media (max-width: 960px) {{
      .cs-topbar {{ border-radius: 24px; align-items: start; flex-direction: column; }}
      .cs-nav {{ justify-content: flex-start; }}
      .cs-hero, .cs-grid-2, .cs-split {{ grid-template-columns: 1fr; }}
      .cs-form-grid {{ grid-template-columns: 1fr; }}
    }}
  </style>
  {extra_head}
</head>
<body>
  <div class="cs-page">
    <header class="cs-topbar">
      <div class="cs-brand">
        <div class="cs-brand-mark">藏</div>
        <div class="cs-brand-copy">
          <h1 class="cs-brand-title">Cangshi</h1>
          <p class="cs-brand-subtitle">个人知识馆 · 收藏整理 · 检索问答</p>
        </div>
      </div>
      <nav class="cs-nav">{nav_markup}</nav>
    </header>
    <section class="cs-hero">
      <div class="cs-hero-main">
        <div class="cs-eyebrow">Personal Knowledge Archive</div>
        <h2 class="cs-hero-title">{html.escape(hero_title)}</h2>
        <p class="cs-hero-subtitle">{html.escape(hero_subtitle)}</p>
      </div>
      <aside class="cs-hero-side">
        <div class="cs-side-stat">
          <div class="cs-side-label">馆藏方向</div>
          <div class="cs-side-value">统一收藏</div>
          <div class="cs-meta">把分散平台的内容整理成可检索、可追溯的个人知识资产。</div>
        </div>
        <div class="cs-side-stat">
          <div class="cs-side-label">当前体验</div>
          <div class="cs-side-value">阅读优先</div>
          <div class="cs-meta">减少机器化信息堆叠，保留明确状态、操作反馈和内容线索。</div>
        </div>
      </aside>
    </section>
    {body}
  </div>
  {extra_script}
</body>
</html>"""