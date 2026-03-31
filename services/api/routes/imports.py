from __future__ import annotations

import html
from pathlib import Path

from fastapi.responses import HTMLResponse

from packages.core.importers import import_chrome_bookmarks, import_json_items
from packages.storage.files import FileStorage
from packages.storage.import_repository import ImportRepository
from packages.storage.item_repository import ItemRepository


def _run_import(job_type: str, source_name: str, content: str, config, import_repo, item_repo, file_storage):
    raw_path = file_storage.save_text(subdir='imports', filename=source_name, content=content)
    job_id = import_repo.create_job(job_type=job_type, source_name=source_name, source_path=str(raw_path))
    try:
        if job_type == 'chrome_bookmarks':
            items = import_chrome_bookmarks(content)
        elif job_type == 'json_import':
            items = import_json_items(content)
        else:
            raise ValueError(f'unsupported_job_type: {job_type}')
        created = item_repo.create_items(items, import_job_id=job_id)
        import_repo.mark_job_completed(job_id=job_id, item_count=len(created))
        return {
            'job_id': job_id,
            'items_created': len(created),
            'status': 'completed',
            'recent_items': [
                {'id': item.id, 'title': item.title, 'source_platform': item.source_platform}
                for item in created[:5]
            ],
        }
    except Exception as exc:
        import_repo.mark_job_failed(job_id=job_id, error_message=str(exc))
        return {'job_id': job_id, 'items_created': 0, 'status': 'failed', 'error': str(exc), 'recent_items': []}


