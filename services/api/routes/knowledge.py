from __future__ import annotations

import html

from fastapi import HTTPException
from fastapi.responses import HTMLResponse

from packages.knowledge import LocalAsrService, LocalVectorService
from packages.search.knowledge_query import KnowledgeSearchService
from packages.storage.knowledge_repository import KnowledgeRepository
from packages.storage.media_repository import MediaRepository
from services.api.config import load_config
from services.api.routes.ui_shell import build_page_shell


def _status_label(status: str) -> tuple[str, str]:
    """把任务状态映射成页面样式和可读文字。"""
    status_text = str(status or '').strip().lower()
    mapping = {
        'queued': ('is-running', '等待处理'),
        'audio_ready': ('is-running', '音频已就绪'),
        'running': ('is-running', '运行中'),
        'processing': ('is-running', '运行中'),
        'completed': ('is-done', '已完成'),
        'failed': ('is-failed', '失败'),
    }
    return mapping.get(status_text, ('', status or '未知'))


def _job_chip(status: str, *, element_id: str | None = None) -> str:
    """渲染任务状态标签。"""
    css_class, label = _status_label(status)
    attr = f' id="{html.escape(element_id)}"' if element_id else ''
    return f'<span class="cs-chip {css_class}"{attr}>状态：{html.escape(label)}</span>'


def _serialize_document(document, chunk_count: int) -> dict:
    """把知识文档压缩成页面和接口需要的字段。"""
    return {
        'id': document.id,
        'item_id': document.item_id,
        'title': document.title,
        'source_platform': document.source_platform,
        'source_type': document.source_type,
        'status': document.status,
        'source_url': document.source_url,
        'summary': document.summary,
        'chunk_count': chunk_count,
        'detail_url': f'/items/{document.item_id}' if int(document.item_id or 0) else '',
        'knowledge_url': f'/knowledge?q={document.title}',
    }


def _render_document_card(item: dict) -> str:
    """渲染最近进入知识处理的内容卡片。"""
    chips = (
        '<div class="cs-chip-row">'
        f'<span class="cs-chip is-accent">{html.escape(item["source_platform"] or "unknown")}</span>'
        f'<span class="cs-chip">{html.escape(item["source_type"] or "unknown")}</span>'
        f'<span class="cs-chip">切块 {item["chunk_count"]}</span>'
        '</div>'
    )
    actions = '<div class="cs-actions">'
    if item['detail_url']:
        actions += f'<a class="cs-button-ghost" href="{html.escape(item["detail_url"])}">查看内容</a>'
    if item['source_url']:
        actions += f'<a class="cs-button-ghost" href="{html.escape(item["source_url"])}" target="_blank" rel="noreferrer">打开原文</a>'
    actions += '</div>'
    return f'''<article class="cs-record">
<h3 class="cs-record-title">{html.escape(item['title'] or '未命名内容')}</h3>
<p class="cs-meta">文档 #{item['id']} · 状态：{html.escape(item['status'] or 'unknown')}</p>
<p class="cs-copy">{html.escape(item['summary'] or '还没有摘要。')}</p>
{chips}
{actions}
</article>'''


def _render_asr_job_card(job: dict) -> str:
    """渲染 ASR 任务卡片。"""
    status_chip = _job_chip(job.get('status', ''), element_id=f'asr-status-{job["id"]}')
    actions = ''
    if job['status'] in {'queued', 'audio_ready', 'failed'}:
        actions = f'''<div class="cs-actions">
<button class="cs-button js-run-job" type="button" data-kind="asr" data-job-id="{job['id']}">运行本地 ASR</button>
<a class="cs-button-ghost" href="{html.escape(job['detail_url'])}">查看内容</a>
</div>'''
    else:
        actions = f'''<div class="cs-actions"><a class="cs-button-ghost" href="{html.escape(job['detail_url'])}">查看内容</a></div>'''
    return f'''<article class="cs-record" id="asr-card-{job['id']}">
<h3 class="cs-record-title">{html.escape(job['title'] or '未命名内容')}</h3>
<p class="cs-meta">音频状态：{html.escape(job['audio_status'] or 'unknown')} · 模型：{html.escape(job['model_name'] or '未设置')}</p>
<div class="cs-chip-row">{status_chip}<span class="cs-chip">任务 #{job['id']}</span></div>
<p class="cs-copy" id="asr-preview-{job['id']}">{html.escape(job['transcript_preview'] or job['error_message'] or '还没有转写结果。')}</p>
<p class="cs-note">{html.escape(job['audio_path'] or '暂无本地音频路径')}</p>
{actions}
</article>'''


