from __future__ import annotations

import html

from fastapi import HTTPException
from fastapi.responses import HTMLResponse

from packages.knowledge import ContentLibraryBatchService
from packages.storage.import_repository import ImportRepository
from packages.storage.item_repository import ItemRepository
from services.api.config import load_config
from services.api.routes.ui_shell import build_page_shell


STATE_OPTIONS = [
    ('', '全部状态'),
    ('unindexed', '未检索'),
    ('indexed', '已检索'),
    ('video_pending_asr', '视频未转写'),
    ('video_asr_completed', '视频已转写'),
    ('embedding_running', '向量处理中'),
]


def _record_card(*, title: str, meta: str, copy: str, actions: str = '', chips: str = '') -> str:
    """渲染统一的内容卡片。"""
    return f'''<article class="cs-record">
<h3 class="cs-record-title">{title}</h3>
<p class="cs-meta">{meta}</p>
<p class="cs-copy">{copy}</p>
{chips}
{actions}
</article>'''


def _chip(text: str, kind: str = '') -> str:
    """渲染状态标签。"""
    css = f'cs-chip {kind}'.strip()
    return f'<span class="{css}">{html.escape(text)}</span>'


def _status_chip(label: str) -> str:
    """把状态文案映射成样式标签。"""
    clean = str(label or '').strip()
    if clean in {'已检索', '已语音识别', '已完成'}:
        return _chip(clean, 'is-done')
    if clean in {'检索中', '识别中', '运行中'}:
        return _chip(clean, 'is-running')
    if clean in {'检索失败', '识别失败', '失败'}:
        return _chip(clean, 'is-failed')
    if clean in {'不适用', '暂未支持'}:
        return _chip(clean)
    return _chip(clean, 'is-accent') if clean else ''


def _job_label(job_type: str) -> str:
    """把批量任务类型转成页面可读文字。"""
    mapping = {
        'content_index': '批量进入检索',
        'video_asr': '批量视频语音分析',
    }
    return mapping.get(str(job_type or ''), str(job_type or '批量任务'))


def _job_status_label(job: dict) -> tuple[str, str]:
    """渲染批量任务状态。"""
    status = str(job.get('status', '') or '')
    if job.get('cancelled'):
        return '已取消', 'is-failed'
    if job.get('paused'):
        return '已暂停', 'is-running'
    mapping = {
        'queued': ('等待开始', ''),
        'running': ('运行中', 'is-running'),
        'completed': ('已完成', 'is-done'),
        'failed': ('失败', 'is-failed'),
        'cancelled': ('已取消', 'is-failed'),
        'paused': ('已暂停', 'is-running'),
    }
    return mapping.get(status, (status or '未知', ''))


def _render_job_card(job: dict) -> str:
    """渲染批量任务卡片。"""
    status_text, _status_kind = _job_status_label(job)
    percent = int(job.get('progress_percent', 0) or 0)
    bar_class = 'cs-progress-bar'
    if job.get('cancelled'):
        bar_class += ' is-cancelled'
    elif job.get('paused'):
        bar_class += ' is-paused'
    elif str(job.get('status', '')) == 'failed':
        bar_class += ' is-failed'
    actions = ''
    if str(job.get('status', '')) == 'running' and not job.get('paused') and not job.get('cancelled'):
        actions = f'''<div class="cs-actions"><button class="cs-button-ghost js-job-action" type="button" data-action="pause" data-job-id="{job['id']}">暂停</button><button class="cs-button-danger js-job-action" type="button" data-action="cancel" data-job-id="{job['id']}">取消</button></div>'''
    elif job.get('paused'):
        actions = f'''<div class="cs-actions"><button class="cs-button js-job-action" type="button" data-action="resume" data-job-id="{job['id']}">继续</button><button class="cs-button-danger js-job-action" type="button" data-action="cancel" data-job-id="{job['id']}">取消</button></div>'''
    return f'''<article class="cs-record" data-job-card="{job['id']}">
<h3 class="cs-record-title">{html.escape(_job_label(job.get('job_type', '')))}</h3>
<p class="cs-meta">任务 #{job['id']} · {html.escape(status_text)} · 已处理 {job.get('processed_count', 0)}/{job.get('total_count', 0)}</p>
<div class="cs-progress-track"><div class="{bar_class}" style="width:{percent}%"></div></div>
<div class="cs-chip-row">{_chip(f"进度 {percent}%", 'is-accent')}{_status_chip(status_text)}{_chip(f"成功 {job.get('success_count', 0)}")}{_chip(f"失败 {job.get('failed_count', 0)}")}</div>
{actions}
</article>'''