def _imports_page(jobs, latest_job, latest_items) -> HTMLResponse:
    rows = []
    for job in jobs:
        action = ''
        if job.status == 'failed':
            action = f'<button onclick="retryImport({job.id})">重试</button>'
        error_block = f'<pre>{html.escape(job.error_message)}</pre>' if job.error_message else ''
        rows.append(
            f"""<div class=\"card\">
<h2>{html.escape(job.source_name)}</h2>
<p class=\"muted\">#{job.id} | {html.escape(job.job_type)} | {html.escape(job.status)}</p>
<p>items: {job.item_count}</p>
<p><code>{html.escape(job.source_path)}</code></p>
{error_block}
{action}
</div>"""
        )

    latest_summary = '<p class="muted">暂无成功导入记录。</p>'
    if latest_job:
        item_links = ''.join(
            f'<li><a href="/items/{item.id}">{html.escape(item.title)}</a> <span class="muted">({html.escape(item.source_platform)})</span></li>'
            for item in latest_items
        ) or '<li class="muted">本次导入没有生成可展示内容。</li>'
        latest_summary = f"""
<div class=\"card\">
  <h2>最近一次成功导入</h2>
  <p><strong>{html.escape(latest_job.source_name)}</strong> | {html.escape(latest_job.job_type)} | items={latest_job.item_count}</p>
  <p class=\"muted\">job #{latest_job.id} | {html.escape(latest_job.updated_at)}</p>
  <ul>{item_links}</ul>
</div>
"""

    template = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>导入页面</title>
  <style>
    body { font-family: "Segoe UI", sans-serif; margin: 32px; line-height: 1.5; color: #1f2937; max-width: 1000px; }
    a { color: #2563eb; text-decoration: none; }
    .card { border: 1px solid #d1d5db; border-radius: 8px; padding: 16px; margin-bottom: 16px; }
    .muted { color: #6b7280; }
    textarea, select, input { width: 100%; box-sizing: border-box; margin-top: 6px; margin-bottom: 12px; padding: 8px; }
    button { padding: 8px 14px; border: 0; border-radius: 6px; background: #111827; color: white; cursor: pointer; margin-right: 8px; }
    pre { background: #f3f4f6; padding: 12px; border-radius: 8px; overflow-x: auto; white-space: pre-wrap; }
  </style>
</head>
<body>
<h1>导入页面</h1>
<p><a href="/">返回首页</a> | <a href="/items">内容列表</a></p>
__LATEST__
<div class="card">
  <h2>真实文件导入</h2>
  <p class="muted">选择本地 JSON 或 Chrome / Edge Bookmarks 文件，浏览器会读取文件内容并提交到现有 API。</p>
  <label for="fileInput">选择文件</label>
  <input id="fileInput" type="file" onchange="loadFile()" />
</div>
<div class="card">
  <h2>粘贴或确认导入内容</h2>
  <p class="muted">当前支持 JSON 导入，或粘贴 Chrome / Edge 的 Bookmarks 文件内容。</p>
  <label for="sourceType">导入类型</label>
  <select id="sourceType" onchange="setDefaultName()">
    <option value="json">JSON items</option>
    <option value="chrome-bookmarks">Chrome / Edge Bookmarks</option>
  </select>
  <label for="sourceName">来源名</label>
  <input id="sourceName" value="manual-import.json" />
  <label for="content">内容</label>
  <textarea id="content" rows="14">{"items":[{"title":"AI Agent 学习笔记","url":"https://example.com/ai","content_text":"关于 AI agent 和自动化运维的内容"}]}</textarea>
  <button onclick="submitImport()">提交导入</button>
  <button onclick="location.reload()">刷新任务列表</button>
  <pre id="result">等待导入...</pre>
</div>
<div class="card">
  <h2>导入任务</h2>
  __ROWS__
</div>
<script>
function setDefaultName() {
  const type = document.getElementById('sourceType').value;
  const input = document.getElementById('sourceName');
  if (!input.value || input.value === 'manual-import.json' || input.value === 'Bookmarks') {
    input.value = type === 'json' ? 'manual-import.json' : 'Bookmarks';
  }
}
async function loadFile() {
  const file = document.getElementById('fileInput').files[0];
  if (!file) return;
  const text = await file.text();
  document.getElementById('content').value = text;
  document.getElementById('sourceName').value = file.name;
  const lowered = file.name.toLowerCase();
  document.getElementById('sourceType').value = lowered.endsWith('.json') && lowered !== 'bookmarks' ? 'json' : 'chrome-bookmarks';
}
async function submitImport() {
  const type = document.getElementById('sourceType').value;
  const sourceName = document.getElementById('sourceName').value;
  const content = document.getElementById('content').value;
  const endpoint = type === 'json' ? '/api/imports/json' : '/api/imports/chrome-bookmarks';
  const resultEl = document.getElementById('result');
  resultEl.textContent = '提交中...';
  try {
    const response = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source_name: sourceName, content })
    });
    const data = await response.json();
    resultEl.textContent = JSON.stringify(data, null, 2);
    setTimeout(() => location.reload(), 1200);
  } catch (error) {
    resultEl.textContent = String(error);
  }
}
async function retryImport(jobId) {
  const resultEl = document.getElementById('result');
  resultEl.textContent = '重试中...';
  try {
    const response = await fetch('/api/imports/' + jobId + '/retry', { method: 'POST' });
    const data = await response.json();
    resultEl.textContent = JSON.stringify(data, null, 2);
    setTimeout(() => location.reload(), 1200);
  } catch (error) {
    resultEl.textContent = String(error);
  }
}
</script>
</body>
</html>"""
    rows_html = ''.join(rows) if rows else '<p class="muted">暂无导入任务。</p>'
    html_doc = template.replace('__ROWS__', rows_html).replace('__LATEST__', latest_summary)
    return HTMLResponse(html_doc)


def register_import_routes(app, config, db) -> None:
    file_storage = FileStorage(config)
    import_repo = ImportRepository(db)
    item_repo = ItemRepository(db)

    @app.get('/imports', response_class=HTMLResponse)
    def imports_page() -> HTMLResponse:
        latest_job = import_repo.latest_completed_job()
        latest_items = item_repo.list_recent_items_for_job(latest_job.id, limit=5) if latest_job else []
        return _imports_page(import_repo.list_jobs(), latest_job, latest_items)

    @app.get('/api/imports')
    def list_import_jobs() -> dict:
        jobs = [job.to_dict() for job in import_repo.list_jobs()]
        latest_job = import_repo.latest_completed_job()
        latest_items = []
        if latest_job:
            latest_items = [item.to_dict() for item in item_repo.list_recent_items_for_job(latest_job.id, limit=5)]
        return {'jobs': jobs, 'latest_job': latest_job.to_dict() if latest_job else None, 'latest_items': latest_items}

    @app.post('/api/imports/{job_id}/retry')
    def retry_import_job(job_id: int) -> dict:
        job = import_repo.get_job(job_id)
        if job is None:
            return {'error': 'job_not_found', 'job_id': job_id}
        source_path = Path(job.source_path)
        if not source_path.exists():
            return {'error': 'source_file_not_found', 'job_id': job_id, 'source_path': job.source_path}
        content = source_path.read_text(encoding='utf-8')
        normalized_type = 'chrome_bookmarks' if job.job_type == 'chrome_bookmarks' else 'json_import'
        return _run_import(normalized_type, f'retry-{job.source_name}', content, config, import_repo, item_repo, file_storage)

    @app.post('/api/imports/chrome-bookmarks')
    def import_chrome_bookmarks_route(payload: dict) -> dict:
        source_name = payload.get('source_name', 'chrome-bookmarks.json')
        return _run_import('chrome_bookmarks', source_name, payload['content'], config, import_repo, item_repo, file_storage)

    @app.post('/api/imports/json')
    def import_json_route(payload: dict) -> dict:
        source_name = payload.get('source_name', 'import.json')
        return _run_import('json_import', source_name, payload['content'], config, import_repo, item_repo, file_storage)