def _render_embedding_job_card(job: dict) -> str:
    """渲染向量任务卡片。"""
    status_chip = _job_chip(job.get('status', ''), element_id=f'embedding-status-{job["id"]}')
    actions = ''
    if job['status'] in {'queued', 'failed'}:
        actions = f'''<div class="cs-actions">
<button class="cs-button js-run-job" type="button" data-kind="embedding" data-job-id="{job['id']}">运行向量入库</button>
<a class="cs-button-ghost" href="{html.escape(job['detail_url'])}">查看内容</a>
</div>'''
    else:
        actions = f'''<div class="cs-actions"><a class="cs-button-ghost" href="{html.escape(job['detail_url'])}">查看内容</a></div>'''
    return f'''<article class="cs-record" id="embedding-card-{job['id']}">
<h3 class="cs-record-title">{html.escape(job['title'] or '未命名内容')}</h3>
<p class="cs-meta">模型：{html.escape(job['model_name'] or '未设置')} · 维度：{job['vector_dimensions']}</p>
<div class="cs-chip-row">{status_chip}<span class="cs-chip">任务 #{job['id']}</span></div>
<p class="cs-copy" id="embedding-preview-{job['id']}">{html.escape(job['error_message'] or '向量任务已准备好，可以直接入库。')}</p>
{actions}
</article>'''


def _render_search_card(result: dict) -> str:
    """渲染检索结果卡片。"""
    score_text = ''
    if 'score' in result:
        score_text = f' · 相关度 {float(result["score"]):.2f}'
    actions = '<div class="cs-actions">'
    if result.get('detail_url'):
        actions += f'<a class="cs-button-ghost" href="{html.escape(result["detail_url"])}">查看内容</a>'
    if result.get('source_url'):
        actions += f'<a class="cs-button-ghost" href="{html.escape(result["source_url"])}" target="_blank" rel="noreferrer">打开原始内容</a>'
    actions += '</div>'
    return f'''<article class="cs-search-result">
<h3 class="cs-record-title">{html.escape(result['title'])}</h3>
<p class="cs-meta">{html.escape(result['source_platform'])} · {html.escape(result['source_type'])}{score_text}</p>
<p class="cs-copy">{html.escape(result['snippet'])}</p>
{actions}
</article>'''


def _render_summary_kpi(label: str, value: int, note: str) -> str:
    """渲染概览数字卡片。"""
    return f'''<div class="cs-kpi">
<div class="cs-kpi-label">{html.escape(label)}</div>
<div class="cs-kpi-value">{value}</div>
<div class="cs-note">{html.escape(note)}</div>
</div>'''


