from __future__ import annotations

import html
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple
from urllib.parse import urlparse

from fastapi.responses import HTMLResponse

from packages.automation.browser_runner import BrowserProfile, CollectRequest, NullBrowserRunner
from packages.core.models import ItemInput, utc_now_iso
from packages.storage.files import FileStorage
from packages.storage.item_repository import ItemRepository

try:
    from packages.automation.local_cdp_runner import LocalCdpBrowserRunner
except Exception:  # pragma: no cover - 由其他代理补齐实现时再切到真实 runner
    LocalCdpBrowserRunner = None


def _as_bool(value: Any) -> bool:
    """把前端输入统一转成布尔值。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {'1', 'true', 'yes', 'on', 'y'}
    return False


def _safe_slug(value: str) -> str:
    """把任意文本压缩成适合做文件名的短串。"""
    value = re.sub(r'[^A-Za-z0-9._-]+', '_', value.strip() or 'snapshot')
    value = value.strip('._-')
    return value or 'snapshot'


def _now_slug() -> str:
    """生成适合文件名前缀的 UTC 时间戳。"""
    return datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')


def _pick_value(source: Any, key: str, default: Any = None) -> Any:
    """兼容 dict 和对象属性两种结果格式。"""
    if isinstance(source, dict):
        return source.get(key, default)
    return getattr(source, key, default)


def _result_mapping(result: Any) -> Dict[str, Any]:
    """把 runner 结果整理成可序列化字典。"""
    if isinstance(result, dict):
        return dict(result)

    mapping: Dict[str, Any] = {}
    if hasattr(result, 'to_dict'):
        try:
            mapping.update(result.to_dict())
        except Exception:
            pass

    raw_dict = getattr(result, '__dict__', {})
    if isinstance(raw_dict, dict):
        for key, value in raw_dict.items():
            mapping.setdefault(key, value)

    return mapping


def _normalize_artifacts(result_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """把 runner 返回的产物列表标准化成统一结构。"""
    artifacts: List[Dict[str, Any]] = []
    for artifact in result_data.get('artifacts', []) or []:
        if isinstance(artifact, dict):
            artifacts.append(
                {
                    'artifact_type': artifact.get('artifact_type', 'artifact'),
                    'path': str(artifact.get('path', '')),
                    'metadata': artifact.get('metadata', {}) or {},
                }
            )
        else:
            artifacts.append(
                {
                    'artifact_type': _pick_value(artifact, 'artifact_type', 'artifact'),
                    'path': str(_pick_value(artifact, 'path', '')),
                    'metadata': _pick_value(artifact, 'metadata', {}) or {},
                }
            )
    return artifacts


def _html_to_text(content: str) -> str:
    """做一个很轻量的 HTML 去标签，作为正文兜底。"""
    text = re.sub(r'<script[\s\S]*?</script>', ' ', content, flags=re.IGNORECASE)
    text = re.sub(r'<style[\s\S]*?</style>', ' ', text, flags=re.IGNORECASE)
    text = re.sub(r'<[^>]+>', ' ', text)
    text = html.unescape(text)
    return re.sub(r'\s+', ' ', text).strip()


def _build_runner(config):
    """优先创建本地 CDP runner，失败时回退到空实现。"""
    runner_error = ''
    if LocalCdpBrowserRunner is not None:
        attempts = [
            lambda: LocalCdpBrowserRunner(config=config),
            lambda: LocalCdpBrowserRunner(config),
            lambda: LocalCdpBrowserRunner(),
        ]
        for factory in attempts:
            try:
                return factory(), {'runner': 'local_cdp_runner', 'runner_mode': 'local_cdp_runner'}
            except Exception as exc:
                runner_error = str(exc)

    fallback = NullBrowserRunner()
    return fallback, {
        'runner': 'null_browser_runner',
        'runner_mode': 'null_browser_runner',
        'runner_error': runner_error or 'LocalCdpBrowserRunner is unavailable.',
    }


def _build_profile(config, payload: Dict[str, Any], default_name: str = 'chrome-default-clone') -> BrowserProfile:
    """把请求体整理成统一的浏览器 profile。"""
    profile_name = str(payload.get('profile_name', default_name) or default_name)
    profile_path = payload.get('profile_path') or str(config.profiles_dir / profile_name)
    browser = str(payload.get('browser', 'chrome') or 'chrome').lower()
    source_profile_path = str(payload.get('source_profile_path', '') or '')
    source_profile_name = str(payload.get('source_profile_name', 'Default') or 'Default')
    return BrowserProfile(
        profile_name=profile_name,
        profile_path=profile_path,
        headless=_as_bool(payload.get('headless', False)),
        browser=browser,
        source_profile_path=source_profile_path,
        source_profile_name=source_profile_name,
        metadata=payload.get('profile_metadata', {}),
    )


def _build_request(payload: Dict[str, Any]) -> CollectRequest:
    """把请求体整理成统一的采集请求。"""
    limit_value = payload.get('limit', 50)
    try:
        limit = int(limit_value)
    except (TypeError, ValueError):
        limit = 50
    return CollectRequest(
        platform=str(payload.get('platform', 'unknown') or 'unknown'),
        mode=str(payload.get('mode', 'manual') or 'manual'),
        target_url=str(payload.get('target_url', '') or ''),
        account_hint=str(payload.get('account_hint', '') or ''),
        limit=limit,
        browser=str(payload.get('browser', 'chrome') or 'chrome').lower(),
        headless=_as_bool(payload.get('headless', False)),
        metadata=payload.get('metadata', {}),
    )


def _extract_snapshot_fields(request: CollectRequest, result_data: Dict[str, Any]) -> Tuple[str, str, str]:
    """从 runner 结果里提炼出 item 需要的标题、链接和正文。"""
    title = str(result_data.get('title') or result_data.get('page_title') or request.target_url or request.platform)
    url = str(result_data.get('url') or result_data.get('final_url') or request.target_url)
    text = str(
        result_data.get('text')
        or result_data.get('content_text')
        or result_data.get('body_text')
        or ''
    )
    html_content = str(result_data.get('html') or result_data.get('page_html') or '')
    if not text and html_content:
        text = _html_to_text(html_content)
    return title.strip(), url.strip(), text.strip()


def _build_item_input(request: CollectRequest, profile: BrowserProfile, result_data: Dict[str, Any]) -> ItemInput:
    """把浏览器快照结果转成现有 item 记录。"""
    title, url, text = _extract_snapshot_fields(request, result_data)
    summary = str(result_data.get('summary') or text[:240] or title[:240])
    tags = ['browser_snapshot']
    if request.platform and request.platform not in tags:
        tags.append(request.platform)
    if request.mode and request.mode not in tags:
        tags.append(request.mode)

    return ItemInput(
        source_type='browser_snapshot',
        source_platform=request.platform or 'browser',
        url=url or request.target_url,
        title=title or url or request.target_url,
        author=str(result_data.get('author') or ''),
        saved_at=utc_now_iso(),
        published_at=str(result_data.get('published_at') or ''),
        content_text=text,
        summary=summary,
        tags=tags,
        category_primary='自动采集',
        category_secondary=request.platform or '',
        scenes=['browser_snapshot', request.platform or 'browser', profile.profile_name],
        raw_payload={
            'request': request.to_dict() if hasattr(request, 'to_dict') else request.__dict__,
            'profile': profile.to_dict() if hasattr(profile, 'to_dict') else profile.__dict__,
            'result': result_data,
        },
    )



def _chrome_user_data_root(browser: str = 'chrome') -> Path:
    local_root = Path.home() / 'AppData' / 'Local'
    if browser == 'edge':
        return local_root / 'Microsoft' / 'Edge' / 'User Data'
    return local_root / 'Google' / 'Chrome' / 'User Data'


def _discover_source_profiles(browser: str = 'chrome') -> Dict[str, Any]:
    user_data_root = _chrome_user_data_root(browser)
    profiles: List[Dict[str, Any]] = []
    if user_data_root.exists():
        for child in sorted(user_data_root.iterdir(), key=lambda item: item.name.lower()):
            if not child.is_dir():
                continue
            if child.name == 'Default' or child.name.startswith('Profile '):
                profiles.append(
                    {
                        'profile_name': child.name,
                        'profile_path': str(child),
                        'has_preferences': (child / 'Preferences').exists(),
                        'has_history': (child / 'History').exists(),
                        'has_bookmarks': (child / 'Bookmarks').exists(),
                    }
                )
    return {
        'browser': browser,
        'user_data_root': str(user_data_root),
        'exists': user_data_root.exists(),
        'profiles': profiles,
    }
def _save_collect_artifacts(config, file_storage: FileStorage, base_name: str, result_data: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Path]:
    """把采集结果落成原始文件和处理后文件。"""
    artifacts: List[Dict[str, Any]] = []

    result_json = json.dumps(result_data, ensure_ascii=False, indent=2)
    raw_result_path = file_storage.save_text('automation', f'{base_name}-result.json', result_json)
    artifacts.append({'artifact_type': 'collect_result_json', 'path': str(raw_result_path), 'metadata': {'layer': 'raw'}})

    html_content = str(result_data.get('html') or result_data.get('page_html') or '')
    if html_content:
        raw_html_path = file_storage.save_text('automation', f'{base_name}.html', html_content)
        artifacts.append({'artifact_type': 'collect_html', 'path': str(raw_html_path), 'metadata': {'layer': 'raw'}})

    text_content = str(result_data.get('text') or result_data.get('content_text') or '')
    if text_content:
        raw_text_path = file_storage.save_text('automation', f'{base_name}.txt', text_content)
        artifacts.append({'artifact_type': 'collect_text', 'path': str(raw_text_path), 'metadata': {'layer': 'raw'}})

    processed_dir = config.processed_dir / 'automation'
    processed_dir.mkdir(parents=True, exist_ok=True)
    processed_path = processed_dir / f'{_now_slug()}_{base_name}.json'
    processed_manifest = {
        'collected_at': utc_now_iso(),
        'title': result_data.get('title', ''),
        'url': result_data.get('url', ''),
        'status': result_data.get('status', 'unknown'),
        'artifacts': artifacts,
        'result': result_data,
    }
    processed_path.write_text(json.dumps(processed_manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    artifacts.append({'artifact_type': 'collect_manifest', 'path': str(processed_path), 'metadata': {'layer': 'processed'}})

    return artifacts, processed_path


def _build_page(health: Dict[str, Any]) -> str:
    """生成自动采集入口页。"""
    health_json = html.escape(json.dumps(health, ensure_ascii=False, indent=2))
    profile_path = ''
    if health.get('profiles_dir'):
        profile_path = str(Path(health['profiles_dir']) / 'chrome-default-clone')
    source_profile_path = str(health.get('default_source_profile_path', ''))
    source_profile_name = str(health.get('default_source_profile_name', 'Default'))
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>自动采集与浏览器快照</title>
  <style>
    body {{
      margin: 0;
      font-family: "Segoe UI", "Microsoft YaHei", sans-serif;
      background: linear-gradient(180deg, #f8fafc 0%, #eef2ff 100%);
      color: #0f172a;
    }}
    .shell {{
      max-width: 1120px;
      margin: 0 auto;
      padding: 32px 20px 56px;
    }}
    .hero {{
      background: rgba(255,255,255,.9);
      border: 1px solid rgba(148,163,184,.25);
      border-radius: 24px;
      padding: 24px;
      box-shadow: 0 18px 50px rgba(15,23,42,.08);
    }}
    .grid {{
      display: grid;
      grid-template-columns: 1.2fr .8fr;
      gap: 18px;
      margin-top: 18px;
    }}
    .card {{
      background: rgba(255,255,255,.92);
      border: 1px solid rgba(148,163,184,.25);
      border-radius: 20px;
      padding: 20px;
    }}
    .field {{
      display: grid;
      gap: 6px;
      margin-bottom: 14px;
    }}
    input, select, textarea {{
      width: 100%;
      box-sizing: border-box;
      border: 1px solid #cbd5e1;
      border-radius: 12px;
      padding: 10px 12px;
      font: inherit;
      background: #fff;
    }}
    textarea {{ min-height: 110px; resize: vertical; }}
    .row {{
      display: grid;
      gap: 12px;
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }}
    .actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 8px;
    }}
    button {{
      border: 0;
      border-radius: 999px;
      padding: 10px 16px;
      background: #2563eb;
      color: #fff;
      font: inherit;
      cursor: pointer;
    }}
    button.secondary {{
      background: #0f172a;
    }}
    button.ghost {{
      background: #e2e8f0;
      color: #0f172a;
    }}
    pre {{
      white-space: pre-wrap;
      word-break: break-word;
      background: #0f172a;
      color: #e2e8f0;
      border-radius: 16px;
      padding: 16px;
      overflow: auto;
      min-height: 180px;
    }}
    .muted {{ color: #64748b; }}
    .pills {{ display: flex; gap: 10px; flex-wrap: wrap; margin-top: 10px; }}
    .pill {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 7px 12px;
      border-radius: 999px;
      background: #dbeafe;
      color: #1d4ed8;
      font-size: 13px;
    }}
  </style>
</head>
<body>
  <div class="shell">
    <div class="hero">
      <div class="muted"><a href="/">返回首页</a> / 自动采集</div>
      <h1 style="margin: 10px 0 6px;">本地 CDP 浏览器快照入口</h1>
      <p class="muted" style="margin: 0;">这里把浏览器 profile 初始化、页面采集和内容入库放在同一个页面里，方便直接验证本机采集链路。</p>
      <div class="pills">
        <span class="pill">runner: {html.escape(str(health.get('runner', 'unknown')))}</span>
        <span class="pill">profiles: {html.escape(str(health.get('profiles_dir', '')))}</span>
        <span class="pill">status: {html.escape(str(health.get('status', 'unknown')))}</span>
      </div>
    </div>

    <div class="grid">
      <div class="card">
        <h2 style="margin-top: 0;">采集设置</h2>
        <div class="field">
          <label for="platform">平台</label>
          <select id="platform">
            <option value="bilibili">B 站</option>
            <option value="xiaohongshu">小红书</option>
            <option value="douyin">抖音</option>
            <option value="custom">自定义</option>
          </select>
        </div>
        <div class="field">
          <label for="targetUrl">目标地址</label>
          <input id="targetUrl" value="https://www.bilibili.com/" />
        </div>
        <div class="row">
          <div class="field">
            <label for="profileName">Profile 名称</label>
            <input id="profileName" value="chrome-default-clone" />
          </div>
          <div class="field">
            <label for="profilePath">Profile 路径</label>
            <input id="profilePath" value="{html.escape(profile_path)}" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label for="sourceProfileName">源 Profile 名称</label>
            <input id="sourceProfileName" value="{html.escape(source_profile_name)}" />
          </div>
          <div class="field">
            <label for="sourceProfilePath">源 Profile 路径</label>
            <input id="sourceProfilePath" value="{html.escape(source_profile_path)}" placeholder="例如 C:/Users/.../Chrome/User Data/Profile 1" />
          </div>
        </div>
        <p class="muted" style="margin-top:-6px;">如果你实际登录 B 站的是 <code>Profile 1</code> 或其他 profile，请在这里明确填写，不要默认用 <code>Default</code>。</p>
        <div class="row">
          <div class="field">
            <label for="mode">采集模式</label>
            <input id="mode" value="manual" />
          </div>
          <div class="field">
            <label for="limit">数量限制</label>
            <input id="limit" type="number" value="50" min="1" />
          </div>
        </div>
        <div class="field">
          <label for="accountHint">账号提示</label>
          <input id="accountHint" placeholder="可选" />
        </div>
        <div class="field">
          <label for="profileMetadata">Profile 附加信息 JSON</label>
          <textarea id="profileMetadata">{{"source_profile":"Chrome Default","replace_existing":false}}</textarea>
        </div>
        <div class="field">
          <label><input id="headless" type="checkbox" /> 无头模式</label>
        </div>
        <div class="actions">
          <button type="button" onclick="cloneDefaultProfile(false)">初始化/复用 Profile</button>
          <button type="button" class="ghost" onclick="cloneDefaultProfile(true)">强制重新克隆 Profile</button>
          <button type="button" class="secondary" onclick="runCollect()">开始采集并入库</button>
        </div>
        <div class="actions">
          <button type="button" class="ghost" onclick="preset('bilibili', 'https://www.bilibili.com/')">B 站主页</button>
          <button type="button" class="ghost" onclick="preset('xiaohongshu', 'https://www.xiaohongshu.com/')">小红书主页</button>
          <button type="button" class="ghost" onclick="preset('douyin', 'https://www.douyin.com/')">抖音主页</button>
        </div>
      </div>

      <div class="card">
        <h2 style="margin-top: 0;">可用源 Profiles</h2>
        <p class="muted">点击扫描本机 Chrome User Data，列出 Default / Profile * 目录，并可一键回填到上面的源 Profile 字段。</p>
        <div class="actions">
          <button type="button" class="ghost" onclick="discoverProfiles()">扫描本机 Chrome Profiles</button>
        </div>
        <pre id="profileDiscovery">等待扫描...</pre>
      </div>

      <div class="card">
        <h2 style="margin-top: 0;">运行状态</h2>
        <p class="muted">最近一次返回结果会显示在这里，方便直接判断 profile、runner 和入库有没有成功。</p>
        <pre id="output">{health_json}</pre>
      </div>
    </div>
  </div>

  <script>
    function setOutput(value) {{
      document.getElementById('output').textContent = typeof value === 'string' ? value : JSON.stringify(value, null, 2);
    }}

    function getProfileMetadata() {{
      const raw = document.getElementById('profileMetadata').value.trim();
      if (!raw) {{
        return {{}};
      }}
      try {{
        return JSON.parse(raw);
      }} catch (error) {{
        return {{ parse_error: String(error), raw }};
      }}
    }}

    function buildPayload() {{
      return {{
        platform: document.getElementById('platform').value,
        target_url: document.getElementById('targetUrl').value,
        profile_name: document.getElementById('profileName').value,
        profile_path: document.getElementById('profilePath').value,
        source_profile_name: document.getElementById('sourceProfileName').value,
        source_profile_path: document.getElementById('sourceProfilePath').value,
        profile_metadata: getProfileMetadata(),
        headless: document.getElementById('headless').checked,
        mode: document.getElementById('mode').value,
        account_hint: document.getElementById('accountHint').value,
        limit: Number(document.getElementById('limit').value || 50),
      }};
    }}

    function preset(platform, url) {{
      document.getElementById('platform').value = platform;
      document.getElementById('targetUrl').value = url;
    }}

    function chooseSourceProfile(profile) {{
      document.getElementById('sourceProfileName').value = profile.profile_name;
      document.getElementById('sourceProfilePath').value = profile.profile_path;
      setOutput({{
        selected_profile_name: profile.profile_name,
        selected_profile_path: profile.profile_path,
      }});
    }}

    async function discoverProfiles() {{
      const response = await fetch('/api/automation/profiles/discover?browser=chrome');
      const data = await response.json();
      const box = document.getElementById('profileDiscovery');
      if (!data.profiles || data.profiles.length === 0) {{
        box.textContent = JSON.stringify(data, null, 2);
        return;
      }}
      const lines = data.profiles.map(function(profile, index) {{
        return (index + 1) + '. ' + profile.profile_name + ' | ' + profile.profile_path;
      }});
      box.textContent = lines.join('\\n');
      chooseSourceProfile(data.profiles[0]);
    }}

    async function cloneDefaultProfile(replaceExisting) {{
      const payload = buildPayload();
      payload.replace_existing = !!replaceExisting;
      const response = await fetch('/api/automation/profiles/clone-default', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify(payload),
      }});
      setOutput(await response.json());
    }}

    async function runCollect() {{
      const response = await fetch('/api/automation/collect', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify(buildPayload()),
      }});
      setOutput(await response.json());
    }}
  </script>
</body>
</html>"""