def _library_row_payload(row: dict) -> dict:
    """把内容库聚合结果压平成页面和接口可直接使用的结构。"""
    item = row.get('item')
    if item is None:
        return dict(row)
    return {
        'id': item.id,
        'title': item.title,
        'url': item.url,
        'source_platform': item.source_platform,
        'source_type': item.source_type,
        'summary': item.summary,
        'content_text': item.content_text,
        'tags': list(row.get('effective_tags', item.tags) or []),
        'category_primary': row.get('effective_category_primary', item.category_primary),
        'category_secondary': row.get('effective_category_secondary', item.category_secondary),
        'retrieval_status': row.get('retrieval_status', ''),
        'embedding_status': row.get('embedding_status', ''),
        'asr_status': row.get('asr_status', ''),
        'is_video': bool(row.get('is_video', False)),
    }


def _render_library_card(row: dict) -> str:
    """渲染内容库工作台里的内容卡片。"""
    row = _library_row_payload(row)
    taxonomy_chips = []
    if row.get('category_primary'):
        taxonomy_chips.append(_chip(row['category_primary'], 'is-accent'))
    if row.get('category_secondary'):
        taxonomy_chips.append(_chip(row['category_secondary']))
    for tag_name in list(row.get('tags', []) or [])[:6]:
        taxonomy_chips.append(_chip(tag_name))
    if not taxonomy_chips:
        taxonomy_chips.append(_chip('待补分类'))
    state_chips = [
        _status_chip(str(row.get('retrieval_status', '未检索'))),
        _status_chip(str(row.get('embedding_status', '未开始'))),
        _status_chip(str(row.get('asr_status', '不适用'))),
    ]
    actions = '<div class="cs-actions">'
    actions += f'<a class="cs-button-ghost" href="/items/{row["id"]}">查看详情</a>'
    if row.get('url'):
        actions += f'<a class="cs-button-ghost" href="{html.escape(row["url"])}" target="_blank" rel="noreferrer">打开原文</a>'
    actions += '</div>'
    meta = f'#{row["id"]} · {html.escape(str(row.get("source_platform", "") or ""))} · {html.escape(str(row.get("source_type", "") or ""))}'
    copy = html.escape(str(row.get('summary') or row.get('content_text') or row.get('url') or ''))
    chips = f'<div class="cs-chip-row">{"".join(taxonomy_chips + state_chips)}</div>'
    return _record_card(
        title=f'<a href="/items/{row["id"]}">{html.escape(str(row.get("title") or "未命名内容"))}</a>',
        meta=meta,
        copy=copy,
        chips=chips,
        actions=actions,
    )


