"""B 站向导页面模板。"""

from __future__ import annotations

def render_bilibili_wizard_page() -> str:
    """输出 B 站单页向导 HTML。"""
    return """<!doctype html>
<html lang=\"zh-CN\">
<head>
  <meta charset=\"utf-8\">
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">
  <title>B 站连接器</title>
  <style>
    :root {
      --bg: #eef4ff;
      --card: rgba(255,255,255,.94);
      --border: rgba(148,163,184,.24);
      --text: #0f172a;
      --muted: #64748b;
      --brand: #2563eb;
      --brand-dark: #0f172a;
      --success: #15803d;
      --danger: #b91c1c;
      --pending: #d97706;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: \"Segoe UI\", \"Microsoft YaHei\", sans-serif;
      background: radial-gradient(circle at top, #f8fbff 0%, var(--bg) 48%, #e2ebff 100%);
      color: var(--text);
    }
    .shell { max-width: 1180px; margin: 0 auto; padding: 28px 18px 56px; }
    .hero, .step, .panel, details {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 22px;
      box-shadow: 0 18px 40px rgba(15,23,42,.08);
    }
    .hero { padding: 24px; }
    .hero h1 { margin: 10px 0 8px; font-size: 32px; }
    .hero p { margin: 0; color: var(--muted); }
    .step-list { display: grid; gap: 16px; margin-top: 20px; }
    .step { padding: 18px; opacity: .56; transition: opacity .2s ease, transform .2s ease, border-color .2s ease; }
    .step.active, .step.done, .step.error { opacity: 1; }
    .step.active { border-color: rgba(37,99,235,.45); transform: translateY(-1px); }
    .step.done { border-color: rgba(21,128,61,.34); }
    .step.error { border-color: rgba(185,28,28,.34); }
    .step-head { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; }
    .step-index { width: 38px; height: 38px; border-radius: 999px; background: #dbeafe; color: var(--brand); display: inline-grid; place-items: center; font-weight: 700; }
    .step.done .step-index { background: #dcfce7; color: var(--success); }
    .step.error .step-index { background: #fee2e2; color: var(--danger); }
    .step-title { margin: 0; font-size: 22px; }
    .step-desc, .muted { color: var(--muted); }
    .status-pill {
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 13px;
      background: #e2e8f0;
      color: var(--text);
      white-space: nowrap;
    }
    .status-pill.pending { background: #ffedd5; color: var(--pending); }
    .status-pill.active { background: #dbeafe; color: var(--brand); }
    .status-pill.done { background: #dcfce7; color: var(--success); }
    .status-pill.error { background: #fee2e2; color: var(--danger); }
    .step-body { margin-top: 16px; display: grid; gap: 14px; }
    .button-row { display: flex; flex-wrap: wrap; gap: 10px; }
    button {
      border: 0;
      border-radius: 999px;
      padding: 11px 18px;
      font: inherit;
      cursor: pointer;
      color: white;
      background: var(--brand);
    }
    button.secondary { background: var(--brand-dark); }
    button.ghost { background: #e2e8f0; color: var(--text); }
    button:disabled { opacity: .55; cursor: not-allowed; }
    button.is-busy { cursor: progress; }
    .grid-2 { display: grid; grid-template-columns: 1.05fr .95fr; gap: 16px; }
    .field { display: grid; gap: 6px; }
    input, textarea {
      width: 100%;
      border: 1px solid #cbd5e1;
      border-radius: 14px;
      padding: 11px 12px;
      font: inherit;
      background: white;
    }
    textarea { min-height: 96px; resize: vertical; }
    .qr-wrap { display: grid; justify-items: start; gap: 10px; }
    .qr-image {
      width: 240px;
      height: 240px;
      border-radius: 18px;
      border: 1px solid #dbe3ef;
      background: #f8fafc;
      display: grid;
      place-items: center;
      overflow: hidden;
      padding: 8px;
    }
    .qr-image svg { width: 100%; height: 100%; }
    .panel { padding: 16px; }
    .panel h3 { margin: 0 0 10px; font-size: 18px; }
    .cards { display: grid; gap: 12px; }
    .collection-card, .video-card, .summary-card {
      border: 1px solid #dbe3ef;
      border-radius: 16px;
      padding: 14px;
      background: #f8fafc;
    }
    .collection-card.selected { border-color: rgba(37,99,235,.42); background: #eff6ff; }
    .collection-card h4, .video-card h4 { margin: 0 0 6px; font-size: 17px; }
    .summary-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
    .summary-card strong { display: block; font-size: 24px; margin-top: 6px; }
    .notice {
      margin-top: 16px;
      padding: 14px 16px;
      border-radius: 16px;
      border: 1px solid #dbeafe;
      background: rgba(239,246,255,.9);
      display: none;
    }
    .notice.show { display: block; }
    .notice.success { border-color: rgba(21,128,61,.28); background: rgba(220,252,231,.92); }
    .notice.error { border-color: rgba(185,28,28,.28); background: rgba(254,226,226,.94); }
    details { margin-top: 18px; padding: 16px 18px; }
    summary { cursor: pointer; font-weight: 600; }
    pre { margin: 12px 0 0; background: #0f172a; color: #e2e8f0; padding: 16px; border-radius: 16px; white-space: pre-wrap; word-break: break-word; min-height: 160px; }
    a { color: var(--brand); text-decoration: none; }
    @media (max-width: 900px) {
      .grid-2, .summary-grid { grid-template-columns: 1fr; }
    }
  </style>
  <style>
    :root {
      --bg: #f5efe6;
      --card: rgba(255, 251, 245, .96);
      --border: rgba(92, 68, 40, .14);
      --text: #22170f;
      --muted: #6f5c49;
      --brand: #7a5a2a;
      --brand-dark: #4c3720;
      --success: #246a3b;
      --danger: #b42318;
      --pending: #a25e00;
    }
    body {
      background:
        radial-gradient(circle at top left, rgba(255,255,255,.92) 0%, transparent 28%),
        radial-gradient(circle at top right, rgba(255,248,235,.85) 0%, transparent 30%),
        linear-gradient(180deg, #fcfaf6 0%, var(--bg) 44%, #ece0cf 100%);
      font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
      color: var(--text);
      line-height: 1.65;
    }
    .shell { max-width: 1240px; padding: 24px 18px 60px; }
    .topbar, .hero, .step, .panel, details {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 24px;
      box-shadow: 0 24px 58px rgba(58, 41, 24, .12);
      backdrop-filter: blur(10px);
    }
    .topbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 16px 20px;
      margin-bottom: 16px;
    }
    .brand {
      display: grid;
      gap: 2px;
    }
    .brand strong {
      font-size: 18px;
      letter-spacing: .08em;
      font-family: "Songti SC", "STSong", "SimSun", serif;
    }
    .brand span { font-size: 13px; color: var(--muted); }
    .portal-nav {
      display: flex;
      flex-wrap: wrap;
      justify-content: flex-end;
      gap: 8px;
    }
    .portal-nav a {
      display: inline-flex;
      align-items: center;
      padding: 8px 12px;
      border-radius: 999px;
      border: 1px solid transparent;
      background: rgba(255,255,255,.72);
      color: var(--muted);
      text-decoration: none;
      transition: transform .18s ease, border-color .18s ease, color .18s ease, background .18s ease;
    }
    .portal-nav a.active {
      background: rgba(122, 90, 42, .10);
      border-color: rgba(122, 90, 42, .18);
      color: var(--brand-dark);
    }
    .portal-nav a:hover {
      transform: translateY(-1px);
      color: var(--text);
      border-color: rgba(92,68,40,.22);
    }
    .hero {
      padding: 24px;
      overflow: hidden;
    }
    .hero-grid {
      display: grid;
      grid-template-columns: minmax(0, 1.25fr) minmax(320px, .75fr);
      gap: 18px;
      align-items: stretch;
    }
    .eyebrow {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 7px 12px;
      border-radius: 999px;
      border: 1px solid rgba(122, 90, 42, .18);
      background: rgba(122, 90, 42, .10);
      color: var(--brand-dark);
      font-size: 13px;
      letter-spacing: .08em;
      text-transform: uppercase;
    }
    .hero h1 {
      margin: 14px 0 10px;
      font-size: clamp(32px, 4vw, 44px);
      line-height: 1.15;
      font-family: "Songti SC", "STSong", "SimSun", serif;
      letter-spacing: .02em;
    }
    .hero p {
      margin: 0;
      max-width: 64ch;
      color: var(--muted);
      font-size: 16px;
    }
    .hero-highlights {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 18px;
    }
    .hero-highlight {
      padding: 9px 12px;
      border-radius: 999px;
      background: rgba(255,255,255,.72);
      border: 1px solid rgba(92, 68, 40, .12);
      color: var(--muted);
      font-size: 13px;
    }
    .hero-panel {
      display: grid;
      gap: 12px;
      align-content: start;
      padding: 16px;
      border-radius: 18px;
      background: linear-gradient(180deg, rgba(255,255,255,.78), rgba(255,250,243,.96));
      border: 1px solid rgba(92, 68, 40, .10);
    }
    .hero-panel .label {
      font-size: 13px;
      letter-spacing: .08em;
      text-transform: uppercase;
      color: var(--muted);
    }
    .step-list { display: grid; gap: 16px; margin-top: 20px; }
    .step {
      padding: 20px;
      position: relative;
      overflow: hidden;
      transition: transform .2s ease, border-color .2s ease, box-shadow .2s ease;
    }
    .step::before {
      content: "";
      position: absolute;
      inset: 0 auto 0 0;
      width: 5px;
      background: linear-gradient(180deg, rgba(122, 90, 42, .90), rgba(164, 106, 29, .18));
    }
    .step.active { border-color: rgba(122, 90, 42, .28); transform: translateY(-1px); }
    .step.done { border-color: rgba(36, 106, 59, .22); }
    .step.error { border-color: rgba(180, 35, 24, .24); }
    .step-head { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; }
    .step-index {
      width: 40px;
      height: 40px;
      border-radius: 999px;
      background: rgba(122, 90, 42, .12);
      color: var(--brand-dark);
      display: inline-grid;
      place-items: center;
      font-weight: 700;
    }
    .step.done .step-index { background: rgba(36, 106, 59, .12); color: var(--success); }
    .step.error .step-index { background: rgba(180, 35, 24, .12); color: var(--danger); }
    .step-title { margin: 0; font-size: 22px; font-family: "Songti SC", "STSong", "SimSun", serif; }
    .step-desc, .muted { color: var(--muted); }
    .status-pill {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-width: 92px;
      padding: 7px 12px;
      border-radius: 999px;
      font-size: 13px;
      background: rgba(92, 68, 40, .08);
      color: var(--text);
      white-space: nowrap;
    }
    .status-pill.pending { background: rgba(162, 94, 0, .12); color: var(--pending); }
    .status-pill.active { background: rgba(122, 90, 42, .12); color: var(--brand-dark); }
    .status-pill.done { background: rgba(36, 106, 59, .12); color: var(--success); }
    .status-pill.error { background: rgba(180, 35, 24, .12); color: var(--danger); }
    .step-body { margin-top: 16px; display: grid; gap: 14px; }
    .button-row { display: flex; flex-wrap: wrap; gap: 10px; }
    button {
      border: 0;
      border-radius: 999px;
      padding: 11px 18px;
      font: inherit;
      cursor: pointer;
      color: white;
      background: linear-gradient(180deg, var(--brand), var(--brand-dark));
      box-shadow: 0 12px 24px rgba(122, 90, 42, .16);
      transition: transform .18s ease, box-shadow .18s ease, opacity .18s ease;
    }
    button:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 14px 28px rgba(122, 90, 42, .20); }
    button.secondary { background: linear-gradient(180deg, #8a6431, #5e4322); }
    button.ghost { background: rgba(255,255,255,.82); color: var(--text); border: 1px solid rgba(92,68,40,.14); box-shadow: none; }
    button:disabled { opacity: .55; cursor: not-allowed; }
    button.is-busy { cursor: progress; }
    .grid-2 { display: grid; grid-template-columns: 1.02fr .98fr; gap: 16px; }
    .field { display: grid; gap: 6px; }
    input, textarea {
      width: 100%;
      border: 1px solid rgba(92,68,40,.16);
      border-radius: 14px;
      padding: 11px 12px;
      font: inherit;
      background: rgba(255,255,255,.96);
      color: var(--text);
    }
    textarea { min-height: 96px; resize: vertical; }
    .qr-wrap { display: grid; justify-items: start; gap: 10px; }
    .qr-image {
      width: 240px;
      height: 240px;
      border-radius: 18px;
      border: 1px solid rgba(92,68,40,.14);
      background: linear-gradient(180deg, rgba(255,255,255,.96), rgba(255,248,240,.96));
      display: grid;
      place-items: center;
      overflow: hidden;
      padding: 8px;
    }
    .qr-image svg { width: 100%; height: 100%; }
    .panel {
      padding: 16px;
      background: rgba(255,255,255,.76);
    }
    .panel h3 { margin: 0 0 10px; font-size: 18px; font-family: "Songti SC", "STSong", "SimSun", serif; }
    .cards { display: grid; gap: 12px; }
    .collection-card, .video-card, .summary-card {
      border: 1px solid rgba(92,68,40,.12);
      border-radius: 16px;
      padding: 14px;
      background: rgba(255,255,255,.88);
      box-shadow: 0 8px 20px rgba(58, 41, 24, .05);
      transition: transform .18s ease, border-color .18s ease, box-shadow .18s ease;
    }
    .collection-card:hover, .video-card:hover, .summary-card:hover {
      transform: translateY(-1px);
      border-color: rgba(122,90,42,.24);
      box-shadow: 0 12px 24px rgba(58, 41, 24, .08);
    }
    .collection-card.selected { border-color: rgba(122,90,42,.38); background: rgba(250,244,233,.96); }
    .collection-card h4, .video-card h4 { margin: 0 0 6px; font-size: 17px; }
    .summary-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
    .summary-card strong { display: block; font-size: 24px; margin-top: 6px; font-family: "Songti SC", "STSong", "SimSun", serif; }
    .notice {
      margin-top: 0;
      padding: 14px 16px;
      border-radius: 16px;
      border: 1px solid rgba(122, 90, 42, .18);
      background: rgba(255, 250, 243, .96);
      display: none;
    }
    .notice.show { display: block; }
    .notice.success { border-color: rgba(36, 106, 59, .24); background: rgba(230,247,236,.96); }
    .notice.error { border-color: rgba(180, 35, 24, .24); background: rgba(254,235,232,.96); }
    details {
      margin-top: 18px;
      padding: 16px 18px;
      background: rgba(255,255,255,.80);
    }
    summary { cursor: pointer; font-weight: 600; }
    pre {
      margin: 12px 0 0;
      background: #2a2017;
      color: #f4eadf;
      padding: 16px;
      border-radius: 16px;
      white-space: pre-wrap;
      word-break: break-word;
      min-height: 160px;
      border: 1px solid rgba(92,68,40,.18);
    }
    a { color: var(--brand-dark); text-decoration: none; }
    a:hover { text-decoration: underline; }
    @media (max-width: 900px) {
      .grid-2, .summary-grid, .hero-grid { grid-template-columns: 1fr; }
      .topbar { flex-direction: column; align-items: flex-start; }
      .portal-nav { justify-content: flex-start; }
    }
  </style>
</head>
<body>  <div class="shell">
    <header class="topbar">
      <div class="brand">
        <strong>个人知识馆</strong>
        <span>视频收藏 · B 站分馆</span>
      </div>
      <nav class="portal-nav" aria-label="页面导航">
        <a href="/">总馆</a>
        <a href="/knowledge">知识检索</a>
        <a href="/chat">问答</a>
        <a class="active" href="/bilibili">B 站</a>
        <a href="/xiaohongshu">小红书</a>
        <a href="/douyin">抖音</a>
      </nav>
    </header>
    <section class="hero">
      <div class="hero-grid">
        <div>
          <div class="eyebrow">收藏馆 / B 站连接器</div>
          <h1>B 站扫码登录与收藏同步</h1>
          <p>把登录、收藏夹、预览和同步放在同一条清晰路径里。你只需要按步骤操作，系统会把状态和结果说清楚。</p>
          <div class="hero-highlights">
            <span class="hero-highlight">扫码登录</span>
            <span class="hero-highlight">收藏夹批量选择</span>
            <span class="hero-highlight">内容库同步反馈</span>
            <span class="hero-highlight">知识检索入口</span>
          </div>
        </div>
        <div class="hero-panel">
          <div class="label">当前状态</div>
          <div id="notice" class="notice"></div>
        </div>
      </div>
    </section>

    <div class=\"step-list\">
      <section class=\"step active\" id=\"step-login\">
        <div class=\"step-head\">
          <div style=\"display:flex; gap:12px;\">
            <div class=\"step-index\">1</div>
            <div>
              <h2 class=\"step-title\">扫码登录</h2>
              <div class=\"step-desc\">先生成二维码，用 B 站 App 扫码，确认后保存连接。</div>
            </div>
          </div>
          <span id=\"step-login-status\" class=\"status-pill active\">等待开始</span>
        </div>
        <div class=\"step-body\">
          <div class=\"button-row\">
            <button type=\"button\" id=\"btn-generate\" onclick=\"generateQrcode()\">生成二维码</button>
            <button type=\"button\" id=\"btn-poll\" class=\"secondary\" onclick=\"pollStatus()\" disabled>检查扫码结果</button>
            <button type=\"button\" id=\"btn-save\" class=\"ghost\" onclick=\"saveConnection()\" disabled>保存连接</button>
            <button type=\"button\" id=\"btn-load-connection\" class=\"ghost\" onclick=\"loadLatestConnection()\">加载已保存连接</button>
          </div>
          <div class=\"grid-2\">
            <div class=\"panel\">
              <h3>二维码</h3>
              <div class=\"qr-wrap\">
                <div id=\"qrcodeImage\" class=\"qr-image\" aria-label=\"B 站登录二维码\"></div>
                <div id=\"qrcodeHint\" class=\"muted\">点击“生成二维码”后，这里会显示二维码。</div>
                <a id=\"qrcodeLink\" class=\"muted\" href=\"#\" target=\"_blank\" rel=\"noreferrer\" style=\"display:none;\">在新窗口打开扫码链接</a>
              </div>
            </div>
            <div class=\"panel\">
              <h3>登录信息</h3>
              <div class=\"field\">
                <label for=\"qrcodeKey\">二维码 Key</label>
                <input id=\"qrcodeKey\" placeholder=\"生成后自动填入\" readonly />
              </div>
              <div class=\"field\">
                <label for=\"cookieInput\">登录 Cookie</label>
                <textarea id=\"cookieInput\" placeholder=\"扫码成功后自动回填，也支持手工粘贴\"></textarea>
              </div>
              <div id=\"accountPanel\" class=\"muted\">还没有可用连接。你可以先扫码，或者直接读取最近一次保存的连接。</div>
            </div>
          </div>
        </div>
      </section>

      <section class=\"step\" id=\"step-collections\">
        <div class=\"step-head\">
          <div style=\"display:flex; gap:12px;\">
            <div class=\"step-index\">2</div>
            <div>
              <h2 class=\"step-title\">加载收藏夹</h2>
              <div class=\"step-desc\">登录完成后，读取并同步你的收藏夹，然后从中选择一个继续。</div>
            </div>
          </div>
          <span id=\"step-collections-status\" class=\"status-pill\">未解锁</span>
        </div>
        <div class=\"step-body\">
          <div class="button-row">
            <button type="button" id="btn-sync-collections" onclick="syncFavorites()" disabled>加载并同步收藏夹</button>
            <button type="button" id="btn-select-all-collections" class="ghost" onclick="selectAllCollections()" disabled>全选所有收藏夹</button>
            <button type="button" id="btn-clear-selected-collections" class="ghost" onclick="clearSelectedCollections()" disabled>清空已选</button>
            <button type="button" id="btn-sync-selected-items" class="secondary" onclick="syncSelectedCollections()" disabled>同步已选收藏夹到内容库</button>
          </div>
          <div id=\"collectionsPanel\" class=\"cards\"><div class=\"muted\">加载完成后，这里会显示收藏夹列表。</div></div>
        </div>
      </section>

      <section class=\"step\" id=\"step-preview\">
        <div class=\"step-head\">
          <div style=\"display:flex; gap:12px;\">
            <div class=\"step-index\">3</div>
            <div>
              <h2 class=\"step-title\">预览收藏视频</h2>
              <div class=\"step-desc\">选择一个收藏夹后，先看一下里面有哪些视频，再决定是否同步到内容库。</div>
            </div>
          </div>
          <span id=\"step-preview-status\" class=\"status-pill\">未解锁</span>
        </div>
        <div class=\"step-body\">
          <div id=\"selectedCollectionMeta\" class=\"muted\">还没有选择收藏夹。</div>
          <div id=\"videosPanel\" class=\"cards\"><div class=\"muted\">选中收藏夹后，这里会显示视频预览。</div></div>
        </div>
      </section>

      <section class=\"step\" id=\"step-sync\">
        <div class=\"step-head\">
          <div style=\"display:flex; gap:12px;\">
            <div class=\"step-index\">4</div>
            <div>
              <h2 class=\"step-title\">同步到内容库</h2>
              <div class=\"step-desc\">确认收藏夹内容无误后，同步到本地内容库，并立刻查看结果。</div>
            </div>
          </div>
          <span id=\"step-sync-status\" class=\"status-pill\">未解锁</span>
        </div>
        <div class=\"step-body\">
          <div class=\"button-row\">
            <button type=\"button\" id=\"btn-sync-items\" class=\"secondary\" onclick=\"syncCollectionItems()\" disabled>开始同步到内容库</button>
            <button type="button" id="btn-open-items" class="ghost" onclick="openItemsPage()" disabled>查看内容库</button>
            <button type="button" id="btn-open-knowledge" class="ghost" onclick="openKnowledgePage()" disabled>查看知识检索</button>
          </div>
          <div id=\"syncSummary\" class=\"cards\"><div class=\"muted\">同步完成后，这里会显示新增数、跳过数和最近入库内容。</div></div>
        </div>
      </section>
    </div>

    <details>
      <summary>调试信息</summary>
      <pre id=\"output\">等待操作...</pre>
    </details>
  </div>

  <script src="/assets/qrcode-generator.js"></script>
  <script>
    const state = {
      connectionId: 0,
      collectionId: 0,
      qrcodeKey: '',
      itemsPageUrl: '/items?platform=bilibili&source_type=bilibili_favorite_video',
      knowledgePageUrl: '/knowledge?platform=bilibili',
      account: null,
      collections: [],
      previewVideos: [],
      selectedCollectionIds: [],
    };

    function escapeHtml(value) {
      return String(value ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
    }

    function setOutput(value) {
      const text = typeof value === 'string' ? value : JSON.stringify(value, null, 2);
      document.getElementById('output').textContent = text;
    }

    function setNotice(kind, text) {
      const node = document.getElementById('notice');
      node.className = 'notice show ' + (kind || '');
      node.textContent = text;
    }

    function clearNotice() {
      const node = document.getElementById('notice');
      node.className = 'notice';
      node.textContent = '';
    }

    function setStep(stepName, status, message) {
      const section = document.getElementById('step-' + stepName);
      const pill = document.getElementById('step-' + stepName + '-status');
      section.classList.remove('active', 'done', 'error');
      if (status === 'active') section.classList.add('active');
      if (status === 'done') section.classList.add('done');
      if (status === 'error') section.classList.add('error');
      pill.className = 'status-pill ' + (status || '');
      pill.textContent = message;
    }

    function setBusy(buttonId, busy, busyText) {
      const button = document.getElementById(buttonId);
      if (!button) return;
      if (!button.dataset.defaultText) button.dataset.defaultText = button.textContent;
      button.disabled = busy;
      button.textContent = busy ? busyText : button.dataset.defaultText;
      button.classList.toggle("is-busy", busy);
      button.setAttribute("aria-busy", busy ? "true" : "false");
    }

    function setEnabled(buttonId, enabled) {
      const button = document.getElementById(buttonId);
      if (button) button.disabled = !enabled;
    }

    function resetCollectionSelection() {
      state.collectionId = 0;
      document.getElementById('selectedCollectionMeta').textContent = '还没有选择收藏夹。';
      document.getElementById('videosPanel').innerHTML = '<div class="muted">选中收藏夹后，这里会显示视频预览。</div>';
      renderSyncSummary(null);
      setEnabled('btn-sync-items', false);
      setStep('preview', state.collections.length > 0 ? 'active' : '', state.collections.length > 0 ? '请选择一个收藏夹' : '未解锁');
      setStep('sync', '', '未解锁');
    }

    function resetConnectionScopedState() {
      state.collections = [];
      state.selectedCollectionIds = [];
      document.getElementById('collectionsPanel').innerHTML = '<div class="muted">加载完成后，这里会显示收藏夹列表。</div>';
      setEnabled('btn-load-connection', true);
      setEnabled('btn-sync-collections', Boolean(state.connectionId));
      updateSelectedCollectionButtons();
      setStep('collections', state.connectionId ? 'active' : '', state.connectionId ? '可以加载收藏夹' : '未解锁');
      resetCollectionSelection();
    }
    function renderQrCode(qrcodeUrl) {
      const image = document.getElementById('qrcodeImage');
      const hint = document.getElementById('qrcodeHint');
      const link = document.getElementById('qrcodeLink');
      if (!qrcodeUrl) {
        state.qrcodeKey = '';
        document.getElementById('qrcodeKey').value = '';
        setEnabled('btn-poll', false);
        image.innerHTML = '';
        hint.textContent = '没有拿到二维码内容，请重新生成。';
        link.style.display = 'none';
        link.removeAttribute('href');
        return;
      }
      try {
        const qr = qrcode(0, 'M');
        qr.addData(qrcodeUrl);
        qr.make();
        image.innerHTML = qr.createSvgTag(6, 2);
        hint.textContent = '请直接用 B 站 App 扫描这里的二维码。';
        link.href = qrcodeUrl;
        link.style.display = 'inline';
      } catch (error) {
        image.innerHTML = '<div class=\"muted\" style=\"padding:16px; text-align:center;\">二维码生成失败，请改用下方链接。</div>';
        hint.textContent = '二维码生成失败，请在新窗口打开扫码链接。';
        link.href = qrcodeUrl;
        link.style.display = 'inline';
      }
    }

    function renderAccount(account, connectionId) {
      const node = document.getElementById('accountPanel');
      if (!account || !connectionId) {
        node.className = 'muted';
        node.innerHTML = '还没有可用连接。你可以先扫码，或者直接读取最近一次保存的连接。';
        return;
      }
      node.className = 'panel';
      node.innerHTML = `
        <h3>当前账号</h3>
        <div class="meta">用户名：${escapeHtml(account.uname || '未知')}</div>
        <div class="meta">UID：${escapeHtml(account.mid || '')}</div>
        <div class="meta">连接 ID：${escapeHtml(connectionId || '')}</div>
      `;
    }

    function renderCollections(data) {
      const root = document.getElementById('collectionsPanel');
      const collections = Array.isArray(data?.collections) ? data.collections : [];
      state.collections = collections;
      if (collections.length === 0) {
        root.innerHTML = '<div class="muted">还没有拿到收藏夹，请先确认登录和网络状态。</div>';
        updateSelectedCollectionButtons();
        return;
      }
      root.innerHTML = collections.map((item) => {
        const selected = Number(item.id) === Number(state.collectionId) ? ' selected' : '';
        const checked = state.selectedCollectionIds.includes(Number(item.id));
        const latestJob = item.latest_job;
        const syncSummary = item.sync_summary || {};
        const latest = latestJob
          ? '最近同步：' + escapeHtml(syncSummary.status || latestJob.status || 'completed')
            + ' | 新增 ' + escapeHtml(syncSummary.items_created ?? latestJob.processed_count ?? 0)
            + ' | 跳过 ' + escapeHtml(syncSummary.items_skipped ?? 0)
            + ' | 已处理 ' + escapeHtml(syncSummary.videos_seen ?? latestJob.total_count ?? 0) + '/' + escapeHtml(syncSummary.total_count ?? latestJob.total_count ?? 0)
          : '还没有同步记录';
        return `
          <div class="collection-card${selected}">
            <h4>${escapeHtml(item.name || '未命名收藏夹')}</h4>
            <div class="meta">本地 ID：${escapeHtml(item.id)} | B 站 ID：${escapeHtml(item.external_id || '')}</div>
            <div class="meta">数量：${escapeHtml(item.item_count ?? 0)} | 状态：${escapeHtml(item.sync_status || 'unknown')}</div>
            <div class="meta">${latest}</div>
            <label class="meta"><input type="checkbox" ${checked ? 'checked' : ''} onchange="toggleCollectionSelection(${Number(item.id)}, this.checked)" /> 选入批量同步</label>
            <div class="button-row" style="margin-top:10px;">
              <button type="button" class="ghost" onclick="selectCollection(${Number(item.id)})">选择这个收藏夹</button>
            </div>
          </div>
        `;
      }).join('');
      updateSelectedCollectionButtons();
    }


    function renderPreview(data) {
      const meta = document.getElementById('selectedCollectionMeta');
      const root = document.getElementById('videosPanel');
      const collection = data?.collection;
      const videos = Array.isArray(data?.videos) ? data.videos : [];
      state.previewVideos = videos;
      if (!collection) {
        meta.textContent = '还没有选择收藏夹。';
        root.innerHTML = '<div class="muted">选中收藏夹后，这里会显示视频预览。</div>';
        return;
      }
      meta.innerHTML = `已选择：<strong>${escapeHtml(collection.name || '未命名收藏夹')}</strong>，当前预览 ${escapeHtml(videos.length)} 条视频。`;
      if (videos.length === 0) {
        root.innerHTML = '<div class="muted">这个收藏夹当前没有可预览的视频。</div>';
        return;
      }
      root.innerHTML = videos.map((item) => `
        <div class="video-card">
          <h4>${escapeHtml(item.title || '未命名视频')}</h4>
          <div class="meta">作者：${escapeHtml(item.author || '未知作者')}</div>
          <div class="meta">保存时间：${escapeHtml(item.saved_at || '未知')}</div>
          <div class="muted">${escapeHtml(item.summary || '暂无简介')}</div>
          <div style="margin-top:8px;"><a href="${escapeHtml(item.url || '#')}" target="_blank" rel="noreferrer">打开原视频</a></div>
        </div>
      `).join('');
    }

    function renderSyncSummary(data) {
      const root = document.getElementById('syncSummary');
      if (!data || (!data.job && !data.collections_processed)) {
        root.innerHTML = '<div class="muted">同步完成后，这里会显示结果摘要。</div>';
        setEnabled('btn-open-items', false);
        setEnabled('btn-open-knowledge', false);
        return;
      }
      const items = Array.isArray(data?.recent_items) ? data.recent_items : [];
      const pageUrl = data?.items_page_url || state.itemsPageUrl || '/items';
      const knowledgePageUrl = data?.knowledge_page_url || state.knowledgePageUrl || '/knowledge?platform=bilibili';
      const statusText = data?.job?.status || (data.collections_processed ? 'completed' : 'unknown');
      state.itemsPageUrl = pageUrl;
      state.knowledgePageUrl = knowledgePageUrl;
      setEnabled('btn-open-items', true);
      setEnabled('btn-open-knowledge', true);
      const collectionSummary = data.collections_processed && data.collections_processed > 1
        ? `<div class="meta">本次批量同步了 ${escapeHtml(data.collections_processed)} 个收藏夹。</div>`
        : '';
      const itemMarkup = items.length > 0
        ? `<div class="cards">${items.map((item) => `
            <div class="video-card">
              <h4><a href="${escapeHtml(item.detail_url)}">${escapeHtml(item.title || '未命名内容')}</a></h4>
              <div class="meta">#${escapeHtml(item.id)} | ${escapeHtml(item.author || '未知作者')}</div>
              <div><a href="${escapeHtml(item.url)}" target="_blank" rel="noreferrer">打开原视频</a></div>
            </div>
          `).join('')}</div>`
        : '<div class="muted">这次没有新增内容，通常表示之前已经同步过。</div>';
      root.innerHTML = `
        <div class="summary-grid">
          <div class="summary-card"><div class="muted">新增</div><strong>${escapeHtml(data.items_created ?? 0)}</strong></div>
          <div class="summary-card"><div class="muted">跳过</div><strong>${escapeHtml(data.items_skipped ?? 0)}</strong></div>
          <div class="summary-card"><div class="muted">总视频数</div><strong>${escapeHtml(data.videos_total ?? data.videos_seen ?? 0)}</strong></div>
          <div class="summary-card"><div class="muted">任务状态</div><strong>${escapeHtml(statusText)}</strong></div>
        </div>
        ${collectionSummary}
        <div class="meta">任务 #${escapeHtml(data.job?.id || 'bulk')} | ${escapeHtml(data.videos_seen ?? data.job?.processed_count ?? 0)}/${escapeHtml(data.videos_total ?? data.job?.total_count ?? 0)}</div>
        <div style="margin: 10px 0 14px; display:flex; gap:16px; flex-wrap:wrap;"><a href="${escapeHtml(pageUrl)}" target="_blank" rel="noreferrer">去内容库看全部 B 站视频</a><a href="${escapeHtml(knowledgePageUrl)}" target="_blank" rel="noreferrer">去知识检索看处理结果</a></div>
        ${itemMarkup}
      `;
    }


    async function readJson(response) {
      const text = await response.text();
      try {
        return text ? JSON.parse(text) : {};
      } catch (error) {
        return { error: 'invalid_json', detail: String(error), raw: text };
      }
    }

    async function requestJson(url, options = {}) {
      const response = await fetch(url, options);
      const data = await readJson(response);
      if (!response.ok) {
        const message = data?.detail || data?.error || response.statusText || '请求失败';
        throw new Error(message);
      }
      return data;
    }

    function applyConnection(connection) {
      state.connectionId = Number(connection?.id || 0);
      state.account = connection?.session_payload?.user || null;
      renderAccount(state.account, state.connectionId);
      resetConnectionScopedState();
      if (state.connectionId) {
        setStep('login', 'done', '已连接');
        setStep('collections', 'active', '可以加载收藏夹');
        setEnabled('btn-sync-collections', true);
      } else {
        setStep('login', 'active', '等待开始');
      }
    }

    async function loadLatestConnection() {
      clearNotice();
      setBusy('btn-load-connection', true, '读取中...');
      try {
        const data = await requestJson('/api/bilibili/connections');
        const connection = Array.isArray(data.connections) ? data.connections[0] : null;
        if (!connection) {
          applyConnection(null);
          setNotice('', '还没有已保存的 B 站连接。你可以先扫码，或者直接粘贴 Cookie 后保存。');
          setOutput(data);
          return;
        }
        applyConnection(connection);
        setNotice('success', '已读取最近连接，可以继续加载收藏夹。');
        setOutput(data);
      } catch (error) {
        setStep('login', 'error', '读取失败');
        setNotice('error', error.message || '读取连接失败');
      } finally {
        setBusy('btn-load-connection', false, '读取中...');
      }
    }

    async function generateQrcode() {
      clearNotice();
      setBusy('btn-generate', true, '生成中...');
      setStep('login', 'active', '正在生成二维码');
      try {
        const data = await requestJson('/api/bilibili/qrcode');
        state.qrcodeKey = String(data.qrcode_key || '');
        document.getElementById('qrcodeKey').value = state.qrcodeKey;
        renderQrCode(data.qrcode_url || '');
        setEnabled('btn-poll', Boolean(state.qrcodeKey));
        setStep('login', 'active', '请扫码并确认');
        setNotice('success', '二维码已生成，请使用 B 站 App 扫码。');
        setOutput(data);
      } catch (error) {
        setStep('login', 'error', '生成失败');
        setNotice('error', error.message || '生成二维码失败');
        renderQrCode('');
      } finally {
        setBusy('btn-generate', false, '生成中...');
      }
    }

    async function pollStatus() {
      clearNotice();
      if (!state.qrcodeKey) {
        setNotice('error', '请先生成二维码。');
        return;
      }
      setBusy('btn-poll', true, '检查中...');
      try {
        const data = await requestJson('/api/bilibili/qrcode/' + encodeURIComponent(state.qrcodeKey) + '/poll');
        if (data.status === 'waiting') {
          setStep('login', 'active', '等待扫码');
          setNotice('', '二维码已生成，等待扫码。');
        } else if (data.status === 'scanned') {
          setStep('login', 'active', '已扫码，等待确认');
          setNotice('', '已扫码，请在手机上确认登录。');
        } else if (data.status === 'confirmed') {
          document.getElementById('cookieInput').value = [
            data.cookies?.SESSDATA ? 'SESSDATA=' + data.cookies.SESSDATA : '',
            data.cookies?.bili_jct ? 'bili_jct=' + data.cookies.bili_jct : '',
            data.cookies?.DedeUserID ? 'DedeUserID=' + data.cookies.DedeUserID : ''
          ].filter(Boolean).join('; ');
          syncSaveButtonState();
          setStep('login', 'active', '扫码成功，请保存连接');
          setNotice('success', '扫码已成功，下一步请点击“保存连接”。');
        } else {
          setStep('login', 'error', '二维码已失效');
          setNotice('error', data.message || '二维码状态异常，请重新生成。');
        }
        setOutput(data);
      } catch (error) {
        setStep('login', 'error', '检查失败');
        setNotice('error', error.message || '检查扫码状态失败');
      } finally {
        setBusy('btn-poll', false, '检查中...');
      }
    }

    async function saveConnection() {
      clearNotice();
      const cookie = document.getElementById('cookieInput').value.trim();
      if (!cookie) {
        setNotice('error', '还没有拿到登录 Cookie，请先扫码确认。');
        return;
      }
      setBusy('btn-save', true, '保存中...');
      try {
        const data = await requestJson('/api/bilibili/connections', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ cookie }),
        });
        applyConnection(data.connection || null);
        state.account = data.user || state.account;
        renderAccount(state.account, state.connectionId);
        setStep('login', 'done', '登录已保存');
        setNotice('success', '连接已保存，下一步可以加载收藏夹。');
        setOutput(data);
      } catch (error) {
        setStep('login', 'error', '保存失败');
        setNotice('error', error.message || '保存连接失败');
      } finally {
        setBusy('btn-save', false, '保存中...');
      }
    }

    function updateSelectedCollectionButtons() {
      const hasCollections = state.collections.length > 0;
      const hasSelected = state.selectedCollectionIds.length > 0;
      setEnabled('btn-select-all-collections', Boolean(state.connectionId) && hasCollections);
      setEnabled('btn-clear-selected-collections', hasSelected);
      setEnabled('btn-sync-selected-items', Boolean(state.connectionId) && hasSelected);
    }

    function selectAllCollections() {
      state.selectedCollectionIds = state.collections.map((item) => Number(item.id)).filter((value) => value > 0);
      renderCollections({ collections: state.collections });
      setNotice('success', '已选中全部收藏夹，可以直接开始批量同步。');
    }

    function clearSelectedCollections() {
      state.selectedCollectionIds = [];
      renderCollections({ collections: state.collections });
      setNotice('', '已清空批量选择。');
    }

    function toggleCollectionSelection(id, checked) {
      const normalizedId = Number(id || 0);
      if (!normalizedId) return;
      if (checked) {
        if (!state.selectedCollectionIds.includes(normalizedId)) {
          state.selectedCollectionIds.push(normalizedId);
        }
      } else {
        state.selectedCollectionIds = state.selectedCollectionIds.filter((value) => value !== normalizedId);
      }
      renderCollections({ collections: state.collections });
    }

    async function syncSelectedCollections() {
      clearNotice();
      if (!state.connectionId) {
        setNotice('error', '请先完成登录或读取最近连接。');
        return;
      }
      if (!state.selectedCollectionIds.length) {
        setNotice('error', '请先选择至少一个收藏夹。');
        return;
      }
      setBusy('btn-sync-selected-items', true, '同步中...');
      setStep('sync', 'active', '正在批量同步到内容库');
      try {
        const data = await requestJson('/api/bilibili/connections/' + encodeURIComponent(state.connectionId) + '/sync-selected-items', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ collection_ids: state.selectedCollectionIds }),
        });
        if (Array.isArray(data.collections)) {
          renderCollections({ collections: data.collections });
        }
        renderSyncSummary(data);
        setStep('sync', 'done', '批量同步完成');
        setNotice('success', '已完成批量同步，可以直接去内容库查看。');
        setOutput(data);
      } catch (error) {
        renderSyncSummary(null);
        setStep('sync', 'error', '批量同步失败');
        setNotice('error', error.message || '批量同步失败');
      } finally {
        setBusy('btn-sync-selected-items', false, '同步中...');
        updateSelectedCollectionButtons();
      }
    }

    async function syncFavorites() {
      clearNotice();
      if (!state.connectionId) {
        setNotice('error', '请先完成登录或读取最近连接。');
        return;
      }
      setBusy('btn-sync-collections', true, '加载中...');
      setStep('collections', 'active', '正在加载收藏夹');
      resetCollectionSelection();
      try {
        const data = await requestJson('/api/bilibili/connections/' + encodeURIComponent(state.connectionId) + '/sync', { method: 'POST' });
        renderCollections(data);
        setStep('collections', 'done', '收藏夹已加载');
        setStep('preview', 'active', '请选择一个收藏夹');
        setNotice('success', '收藏夹已同步到本地，请选择一个继续。');
        setOutput(data);
      } catch (error) {
        setStep('collections', 'error', '加载失败');
        setNotice('error', error.message || '加载收藏夹失败');
      } finally {
        setBusy('btn-sync-collections', false, '加载中...');
      }
    }

    async function selectCollection(id) {
      clearNotice();
      state.collectionId = Number(id || 0);
      renderCollections({ collections: state.collections });
      document.getElementById('selectedCollectionMeta').textContent = '正在加载视频预览，请稍候。';
      document.getElementById('videosPanel').innerHTML = '<div class="muted">正在读取视频列表...</div>';
      renderSyncSummary(null);
      setEnabled('btn-sync-items', false);
      setStep('preview', 'active', '正在加载视频预览');
      setStep('sync', '', '未解锁');
      try {
        const data = await requestJson('/api/bilibili/collections/' + encodeURIComponent(state.collectionId) + '/preview-videos');
        renderPreview(data);
        setEnabled('btn-sync-items', true);
        setStep('preview', 'done', '预览已加载');
        setStep('sync', 'active', '可以开始同步');
        setNotice('success', '已加载收藏夹预览，确认无误后可以同步到内容库。');
        setOutput(data);
      } catch (error) {
        state.collectionId = 0;
        renderCollections({ collections: state.collections });
        renderPreview(null);
        setStep('preview', 'error', '预览失败');
        setNotice('error', error.message || '加载视频预览失败');
      }
    }

    async function syncCollectionItems() {
      clearNotice();
      if (!state.collectionId) {
        setNotice('error', '请先选择一个收藏夹。');
        return;
      }
      setBusy('btn-sync-items', true, '同步中...');
      setStep('sync', 'active', '正在同步到内容库');
      try {
        const data = await requestJson('/api/bilibili/collections/' + encodeURIComponent(state.collectionId) + '/sync-items', { method: 'POST' });
        renderSyncSummary(data);
        setStep('sync', 'done', '同步完成');
        setNotice('success', '同步完成，可以直接去内容库查看。');
        setOutput(data);
      } catch (error) {
        renderSyncSummary(null);
        setStep('sync', 'error', '同步失败');
        setNotice('error', error.message || '同步到内容库失败');
      } finally {
        setBusy('btn-sync-items', false, '同步中...');
      }
    }

    function syncSaveButtonState() {
      const hasCookie = document.getElementById('cookieInput').value.trim().length > 0;
      document.getElementById('btn-save').disabled = !hasCookie;
    }

    function openItemsPage() {
      window.open(state.itemsPageUrl || '/items', '_blank', 'noopener');
    }

    function openKnowledgePage() {
      window.open(state.knowledgePageUrl || '/knowledge?platform=bilibili', '_blank', 'noopener');
    }

    document.getElementById('cookieInput').addEventListener('input', syncSaveButtonState);
    syncSaveButtonState();
    loadLatestConnection();
  </script>
</body>
</html>"""