def register_automation_routes(app, config, db) -> None:
    runner, runner_info = _build_runner(config)
    item_repo = ItemRepository(db)
    file_storage = FileStorage(config)

    @app.get('/api/automation/health')
    def automation_health() -> dict:
        health = runner.healthcheck()
        default_profile_name = 'chrome-default-clone'
        default_profile_path = config.profiles_dir / default_profile_name
        health.update(
            {
                'profiles_dir': str(config.profiles_dir),
                'raw_dir': str(config.raw_dir),
                'processed_dir': str(config.processed_dir),
                'default_profile_name': default_profile_name,
                'default_profile_path': str(default_profile_path),
                'default_profile_exists': default_profile_path.exists(),
            }
        )
        health.update(runner_info)
        return health

    @app.get('/api/automation/profiles/discover')
    def discover_source_profiles(browser: str = 'chrome') -> dict:
        return _discover_source_profiles(browser=browser)

    @app.post('/api/automation/profiles/clone-default')
    def clone_default_profile(payload: dict) -> dict:
        profile = _build_profile(config, payload, default_name='chrome-default-clone')
        profile.metadata = {
            **(payload.get('profile_metadata', {}) or {}),
            'source_profile': payload.get('source_profile', 'Chrome Default'),
            'source_profile_name': payload.get('source_profile_name', 'Default'),
            'replace_existing': _as_bool(payload.get('replace_existing', False)),
            'profile_kind': 'default_clone',
        }
        result = runner.ensure_profile(profile)
        return {
            'status': result.get('status', 'unknown') if isinstance(result, dict) else 'unknown',
            'profile': profile.to_dict() if hasattr(profile, 'to_dict') else profile.__dict__,
            'result': result,
        }

    @app.post('/api/automation/collect')
    def automation_collect(payload: dict) -> dict:
        profile = _build_profile(config, payload)
        request = _build_request(payload)

        profile_result = runner.ensure_profile(profile)
        collect_result = runner.collect(request, profile)
        collect_data = _result_mapping(collect_result)
        collect_data.setdefault('status', 'unknown')
        collect_data.setdefault('logs', [])

        response: Dict[str, Any] = {
            'profile': profile.to_dict() if hasattr(profile, 'to_dict') else profile.__dict__,
            'profile_result': profile_result,
            'collect': collect_data,
            'status': collect_data.get('status', 'unknown'),
            'item_count': int(collect_data.get('item_count', 0) or 0),
            'artifacts': _normalize_artifacts(collect_data),
            'logs': collect_data.get('logs', []),
            'error': collect_data.get('error', ''),
            'item_id': None,
            'item': None,
            'title': '',
            'url': '',
        }

        if collect_data.get('status') in {'success', 'ok', 'completed'}:
            title, url, text = _extract_snapshot_fields(request, collect_data)
            base_name = _safe_slug(
                f"{request.platform}-{urlparse(url or request.target_url).netloc or request.platform}-{profile.profile_name}"
            )
            saved_artifacts, processed_path = _save_collect_artifacts(config, file_storage, base_name, collect_data)
            item_input = _build_item_input(request, profile, collect_data)
            if text:
                item_input.content_text = text
            created_item = item_repo.create_item(item_input)
            response.update(
                {
                    'status': 'success',
                    'item_count': 1,
                    'item_id': created_item.id,
                    'item': created_item.to_dict(),
                    'title': title,
                    'url': url,
                    'artifacts': response['artifacts'] + saved_artifacts,
                    'processed_path': str(processed_path),
                }
            )

        return response

    @app.get('/automation', response_class=HTMLResponse)
    def automation_page() -> HTMLResponse:
        return HTMLResponse(_build_page(automation_health()))