def register_knowledge_routes(app, db, config=None, asr_service=None, vector_service=None) -> None:
    search_service = KnowledgeSearchService(db)
    knowledge_repo = KnowledgeRepository(db)
    media_repo = MediaRepository(db)
    runtime_config = config or load_config()
    local_asr_service = asr_service or LocalAsrService(db, runtime_config)
    local_vector_service = vector_service or LocalVectorService(db, runtime_config)

    @app.get('/knowledge', response_class=HTMLResponse)
    def knowledge_page(q: str = '', semantic_q: str = '', limit: int = 20, platform: str = '') -> HTMLResponse:
        recent_documents = [
            _serialize_document(document, knowledge_repo.count_chunks(document.id))
            for document in knowledge_repo.list_recent_documents(limit=limit, platform=platform)
        ]
        recent_asr_jobs = local_asr_service.list_jobs(limit=8, platform=platform)
        recent_embedding_jobs = local_vector_service.list_jobs(limit=8, platform=platform)
        summary = {
            'document_count': knowledge_repo.count_documents(platform=platform),
            'chunk_count': knowledge_repo.count_chunks(platform=platform),
            'embedding_job_count': knowledge_repo.count_embedding_jobs(platform=platform),
            'embedding_job_pending_count': knowledge_repo.count_embedding_jobs(status='queued', platform=platform),
            'audio_asset_count': media_repo.count_audio_assets(platform=platform),
            'asr_job_count': media_repo.count_asr_jobs(platform=platform),
            'asr_job_pending_count': media_repo.count_asr_jobs(status='queued', platform=platform),
        }
        keyword_results = search_service.search(q, limit=limit, platform=platform) if q else []
        semantic_results = local_vector_service.semantic_search(semantic_q, limit=limit, platform=platform) if semantic_q else []

        recent_markup = ''.join(_render_document_card(item) for item in recent_documents) or '<div class="cs-empty">还没有进入知识处理的内容。</div>'
        asr_markup = ''.join(_render_asr_job_card(job) for job in recent_asr_jobs) or '<div class="cs-empty">还没有可执行的 ASR 任务。</div>'
        embedding_markup = ''.join(_render_embedding_job_card(job) for job in recent_embedding_jobs) or '<div class="cs-empty">还没有可执行的向量任务。</div>'
        keyword_markup = ''.join(_render_search_card(result) for result in keyword_results) or '<div class="cs-empty">输入关键词后开始搜索。</div>'
        semantic_markup = ''.join(_render_search_card(result) for result in semantic_results) or '<div class="cs-empty">输入问题后开始语义检索。</div>'

        body = f'''
<div class="cs-layout">
  <section class="cs-panel">
    <h2 class="cs-panel-title">当前知识处理概览</h2>
    <p class="cs-panel-subtitle">先看材料规模，再决定是继续补处理，还是直接检索和问答。</p>
    <div class="cs-kpis">
      {_render_summary_kpi('文档总数', summary['document_count'], '已经进入知识处理的内容数')}
      {_render_summary_kpi('切块总数', summary['chunk_count'], '后续检索和问答依赖这些片段')}
      {_render_summary_kpi('音频资产总数', summary['audio_asset_count'], '已经准备好做转写的音频')}
      {_render_summary_kpi('向量任务总数', summary['embedding_job_count'], '全部向量化任务')}
      {_render_summary_kpi('待处理向量任务', summary['embedding_job_pending_count'], '需要继续运行向量入库')}
      {_render_summary_kpi('待处理转写任务', summary['asr_job_pending_count'], '还没完成 ASR 的内容')}
    </div>
    <div class="cs-actions">
      <a class="cs-button" href="/chat">进入研究问答</a>
      <a class="cs-button-ghost" href="/items" target="_blank" rel="noreferrer">查看内容库</a>
    </div>
  </section>
  <section class="cs-panel">
    <h2 class="cs-panel-title">开始检索</h2>
    <p class="cs-panel-subtitle">可以先用关键词快速定位，再用语义检索找更接近问题的材料。</p>
    <form method="get" action="/knowledge" class="cs-form">
      <div class="cs-form-grid">
        <label class="cs-field"><span class="cs-label">关键词搜索</span><input class="cs-input" id="q" name="q" value="{html.escape(q)}"></label>
        <label class="cs-field"><span class="cs-label">语义检索</span><input class="cs-input" id="semantic_q" name="semantic_q" value="{html.escape(semantic_q)}" placeholder="例如：讲了哪些时间管理方法"></label>
        <label class="cs-field"><span class="cs-label">平台</span><input class="cs-input" id="platform" name="platform" value="{html.escape(platform)}" placeholder="例如 bilibili"></label>
        <label class="cs-field"><span class="cs-label">显示数量</span><input class="cs-input" id="limit" name="limit" value="{limit}"></label>
      </div>
      <div class="cs-actions"><button class="cs-button" type="submit">开始检索</button><a class="cs-button-ghost" href="/knowledge">清空条件</a></div>
    </form>
  </section>
  <section class="cs-panel">
    <div style="display:flex;justify-content:space-between;gap:16px;align-items:center;flex-wrap:wrap;">
      <div>
        <h2 class="cs-panel-title">最近转写任务</h2>
        <p class="cs-panel-subtitle">这些任务决定了哪些视频能进入后续问答链路。</p>
      </div>
      <div id="knowledgeActionStatus" class="cs-chip">等待操作</div>
    </div>
    <div class="cs-card-list">{asr_markup}</div>
  </section>
  <section class="cs-panel">
    <h2 class="cs-panel-title">最近向量任务</h2>
    <p class="cs-panel-subtitle">点击“运行向量入库”后，会立刻显示运行中状态。</p>
    <div class="cs-card-list">{embedding_markup}</div>
  </section>
  <div class="cs-grid-2">
    <section class="cs-panel">
      <h2 class="cs-panel-title">关键词搜索结果</h2>
      <div class="cs-card-list">{keyword_markup}</div>
    </section>
    <section class="cs-panel">
      <h2 class="cs-panel-title">语义检索结果</h2>
      <div class="cs-card-list">{semantic_markup}</div>
    </section>
  </div>
  <section class="cs-panel">
    <h2 class="cs-panel-title">最近进入知识处理的内容</h2>
    <div class="cs-card-list">{recent_markup}</div>
  </section>
</div>'''

        extra_script = '''
<script>
(function () {
  const statusNode = document.getElementById('knowledgeActionStatus');
  function setStatus(text, kind) {
    if (!statusNode) return;
    statusNode.textContent = text;
    statusNode.className = 'cs-chip';
    if (kind) {
      statusNode.classList.add(kind);
    }
  }
  async function runJob(button) {
    const kind = button.dataset.kind;
    const jobId = button.dataset.jobId;
    const endpoint = kind === 'embedding'
      ? `/api/knowledge/embedding-jobs/${jobId}/run`
      : `/api/knowledge/asr-jobs/${jobId}/run`;
    const statusChip = document.getElementById(`${kind}-status-${jobId}`);
    const previewNode = document.getElementById(`${kind}-preview-${jobId}`);
    const originalText = button.textContent;
    button.disabled = true;
    button.textContent = kind === 'embedding' ? '向量计算运行中...' : 'ASR 运行中...';
    if (statusChip) {
      statusChip.textContent = '状态：运行中';
      statusChip.className = 'cs-chip is-running';
    }
    setStatus(button.textContent, 'is-running');
    try {
      const response = await fetch(endpoint, {method: 'POST'});
      const payload = await response.json();
      if (!response.ok) {
        const errorText = payload && payload.detail ? payload.detail : '任务执行失败';
        throw new Error(errorText);
      }
      const job = payload.job || {};
      if (statusChip) {
        statusChip.textContent = `状态：${job.status || 'completed'}`;
        statusChip.className = 'cs-chip is-done';
      }
      if (previewNode) {
        if (kind === 'embedding') {
          const dims = job.vector_dimensions || 0;
          previewNode.textContent = dims ? `向量入库已完成，维度 ${dims}。` : '向量入库已完成。';
        } else {
          previewNode.textContent = job.transcript_preview || '转写已完成。';
        }
      }
      button.textContent = kind === 'embedding' ? '向量已完成' : 'ASR 已完成';
      setStatus(button.textContent, 'is-done');
    } catch (error) {
      if (statusChip) {
        statusChip.textContent = '状态：失败';
        statusChip.className = 'cs-chip is-failed';
      }
      if (previewNode && error && error.message) {
        previewNode.textContent = error.message;
      }
      button.disabled = false;
      button.textContent = originalText;
      setStatus(error && error.message ? error.message : '任务执行失败', 'is-failed');
    }
  }
  document.querySelectorAll('.js-run-job').forEach((button) => {
    button.addEventListener('click', () => {
      void runJob(button);
    });
  });
})();
</script>'''

        return HTMLResponse(
            build_page_shell(
                title='知识检索',
                hero_title='先整理材料，再开始检索和问答。',
                hero_subtitle='这里展示知识处理的进度、最近任务和可直接运行的关键步骤。',
                body=body,
                active_nav='knowledge',
                extra_script=extra_script,
            )
        )

    @app.get('/api/knowledge/overview')
    def knowledge_overview(platform: str = '', limit: int = 10) -> dict:
        recent_documents = [
            _serialize_document(document, knowledge_repo.count_chunks(document.id))
            for document in knowledge_repo.list_recent_documents(limit=limit, platform=platform)
        ]
        recent_asr_jobs = local_asr_service.list_jobs(limit=limit, platform=platform)
        recent_embedding_jobs = local_vector_service.list_jobs(limit=limit, platform=platform)
        return {
            'platform': platform,
            'summary': {
                'document_count': knowledge_repo.count_documents(platform=platform),
                'chunk_count': knowledge_repo.count_chunks(platform=platform),
                'embedding_job_count': knowledge_repo.count_embedding_jobs(platform=platform),
                'embedding_job_pending_count': knowledge_repo.count_embedding_jobs(status='queued', platform=platform),
                'audio_asset_count': media_repo.count_audio_assets(platform=platform),
                'asr_job_count': media_repo.count_asr_jobs(platform=platform),
                'asr_job_pending_count': media_repo.count_asr_jobs(status='queued', platform=platform),
            },
            'recent_documents': recent_documents,
            'recent_asr_jobs': recent_asr_jobs,
            'recent_embedding_jobs': recent_embedding_jobs,
            'limit': limit,
        }

    @app.get('/api/knowledge/search')
    def search_knowledge(q: str, limit: int = 20, platform: str = '') -> dict:
        results = search_service.search(q, limit=limit, platform=platform)
        return {'query': q, 'results': results, 'count': len(results), 'limit': limit, 'platform': platform}

    @app.get('/api/knowledge/semantic-search')
    def semantic_search_knowledge(q: str, limit: int = 10, platform: str = '') -> dict:
        results = local_vector_service.semantic_search(q, limit=limit, platform=platform)
        return {'query': q, 'results': results, 'count': len(results), 'limit': limit, 'platform': platform}

    @app.get('/api/knowledge/asr-jobs')
    def list_asr_jobs(limit: int = 20, status: str = '', platform: str = '') -> dict:
        jobs = local_asr_service.list_jobs(limit=limit, status=status, platform=platform)
        return {'jobs': jobs, 'count': len(jobs), 'limit': limit, 'status': status, 'platform': platform}

    @app.post('/api/knowledge/asr-jobs/{job_id}/run')
    def run_asr_job(job_id: int) -> dict:
        try:
            job = local_asr_service.run_job(job_id)
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {'status': 'completed', 'job': job}

    @app.get('/api/knowledge/embedding-jobs')
    def list_embedding_jobs(limit: int = 20, status: str = '', platform: str = '') -> dict:
        jobs = local_vector_service.list_jobs(limit=limit, status=status, platform=platform)
        return {'jobs': jobs, 'count': len(jobs), 'limit': limit, 'status': status, 'platform': platform}

    @app.post('/api/knowledge/embedding-jobs/{job_id}/run')
    def run_embedding_job(job_id: int) -> dict:
        try:
            job = local_vector_service.run_job(job_id)
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {'status': 'completed', 'job': job}