def register_item_routes(app, db, config=None, batch_service=None) -> None:
    repo = ItemRepository(db)
    import_repo = ImportRepository(db)
    runtime_config = config or load_config()
    content_batch_service = batch_service or ContentLibraryBatchService(db, runtime_config)

    @app.get('/', response_class=HTMLResponse)
    def home_page() -> HTMLResponse:
        total_items = repo.count_items()
        platforms = repo.list_platforms()
        categories = repo.list_categories()
        latest_job = import_repo.latest_completed_job()
        latest_summary = '<div class="cs-empty">最近还没有新的成功导入记录。</div>'
        if latest_job:
            recent_items = repo.list_recent_items_for_job(latest_job.id, limit=5)
            cards = ''.join(
                _record_card(
                    title=f'<a href="/items/{item.id}">{html.escape(item.title)}</a>',
                    meta=f'{html.escape(item.source_platform)} · {html.escape(item.source_type)}',
                    copy=html.escape(item.summary or item.content_text[:120] or item.url),
                    actions=f'<div class="cs-actions"><a class="cs-button-ghost" href="/items/{item.id}">查看内容</a></div>',
                )
                for item in recent_items
            ) or '<div class="cs-empty">本次导入没有生成可展示内容。</div>'
            latest_summary = f'''
<section class="cs-panel">
  <h2 class="cs-panel-title">最近一次入馆</h2>
  <p class="cs-panel-subtitle">来源：{html.escape(latest_job.source_name)} · 类型：{html.escape(latest_job.job_type)} · 新增 {latest_job.item_count} 条</p>
  <div class="cs-card-list">{cards}</div>
  <div class="cs-actions"><a class="cs-button-ghost" href="/imports">查看导入任务</a></div>
</section>'''
        body = f'''
<div class="cs-layout">
  <section class="cs-panel">
    <div class="cs-kpis">
      <div class="cs-kpi"><div class="cs-kpi-label">馆藏总数</div><div class="cs-kpi-value">{total_items}</div></div>
      <div class="cs-kpi"><div class="cs-kpi-label">已接平台</div><div class="cs-kpi-value">{len(platforms)}</div></div>
      <div class="cs-kpi"><div class="cs-kpi-label">分类数量</div><div class="cs-kpi-value">{len(categories)}</div></div>
    </div>
    <div class="cs-actions">
      <a class="cs-button" href="/items">进入内容库</a>
      <a class="cs-button-ghost" href="/knowledge">进入知识检索</a>
      <a class="cs-button-ghost" href="/chat">进入研究问答</a>
      <a class="cs-button-ghost" href="/imports">导入与同步</a>
    </div>
  </section>
  <div class="cs-grid-2">
    <section class="cs-panel">
      <h2 class="cs-panel-title">分馆入口</h2>
      <p class="cs-panel-subtitle">三个平台页面已经统一成相同的采集与知识处理风格。</p>
      <div class="cs-card-list">
        {_record_card(title='<a href="/bilibili">B 站分馆</a>', meta='视频收藏 · 扫码登录 · 收藏夹同步', copy='适合先跑通带音频转写的完整知识链路。', actions='<div class="cs-actions"><a class="cs-button-ghost" href="/bilibili">打开分馆</a></div>')}
        {_record_card(title='<a href="/xiaohongshu">小红书分馆</a>', meta='收藏笔记 · 页面读取 · 本地同步', copy='重点是把文本内容稳定接入统一知识处理。', actions='<div class="cs-actions"><a class="cs-button-ghost" href="/xiaohongshu">打开分馆</a></div>')}
        {_record_card(title='<a href="/douyin">抖音分馆</a>', meta='收藏视频 · 页面预览 · 本地同步', copy='当前先完成视频收藏整理，后续再补更深的知识处理。', actions='<div class="cs-actions"><a class="cs-button-ghost" href="/douyin">打开分馆</a></div>')}
      </div>
    </section>
    <section class="cs-panel">
      <h2 class="cs-panel-title">使用路径</h2>
      <p class="cs-panel-subtitle">从同步，到检索，再到问答，形成一条连贯的馆藏处理流程。</p>
      <div class="cs-card-list">
        {_record_card(title='1. 进入内容库', meta='分类 / 标签 / 状态处理', copy='先确认内容是否进馆、是否补好分类，哪些还没进入检索。')}
        {_record_card(title='2. 运行知识处理', meta='向量入库 / 语音分析', copy='一批一批处理，不需要再逐条手动操作。')}
        {_record_card(title='3. 进入研究问答', meta='语义检索 / 带出处回答', copy='从馆藏里找材料，再把结果带出处地回答出来。')}
      </div>
    </section>
  </div>
  {latest_summary}
</div>'''
        return HTMLResponse(build_page_shell(title='Cangshi 个人知识馆', hero_title='把分散收藏，整理成真正可用的个人知识馆。', hero_subtitle='这里不是普通的内容列表，而是你后续检索、问答和复盘的统一入口。', body=body, active_nav='home'))

    @app.get('/items', response_class=HTMLResponse)
    def list_items_page(page: int = 1, limit: int = 20, platform: str = '', category: str = '', source_type: str = '', tag: str = '', q: str = '', state: str = '') -> HTMLResponse:
        page = max(page, 1)
        limit = max(1, min(limit, 100))
        total = repo.count_items(platform=platform, category=category, source_type=source_type, tag=tag, query=q, state=state)
        total_pages = max((total + limit - 1) // limit, 1)
        page = min(page, total_pages)
        offset = (page - 1) * limit
        rows = repo.list_item_library_rows(limit=limit, offset=offset, platform=platform, category=category, source_type=source_type, tag=tag, query=q, state=state)
        platforms = repo.list_platforms()
        categories = repo.list_categories()
        source_types = repo.list_source_types()
        jobs = content_batch_service.list_jobs(limit=6)
        overview = {
            'total': total,
            'indexed': repo.count_items(platform=platform, category=category, source_type=source_type, tag=tag, query=q, state='indexed'),
            'unindexed': repo.count_items(platform=platform, category=category, source_type=source_type, tag=tag, query=q, state='unindexed'),
            'video_pending_asr': repo.count_items(platform=platform, category=category, source_type=source_type, tag=tag, query=q, state='video_pending_asr'),
            'video_asr_completed': repo.count_items(platform=platform, category=category, source_type=source_type, tag=tag, query=q, state='video_asr_completed'),
        }

        def _opt(value: str, current: str, label: str | None = None) -> str:
            selected = ' selected' if value == current else ''
            return f'<option value="{html.escape(value)}"{selected}>{html.escape(label or value)}</option>'

        quick_filters = ''.join(
            f'<a class="cs-button-ghost" href="/items?page=1&limit={limit}&platform={html.escape(platform)}&category={html.escape(category)}&source_type={html.escape(source_type)}&tag={html.escape(tag)}&q={html.escape(q)}&state={html.escape(value)}">{html.escape(label)}</a>'
            for value, label in STATE_OPTIONS
        )
        cards = ''.join(_render_library_card(row) for row in rows) or '<div class="cs-empty">当前筛选条件下还没有内容。</div>'
        jobs_markup = ''.join(_render_job_card(job) for job in jobs) or '<div class="cs-empty">还没有批量处理任务。</div>'
        pagination = f'''
<div class="cs-actions">
  <a class="cs-button-ghost" href="/items?page={max(page - 1, 1)}&limit={limit}&platform={html.escape(platform)}&category={html.escape(category)}&source_type={html.escape(source_type)}&tag={html.escape(tag)}&q={html.escape(q)}&state={html.escape(state)}">上一页</a>
  <span class="cs-chip is-accent">第 {page} / {total_pages} 页</span>
  <a class="cs-button-ghost" href="/items?page={min(page + 1, total_pages)}&limit={limit}&platform={html.escape(platform)}&category={html.escape(category)}&source_type={html.escape(source_type)}&tag={html.escape(tag)}&q={html.escape(q)}&state={html.escape(state)}">下一页</a>
</div>'''
        body = f'''
<div class="cs-layout">
  <section class="cs-panel">
    <div class="cs-toolbar">
      <div>
        <h2 class="cs-panel-title">内容库工作台</h2>
        <p class="cs-panel-subtitle">先筛选，再批量处理，最后直接进入检索和问答。</p>
      </div>
      <div id="itemsActionStatus" class="cs-chip">等待操作</div>
    </div>
    <div class="cs-kpis">
      <div class="cs-kpi"><div class="cs-kpi-label">当前结果</div><div class="cs-kpi-value">{overview['total']}</div></div>
      <div class="cs-kpi"><div class="cs-kpi-label">已检索</div><div class="cs-kpi-value">{overview['indexed']}</div></div>
      <div class="cs-kpi"><div class="cs-kpi-label">未检索</div><div class="cs-kpi-value">{overview['unindexed']}</div></div>
      <div class="cs-kpi"><div class="cs-kpi-label">待语音分析</div><div class="cs-kpi-value">{overview['video_pending_asr']}</div></div>
      <div class="cs-kpi"><div class="cs-kpi-label">已语音识别</div><div class="cs-kpi-value">{overview['video_asr_completed']}</div></div>
    </div>
    <form method="get" action="/items" class="cs-form" id="itemsFilterForm">
      <div class="cs-form-grid">
        <label class="cs-field"><span class="cs-label">关键词</span><input class="cs-input" id="itemsQuery" name="q" value="{html.escape(q)}"></label>
        <label class="cs-field"><span class="cs-label">标签</span><input class="cs-input" id="itemsTag" name="tag" value="{html.escape(tag)}"></label>
        <label class="cs-field"><span class="cs-label">平台</span><select class="cs-select" id="itemsPlatform" name="platform">{_opt('', platform, '全部平台')}{''.join(_opt(name, platform) for name in platforms)}</select></label>
        <label class="cs-field"><span class="cs-label">分类</span><select class="cs-select" id="itemsCategory" name="category">{_opt('', category, '全部分类')}{''.join(_opt(name, category) for name in categories)}</select></label>
        <label class="cs-field"><span class="cs-label">来源类型</span><select class="cs-select" id="itemsSourceType" name="source_type">{_opt('', source_type, '全部来源类型')}{''.join(_opt(name, source_type) for name in source_types)}</select></label>
        <label class="cs-field"><span class="cs-label">处理状态</span><select class="cs-select" id="itemsState" name="state">{''.join(_opt(value, state, label) for value, label in STATE_OPTIONS)}</select></label>
        <label class="cs-field"><span class="cs-label">每页数量</span><input class="cs-input" name="limit" value="{limit}"></label>
      </div>
      <div class="cs-actions">
        <button class="cs-button" type="submit">开始筛选</button>
        <button class="cs-button-ghost" id="repairTaxonomyButton" type="button">补全分类与标签</button>
        <button class="cs-button" id="startIndexButton" type="button">一键全部检索</button>
        <button class="cs-button" id="startVideoAsrButton" type="button">视频语音分析</button>
        <a class="cs-button-ghost" href="/knowledge" target="_blank" rel="noreferrer">打开知识检索</a>
        <a class="cs-button-ghost" href="/chat" target="_blank" rel="noreferrer">打开研究问答</a>
      </div>
    </form>
    <div class="cs-actions">{quick_filters}</div>
    <p class="cs-note">批量任务默认只处理当前筛选结果；视频语音分析当前优先支持 B 站视频。</p>
  </section>
  <div class="cs-grid-2">
    <section class="cs-panel">
      <h2 class="cs-panel-title">批量任务进度</h2>
      <p class="cs-panel-subtitle">这里会实时显示检索和语音分析的运行中状态、进度、暂停和取消。</p>
      <div class="cs-card-list" id="itemsJobsContainer">{jobs_markup}</div>
    </section>
    <section class="cs-panel">
      <h2 class="cs-panel-title">当前结果摘要</h2>
      <p class="cs-panel-subtitle">把内容、处理状态和后续入口放在同一页里，减少来回切换。</p>
      <div class="cs-card-list">
        {_record_card(title='批量进入检索', meta='文档建立 / 切块 / 向量入库', copy='适合把已同步的收藏内容一批推进知识检索。')}
        {_record_card(title='批量视频语音分析', meta='前 1 分钟音频 / 本地 ASR', copy='适合先把视频收藏变成可搜索文本，后续再统一进入检索。')}
        {_record_card(title='内容库到知识检索', meta='查看处理结果', copy='处理完成后可直接打开知识检索或研究问答，继续往下走。', actions='<div class="cs-actions"><a class="cs-button-ghost" href="/knowledge" target="_blank" rel="noreferrer">打开知识检索</a><a class="cs-button-ghost" href="/chat" target="_blank" rel="noreferrer">打开研究问答</a></div>')}
      </div>
    </section>
  </div>
  <section class="cs-panel">
    <h2 class="cs-panel-title">内容列表</h2>
    <p class="cs-panel-subtitle">每条内容都会显示分类、标签、检索状态和语音识别状态。</p>
    {pagination}
    <div class="cs-card-list">{cards}</div>
    {pagination}
  </section>
</div>'''
        extra_script = '''
<script>
(function () {
  const statusNode = document.getElementById('itemsActionStatus');
  const jobsContainer = document.getElementById('itemsJobsContainer');
  let pollTimer = null;
  function setStatus(text, kind) {
    if (!statusNode) return;
    statusNode.textContent = text;
    statusNode.className = 'cs-chip';
    if (kind) statusNode.classList.add(kind);
  }
  function escapeHtml(value) {
    return String(value || '').replace(/[&<>"']/g, (char) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  }
  function getFilters() {
    return {
      platform: document.getElementById('itemsPlatform')?.value || '',
      category: document.getElementById('itemsCategory')?.value || '',
      source_type: document.getElementById('itemsSourceType')?.value || '',
      tag: document.getElementById('itemsTag')?.value || '',
      query: document.getElementById('itemsQuery')?.value || '',
      state: document.getElementById('itemsState')?.value || ''
    };
  }
  function renderJobCard(job) {
    const cancelled = !!job.cancelled;
    const paused = !!job.paused;
    let statusText = '等待开始';
    let statusClass = '';
    if (cancelled) {
      statusText = '已取消';
      statusClass = 'is-failed';
    } else if (paused) {
      statusText = '已暂停';
      statusClass = 'is-running';
    } else if (job.status === 'running') {
      statusText = '运行中';
      statusClass = 'is-running';
    } else if (job.status === 'completed') {
      statusText = '已完成';
      statusClass = 'is-done';
    } else if (job.status === 'failed') {
      statusText = '失败';
      statusClass = 'is-failed';
    }
    let barClass = 'cs-progress-bar';
    if (cancelled) barClass += ' is-cancelled';
    else if (paused) barClass += ' is-paused';
    else if (job.status === 'failed') barClass += ' is-failed';
    let buttons = '';
    if (job.status === 'running' && !paused && !cancelled) {
      buttons = `<div class="cs-actions"><button class="cs-button-ghost js-job-action" type="button" data-action="pause" data-job-id="${job.id}">暂停</button><button class="cs-button-danger js-job-action" type="button" data-action="cancel" data-job-id="${job.id}">取消</button></div>`;
    } else if (paused) {
      buttons = `<div class="cs-actions"><button class="cs-button js-job-action" type="button" data-action="resume" data-job-id="${job.id}">继续</button><button class="cs-button-danger js-job-action" type="button" data-action="cancel" data-job-id="${job.id}">取消</button></div>`;
    }
    const label = job.job_type === 'video_asr' ? '批量视频语音分析' : '批量进入检索';
    return `<article class="cs-record" data-job-card="${job.id}"><h3 class="cs-record-title">${escapeHtml(label)}</h3><p class="cs-meta">任务 #${job.id} · ${escapeHtml(statusText)} · 已处理 ${job.processed_count}/${job.total_count}</p><div class="cs-progress-track"><div class="${barClass}" style="width:${job.progress_percent || 0}%"></div></div><div class="cs-chip-row"><span class="cs-chip is-accent">进度 ${job.progress_percent || 0}%</span><span class="cs-chip ${statusClass}">${escapeHtml(statusText)}</span><span class="cs-chip">成功 ${job.success_count || 0}</span><span class="cs-chip">失败 ${job.failed_count || 0}</span></div>${buttons}</article>`;
  }
  async function refreshJobs() {
    try {
      const response = await fetch('/api/items/processing-jobs?limit=6');
      const payload = await response.json();
      const jobs = Array.isArray(payload.jobs) ? payload.jobs : [];
      if (!jobsContainer) return;
      jobsContainer.innerHTML = jobs.length ? jobs.map(renderJobCard).join('') : '<div class="cs-empty">还没有批量处理任务。</div>';
      const running = jobs.find((job) => job.status === 'running' && !job.cancelled && !job.paused);
      if (running) {
        setStatus(`运行中：${running.processed_count}/${running.total_count}`, 'is-running');
      } else if (jobs.length) {
        const latest = jobs[0];
        if (latest.cancelled) setStatus('最近任务已取消', 'is-failed');
        else if (latest.paused) setStatus('最近任务已暂停', 'is-running');
        else if (latest.status === 'completed') setStatus('最近任务已完成', 'is-done');
      }
    } catch (error) {
      setStatus(error && error.message ? error.message : '刷新任务失败', 'is-failed');
    }
  }
  function startPolling() {
    if (pollTimer) window.clearInterval(pollTimer);
    pollTimer = window.setInterval(() => { void refreshJobs(); }, 2500);
  }
  async function postJson(url, body, runningText) {
    setStatus(runningText, 'is-running');
    const response = await fetch(url, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body || {})
    });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload && payload.detail ? payload.detail : '操作失败');
    }
    await refreshJobs();
    return payload;
  }
  async function repairTaxonomy() {
    const payload = await postJson('/api/items/taxonomy/repair', getFilters(), '正在补全分类与标签...');
    setStatus(`已扫描 ${payload.scanned || 0} 条，更新 ${payload.updated || 0} 条`, 'is-done');
    window.setTimeout(() => window.location.reload(), 500);
  }
  async function startJob(kind) {
    const endpoint = kind === 'video_asr' ? '/api/items/processing/video-asr/start' : '/api/items/processing/index/start';
    const text = kind === 'video_asr' ? '正在创建视频语音分析任务...' : '正在创建批量检索任务...';
    const payload = await postJson(endpoint, getFilters(), text);
    setStatus(`任务已启动：${payload.job ? payload.job.total_count : 0} 条`, 'is-running');
    startPolling();
  }
  async function handleJobAction(button) {
    const jobId = button.dataset.jobId;
    const action = button.dataset.action;
    const url = `/api/items/processing-jobs/${jobId}/${action}`;
    const actionText = action === 'pause' ? '正在暂停任务...' : action === 'resume' ? '正在继续任务...' : '正在取消任务...';
    button.disabled = true;
    try {
      await postJson(url, {}, actionText);
      if (action === 'pause') setStatus('任务已暂停', 'is-running');
      if (action === 'resume') setStatus('任务已继续', 'is-running');
      if (action === 'cancel') setStatus('任务已取消', 'is-failed');
    } catch (error) {
      setStatus(error && error.message ? error.message : '操作失败', 'is-failed');
      button.disabled = false;
    }
  }
  document.getElementById('repairTaxonomyButton')?.addEventListener('click', () => { void repairTaxonomy(); });
  document.getElementById('startIndexButton')?.addEventListener('click', () => { void startJob('index'); });
  document.getElementById('startVideoAsrButton')?.addEventListener('click', () => { void startJob('video_asr'); });
  jobsContainer?.addEventListener('click', (event) => {
    const button = event.target.closest('.js-job-action');
    if (!button) return;
    void handleJobAction(button);
  });
  startPolling();
  void refreshJobs();
})();
</script>'''
        return HTMLResponse(build_page_shell(title='内容库', hero_title='把馆藏内容变成可批量处理的工作台。', hero_subtitle='在同一页里查看状态、补分类、进入检索，再把视频做语音分析。', body=body, active_nav='items', extra_script=extra_script))

    @app.get('/items/{item_id}', response_class=HTMLResponse)
    def item_detail_page(item_id: int) -> HTMLResponse:
        item = repo.get_item(item_id)
        if item is None:
            return HTMLResponse(build_page_shell(title='未找到内容', hero_title='这条内容不存在。', hero_subtitle='它可能已经被清理，或者编号输入有误。', body='<section class="cs-panel"><div class="cs-empty">未找到对应内容，请返回列表重新查看。</div></section>', active_nav='items'))
        tags = ''.join(f'<span class="cs-chip">{html.escape(tag_name)}</span>' for tag_name in item.tags) or '<span class="cs-chip">待补分类</span>'
        body = f'''
<div class="cs-layout">
  <section class="cs-panel">
    <h2 class="cs-panel-title">内容摘要</h2>
    <p class="cs-panel-subtitle">#{item.id} · {html.escape(item.source_platform)} · {html.escape(item.source_type)}</p>
    <div class="cs-card-list">
      {_record_card(title=html.escape(item.title), meta=f'{html.escape(item.category_primary or "未分类")} / {html.escape(item.category_secondary or "未分类")}', copy=html.escape(item.summary or '暂无摘要'), chips=f'<div class="cs-chip-row">{tags}</div>', actions=f'<div class="cs-actions"><a class="cs-button" href="{html.escape(item.url)}" target="_blank" rel="noreferrer">打开原始内容</a><a class="cs-button-ghost" href="/api/items/{item.id}">查看 API</a></div>')}
    </div>
  </section>
  <div class="cs-grid-2">
    <section class="cs-panel">
      <h2 class="cs-panel-title">正文</h2>
      <div class="cs-record"><div class="cs-answer">{html.escape(item.content_text or '暂无正文')}</div></div>
    </section>
    <section class="cs-panel">
      <h2 class="cs-panel-title">原始载荷</h2>
      <div class="cs-record"><pre style="white-space:pre-wrap;overflow:auto;">{html.escape(str(item.raw_payload))}</pre></div>
    </section>
  </div>
</div>'''
        return HTMLResponse(build_page_shell(title=item.title, hero_title=item.title, hero_subtitle='这条内容已经进入你的个人知识馆，可以继续检索、问答或回看原始来源。', body=body, active_nav='items'))

    @app.get('/api/items/library')
    def list_library_items(page: int = 1, limit: int = 20, platform: str = '', category: str = '', source_type: str = '', tag: str = '', q: str = '', state: str = '') -> dict:
        page = max(page, 1)
        limit = max(1, min(limit, 100))
        offset = (page - 1) * limit
        rows = repo.list_item_library_rows(limit=limit, offset=offset, platform=platform, category=category, source_type=source_type, tag=tag, query=q, state=state)
        total = repo.count_items(platform=platform, category=category, source_type=source_type, tag=tag, query=q, state=state)
        return {
            'items': [_library_row_payload(row) for row in rows],
            'page': page,
            'limit': limit,
            'offset': offset,
            'total': total,
            'platform': platform,
            'category': category,
            'source_type': source_type,
            'tag': tag,
            'query': q,
            'state': state,
        }

    @app.post('/api/items/taxonomy/repair')
    def repair_item_taxonomy(payload: dict | None = None) -> dict:
        body = payload or {}
        item_ids = repo.list_item_ids_for_processing(
            platform=str(body.get('platform', '') or ''),
            category=str(body.get('category', '') or ''),
            source_type=str(body.get('source_type', '') or ''),
            tag=str(body.get('tag', '') or ''),
            query=str(body.get('query', '') or ''),
            state=str(body.get('state', '') or ''),
        )
        result = repo.repair_taxonomy_for_item_ids(item_ids)
        return result

    @app.get('/api/items/processing-jobs')
    def list_processing_jobs(limit: int = 10, job_type: str = '') -> dict:
        jobs = content_batch_service.list_jobs(limit=limit, job_type=job_type)
        return {'jobs': jobs, 'count': len(jobs), 'limit': limit, 'job_type': job_type}

    @app.get('/api/items/processing-jobs/{job_id}')
    def get_processing_job(job_id: int) -> dict:
        job = content_batch_service.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail='批量任务不存在')
        return {'job': job}

    @app.post('/api/items/processing/index/start')
    def start_index_processing(payload: dict | None = None) -> dict:
        job = content_batch_service.start_index_job(payload or {})
        return {'job': job}

    @app.post('/api/items/processing/video-asr/start')
    def start_video_asr_processing(payload: dict | None = None) -> dict:
        job = content_batch_service.start_video_asr_job(payload or {})
        return {'job': job}

    @app.post('/api/items/processing-jobs/{job_id}/pause')
    def pause_processing_job(job_id: int) -> dict:
        job = content_batch_service.pause_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail='批量任务不存在')
        return {'job': job}

    @app.post('/api/items/processing-jobs/{job_id}/resume')
    def resume_processing_job(job_id: int) -> dict:
        job = content_batch_service.resume_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail='批量任务不存在')
        return {'job': job}

    @app.post('/api/items/processing-jobs/{job_id}/cancel')
    def cancel_processing_job(job_id: int) -> dict:
        job = content_batch_service.cancel_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail='批量任务不存在')
        return {'job': job}

    @app.get('/api/items')
    def list_items(page: int = 1, limit: int = 20, platform: str = '', category: str = '', source_type: str = '', tag: str = '', q: str = '') -> dict:
        page = max(page, 1)
        limit = max(1, min(limit, 100))
        offset = (page - 1) * limit
        items = [item.to_dict() for item in repo.list_items(limit=limit, offset=offset, platform=platform, category=category, source_type=source_type, tag=tag, query=q)]
        total = repo.count_items(platform=platform, category=category, source_type=source_type, tag=tag, query=q)
        return {
            'items': items,
            'page': page,
            'limit': limit,
            'offset': offset,
            'total': total,
            'platform': platform,
            'category': category,
            'source_type': source_type,
            'tag': tag,
            'query': q,
        }

    @app.get('/api/items/{item_id}')
    def get_item(item_id: int) -> dict:
        item = repo.get_item(item_id)
        if item is None:
            return {'error': 'item_not_found', 'item_id': item_id}
        return {'item': item.to_dict()}
