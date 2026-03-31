from __future__ import annotations

import html
from uuid import uuid4

from fastapi import HTTPException
from fastapi.responses import HTMLResponse

from packages.knowledge import RagAnswerService
from services.api.config import load_config
from services.api.routes.ui_shell import build_page_shell


def _render_source_card(source: dict) -> str:
    """渲染回答来源卡片。"""
    return f'''<article class="cs-record">
<h3 class="cs-record-title">{html.escape(source.get('title', '') or '未命名内容')}</h3>
<p class="cs-meta">{html.escape(source.get('source_platform', '') or 'unknown')} · 相关度 {float(source.get('score', 0.0) or 0.0):.2f}</p>
<p class="cs-copy">{html.escape(source.get('snippet', '') or '暂无片段')}</p>
<div class="cs-actions">
<a class="cs-button-ghost" href="{html.escape(source.get('detail_url', '') or '#')}">查看内容</a>
<a class="cs-button-ghost" href="{html.escape(source.get('source_url', '') or '#')}" target="_blank" rel="noreferrer">打开原始内容</a>
</div>
</article>'''


def _render_session_card(session: dict) -> str:
    """渲染历史问答卡片。"""
    return f'''<article class="cs-record">
<h3 class="cs-record-title">{html.escape(session['query_text'])}</h3>
<p class="cs-meta">状态：{html.escape(session['status'])} · 来源 {session['source_count']} 条</p>
<p class="cs-copy">{html.escape(session['answer_text'])}</p>
</article>'''


def register_chat_routes(app, db, config=None, rag_service=None) -> None:
    runtime_config = config or load_config()
    local_rag_service = rag_service or RagAnswerService(db, config=runtime_config)

    @app.get('/chat', response_class=HTMLResponse)
    def chat_page(q: str = '', limit: int = 5, platform: str = '', request_id: str = '') -> HTMLResponse:
        active_request_id = str(request_id or '').strip() or uuid4().hex
        answer = None
        if str(q or '').strip():
            answer = local_rag_service.ask(q, limit=limit, platform=platform, request_id=active_request_id)
        sessions = local_rag_service.list_sessions(limit=8)
        answer_markup = '<div class="cs-empty">输入问题后开始问答。</div>'
        if answer is not None:
            source_cards = ''.join(_render_source_card(source) for source in answer['sources']) or '<div class="cs-empty">这次没有找到可引用的来源。</div>'
            answer_markup = f'''<section class="cs-panel">
<h2 class="cs-panel-title">本次回答</h2>
<p class="cs-panel-subtitle">先从知识库里找片段，再整理成一段带出处的回答。</p>
<div class="cs-record">
<div class="cs-answer">{html.escape(answer['answer_text'])}</div>
<div class="cs-chip-row"><span class="cs-chip is-accent">共引用 {answer['source_count']} 条内容</span><span class="cs-chip">请求 ID：{html.escape(active_request_id)}</span></div>
</div>
<div class="cs-card-list" style="margin-top:16px;">{source_cards}</div>
</section>'''
        sessions_markup = ''.join(_render_session_card(session) for session in sessions) or '<div class="cs-empty">还没有历史问答记录。</div>'
        body = f'''
<div class="cs-layout">
  <section class="cs-panel">
    <h2 class="cs-panel-title">开始提问</h2>
    <p class="cs-panel-subtitle">问答会先调用知识库检索，再给你一段带出处的回答。</p>
    <form method="get" action="/chat" class="cs-form" id="chatAskForm">
      <input type="hidden" name="request_id" value="{html.escape(active_request_id)}" />
      <div class="cs-form-grid">
        <label class="cs-field"><span class="cs-label">问题</span><input class="cs-input" id="q" name="q" value="{html.escape(q)}" placeholder="例如：这个收藏库里提到过哪些时间管理方法？" /></label>
        <label class="cs-field"><span class="cs-label">平台</span><input class="cs-input" id="platform" name="platform" value="{html.escape(platform)}" placeholder="例如 bilibili" /></label>
        <label class="cs-field"><span class="cs-label">引用条数</span><input class="cs-input" id="limit" name="limit" value="{limit}" /></label>
      </div>
      <div class="cs-actions">
        <button class="cs-button" id="chatSubmitButton" type="submit">开始提问</button>
        <a class="cs-button-ghost" href="/knowledge">返回知识检索</a>
        <a class="cs-button-ghost" href="/items" target="_blank" rel="noreferrer">查看内容库</a>
      </div>
      <p class="cs-note" id="chatAskStatus">等待提问</p>
    </form>
  </section>
  <div class="cs-split">
    <div>{answer_markup}</div>
    <section class="cs-panel">
      <h2 class="cs-panel-title">最近问答记录</h2>
      <p class="cs-panel-subtitle">这里保留最近几次提问，方便快速回看。</p>
      <div class="cs-card-list">{sessions_markup}</div>
    </section>
  </div>
</div>'''
        extra_script = '''
<script>
(function () {
  const form = document.getElementById('chatAskForm');
  const button = document.getElementById('chatSubmitButton');
  const status = document.getElementById('chatAskStatus');
  if (!form || !button || !status) {
    return;
  }
  form.addEventListener('submit', (event) => {
    const question = document.getElementById('q');
    if (!question || !question.value.trim()) {
      event.preventDefault();
      status.textContent = '请先输入问题。';
      status.className = 'cs-note';
      return;
    }
    button.disabled = true;
    button.textContent = '整理回答中...';
    status.textContent = '正在检索知识片段并整理回答，请稍候。';
    status.className = 'cs-chip is-running';
  });
})();
</script>'''
        return HTMLResponse(
            build_page_shell(
                title='问答检索',
                hero_title='把检索结果整理成可读、可追溯的回答。',
                hero_subtitle='每次提问都会保留问题、回答和来源线索，方便你继续追问或回看原始内容。',
                body=body,
                active_nav='chat',
                extra_script=extra_script,
            )
        )

    @app.get('/api/chat/sessions')
    def list_chat_sessions(limit: int = 10, status: str = '') -> dict:
        sessions = local_rag_service.list_sessions(limit=limit, status=status)
        return {'sessions': sessions, 'count': len(sessions), 'limit': limit, 'status': status}

    @app.post('/api/chat/ask')
    def ask_chat(query_text: str, limit: int = 5, platform: str = '', request_id: str = '') -> dict:
        try:
            session = local_rag_service.ask(query_text, limit=limit, platform=platform, request_id=request_id)
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {'status': 'completed', 'session': session}
