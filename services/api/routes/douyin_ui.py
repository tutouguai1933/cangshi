"""抖音单页向导页面。"""

from __future__ import annotations


def render_douyin_wizard_page() -> str:
    """渲染抖音单页登录与同步向导。"""
    return """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>抖音连接器</title>
  <style>
    :root {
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
      --card: rgba(255, 251, 245, 0.86);
      --shadow: 0 24px 60px rgba(49, 35, 22, 0.08);
    }
    * { box-sizing: border-box; }
    html { background: linear-gradient(180deg, #f6f1e7 0%, #efe6d8 100%); }
    body {
      margin: 0;
      color: var(--ink);
      background:
        radial-gradient(circle at top left, rgba(47, 111, 104, 0.08), transparent 30%),
        radial-gradient(circle at 85% 10%, rgba(142, 108, 61, 0.08), transparent 24%),
        linear-gradient(180deg, #f6f1e7 0%, #efe6d8 100%);
      font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
      line-height: 1.65;
      min-height: 100vh;
    }
    a { color: inherit; text-decoration: none; }
    button, input, textarea { font: inherit; }
    .shell { max-width: 1180px; margin: 0 auto; padding: 24px 18px 60px; }
    .topbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 16px 20px;
      margin-bottom: 16px;
      border: 1px solid var(--line);
      border-radius: 24px;
      background: rgba(255, 249, 241, 0.72);
      backdrop-filter: blur(10px);
      box-shadow: 0 16px 32px rgba(49, 35, 22, 0.06);
    }
    .brand { display: grid; gap: 2px; }
    .brand strong {
      font-size: 18px;
      letter-spacing: .08em;
      font-family: "Songti SC", "STSong", "SimSun", serif;
    }
    .brand span { font-size: 13px; color: var(--ink-soft); }
    .portal-nav { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
    .portal-nav a {
      display: inline-flex;
      align-items: center;
      padding: 8px 12px;
      border-radius: 999px;
      border: 1px solid transparent;
      background: rgba(255,255,255,.72);
      color: var(--ink-soft);
      transition: transform .18s ease, border-color .18s ease, color .18s ease, background .18s ease;
    }
    .portal-nav a.active {
      background: rgba(47, 111, 104, .10);
      border-color: rgba(47, 111, 104, .18);
      color: var(--accent);
    }
    .portal-nav a:hover {
      transform: translateY(-1px);
      color: var(--ink);
      border-color: rgba(69, 55, 45, .16);
    }
    .hero, .step, .panel, details {
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 28px;
      box-shadow: var(--shadow);
    }
    .hero { padding: 24px; }
    .hero h1 { margin: 10px 0 8px; font-size: 32px; font-family: "Songti SC", "STSong", "SimSun", serif; }
    .hero p { margin: 0; color: var(--ink-soft); line-height: 1.7; }
    .step-list { display: grid; gap: 16px; margin-top: 20px; }
    .step {
      padding: 18px;
      position: relative;
      overflow: hidden;
    }
    .step::before {
      content: "";
      position: absolute;
      inset: 0 auto 0 0;
      width: 5px;
      background: linear-gradient(180deg, rgba(47, 111, 104, .90), rgba(47, 111, 104, .18));
    }
    .step-head { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; }
    .step-index {
      width: 40px;
      height: 40px;
      border-radius: 999px;
      background: rgba(47, 111, 104, .12);
      color: var(--accent);
      display: inline-grid;
      place-items: center;
      font-weight: 700;
    }
    .step-title { margin: 0; font-size: 22px; font-family: "Songti SC", "STSong", "SimSun", serif; }
    .step-desc, .muted { color: var(--ink-soft); }
    .status-pill {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-width: 92px;
      padding: 7px 12px;
      border-radius: 999px;
      font-size: 13px;
      background: rgba(69, 55, 45, .08);
      color: var(--ink);
      white-space: nowrap;
    }
    .status-pill.pending { background: var(--warn-soft); color: var(--warn); }
    .status-pill.active { background: var(--accent-soft); color: var(--accent); }
    .status-pill.done { background: rgba(36, 106, 59, .12); color: #246a3b; }
    .status-pill.error { background: var(--danger-soft); color: var(--danger); }
    .step-body { margin-top: 16px; display: grid; gap: 14px; }
    .button-row { display: flex; flex-wrap: wrap; gap: 10px; }
    button {
      border: 0;
      border-radius: 999px;
      padding: 11px 18px;
      cursor: pointer;
      color: #f8f1e7;
      background: linear-gradient(180deg, var(--accent), #245b55);
      box-shadow: 0 12px 24px rgba(47, 111, 104, .16);
      transition: transform .18s ease, box-shadow .18s ease, opacity .18s ease;
    }
    button:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 14px 28px rgba(47, 111, 104, .20); }
    button.secondary { background: linear-gradient(180deg, #7a5a2a, #5b4321); }
    button.ghost {
      background: rgba(255,255,255,.82);
      color: var(--ink);
      border: 1px solid rgba(69,55,45,.14);
      box-shadow: none;
    }
    button:disabled { opacity: .55; cursor: not-allowed; transform: none; }
    button.is-busy { cursor: progress; }
    .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
    .panel { padding: 16px; background: rgba(255,255,255,.78); }
    .panel h3 { margin: 0 0 10px; font-size: 18px; font-family: "Songti SC", "STSong", "SimSun", serif; }
    .field { display: grid; gap: 6px; margin-bottom: 12px; }
    input {
      width: 100%;
      border: 1px solid rgba(69,55,45,.16);
      border-radius: 14px;
      padding: 11px 12px;
      background: rgba(255,255,255,.96);
      color: var(--ink);
    }
    .cards { display: grid; gap: 12px; }
    .connection-card, .entry-card {
      border: 1px solid rgba(69,55,45,.12);
      border-radius: 16px;
      padding: 14px;
      background: rgba(255,255,255,.90);
      box-shadow: 0 8px 20px rgba(58, 41, 24, .05);
      transition: transform .18s ease, border-color .18s ease, box-shadow .18s ease;
    }
    .connection-card:hover, .entry-card:hover {
      transform: translateY(-1px);
      border-color: rgba(47, 111, 104, .24);
      box-shadow: 0 12px 24px rgba(58, 41, 24, .08);
    }
    .connection-card.active { border-color: rgba(47,111,104,.34); background: rgba(244, 251, 249, .98); }
    .connection-card h4, .entry-card h4 { margin: 0 0 6px; font-size: 17px; }
    .entry-meta, .connection-meta { color: var(--ink-soft); font-size: 13px; margin-bottom: 6px; }
    .notice {
      margin-top: 16px;
      padding: 14px 16px;
      border-radius: 16px;
      border: 1px solid rgba(47,111,104,.18);
      background: rgba(255, 250, 243, .96);
      display: none;
    }
    .notice.show { display: block; }
    .notice.success { border-color: rgba(36, 106, 59, .24); background: rgba(230,247,236,.96); }
    .notice.error { border-color: rgba(159,69,69,.24); background: rgba(254,235,232,.96); }
    .hint, .current-connection {
      padding: 12px 14px;
      border-radius: 14px;
      background: rgba(69,55,45,.04);
      border: 1px solid rgba(69,55,45,.12);
    }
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
      min-height: 180px;
      border: 1px solid rgba(69,55,45,.18);
    }
    a { color: var(--accent); text-decoration: none; }
    a:hover { text-decoration: underline; }
    @media (max-width: 900px) {
      .grid-2 { grid-template-columns: 1fr; }
      .topbar { flex-direction: column; align-items: flex-start; }
      .portal-nav { justify-content: flex-start; }
    }
  </style>
  <style>
    :root {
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
      --card: rgba(255, 251, 245, 0.86);
      --shadow: 0 24px 60px rgba(49, 35, 22, 0.08);
    }
    * { box-sizing: border-box; }
    html { background: linear-gradient(180deg, #f6f1e7 0%, #efe6d8 100%); }
    body {
      margin: 0;
      color: var(--ink);
      background:
        radial-gradient(circle at top left, rgba(47, 111, 104, 0.08), transparent 30%),
        radial-gradient(circle at 85% 10%, rgba(142, 108, 61, 0.08), transparent 24%),
        linear-gradient(180deg, #f6f1e7 0%, #efe6d8 100%);
      font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
      line-height: 1.65;
      min-height: 100vh;
    }
    a { color: inherit; text-decoration: none; }
    button, input, textarea { font: inherit; }
    .shell { max-width: 1180px; margin: 0 auto; padding: 24px 18px 60px; }
    .topbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 16px 20px;
      margin-bottom: 16px;
      border: 1px solid var(--line);
      border-radius: 24px;
      background: rgba(255, 249, 241, 0.72);
      backdrop-filter: blur(10px);
      box-shadow: 0 16px 32px rgba(49, 35, 22, 0.06);
    }
    .brand { display: grid; gap: 2px; }
    .brand strong {
      font-size: 18px;
      letter-spacing: .08em;
      font-family: "Songti SC", "STSong", "SimSun", serif;
    }
    .brand span { font-size: 13px; color: var(--ink-soft); }
    .portal-nav { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
    .portal-nav a {
      display: inline-flex;
      align-items: center;
      padding: 8px 12px;
      border-radius: 999px;
      border: 1px solid transparent;
      background: rgba(255,255,255,.72);
      color: var(--ink-soft);
      transition: transform .18s ease, border-color .18s ease, color .18s ease, background .18s ease;
    }
    .portal-nav a.active {
      background: rgba(47, 111, 104, .10);
      border-color: rgba(47, 111, 104, .18);
      color: var(--accent);
    }
    .portal-nav a:hover {
      transform: translateY(-1px);
      color: var(--ink);
      border-color: rgba(69, 55, 45, .16);
    }
    .hero, .step, .panel, details {
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 28px;
      box-shadow: var(--shadow);
    }
    .hero { padding: 24px; }
    .hero h1 { margin: 10px 0 8px; font-size: 32px; font-family: "Songti SC", "STSong", "SimSun", serif; }
    .hero p { margin: 0; color: var(--ink-soft); line-height: 1.7; }
    .step-list { display: grid; gap: 16px; margin-top: 20px; }
    .step {
      padding: 18px;
      position: relative;
      overflow: hidden;
    }
    .step::before {
      content: "";
      position: absolute;
      inset: 0 auto 0 0;
      width: 5px;
      background: linear-gradient(180deg, rgba(47, 111, 104, .90), rgba(47, 111, 104, .18));
    }
    .step-head { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; }
    .step-index {
      width: 40px;
      height: 40px;
      border-radius: 999px;
      background: rgba(47, 111, 104, .12);
      color: var(--accent);
      display: inline-grid;
      place-items: center;
      font-weight: 700;
    }
    .step-title { margin: 0; font-size: 22px; font-family: "Songti SC", "STSong", "SimSun", serif; }
    .step-desc, .muted { color: var(--ink-soft); }
    .status-pill {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-width: 92px;
      padding: 7px 12px;
      border-radius: 999px;
      font-size: 13px;
      background: rgba(69, 55, 45, .08);
      color: var(--ink);
      white-space: nowrap;
    }
    .status-pill.pending { background: var(--warn-soft); color: var(--warn); }
    .status-pill.active { background: var(--accent-soft); color: var(--accent); }
    .status-pill.done { background: rgba(36, 106, 59, .12); color: #246a3b; }
    .status-pill.error { background: var(--danger-soft); color: var(--danger); }
    .step-body { margin-top: 16px; display: grid; gap: 14px; }
    .button-row { display: flex; flex-wrap: wrap; gap: 10px; }
    button {
      border: 0;
      border-radius: 999px;
      padding: 11px 18px;
      cursor: pointer;
      color: #f8f1e7;
      background: linear-gradient(180deg, var(--accent), #245b55);
      box-shadow: 0 12px 24px rgba(47, 111, 104, .16);
      transition: transform .18s ease, box-shadow .18s ease, opacity .18s ease;
    }
    button:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 14px 28px rgba(47, 111, 104, .20); }
    button.secondary { background: linear-gradient(180deg, #7a5a2a, #5b4321); }
    button.ghost {
      background: rgba(255,255,255,.82);
      color: var(--ink);
      border: 1px solid rgba(69,55,45,.14);
      box-shadow: none;
    }
    button:disabled { opacity: .55; cursor: not-allowed; transform: none; }
    button.is-busy { cursor: progress; }
    .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
    .panel { padding: 16px; background: rgba(255,255,255,.78); }
    .panel h3 { margin: 0 0 10px; font-size: 18px; font-family: "Songti SC", "STSong", "SimSun", serif; }
    .field { display: grid; gap: 6px; margin-bottom: 12px; }
    input {
      width: 100%;
      border: 1px solid rgba(69,55,45,.16);
      border-radius: 14px;
      padding: 11px 12px;
      background: rgba(255,255,255,.96);
      color: var(--ink);
    }
    .cards { display: grid; gap: 12px; }
    .connection-card, .entry-card {
      border: 1px solid rgba(69,55,45,.12);
      border-radius: 16px;
      padding: 14px;
      background: rgba(255,255,255,.90);
      box-shadow: 0 8px 20px rgba(58, 41, 24, .05);
      transition: transform .18s ease, border-color .18s ease, box-shadow .18s ease;
    }
    .connection-card:hover, .entry-card:hover {
      transform: translateY(-1px);
      border-color: rgba(47, 111, 104, .24);
      box-shadow: 0 12px 24px rgba(58, 41, 24, .08);
    }
    .connection-card.active { border-color: rgba(47,111,104,.34); background: rgba(244, 251, 249, .98); }
    .connection-card h4, .entry-card h4 { margin: 0 0 6px; font-size: 17px; }
    .entry-meta, .connection-meta { color: var(--ink-soft); font-size: 13px; margin-bottom: 6px; }
    .notice {
      margin-top: 16px;
      padding: 14px 16px;
      border-radius: 16px;
      border: 1px solid rgba(47,111,104,.18);
      background: rgba(255, 250, 243, .96);
      display: none;
    }
    .notice.show { display: block; }
    .notice.success { border-color: rgba(36, 106, 59, .24); background: rgba(230,247,236,.96); }
    .notice.error { border-color: rgba(159,69,69,.24); background: rgba(254,235,232,.96); }
    .hint, .current-connection {
      padding: 12px 14px;
      border-radius: 14px;
      background: rgba(69,55,45,.04);
      border: 1px solid rgba(69,55,45,.12);
    }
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
      min-height: 180px;
      border: 1px solid rgba(69,55,45,.18);
    }
    a { color: var(--accent); text-decoration: none; }
    a:hover { text-decoration: underline; }
    @media (max-width: 900px) {
      .grid-2 { grid-template-columns: 1fr; }
      .topbar { flex-direction: column; align-items: flex-start; }
      .portal-nav { justify-content: flex-start; }
    }
  </style>
</head>
<body>  <div class="shell">

    <header class="topbar">
      <div class="brand">
        <strong>个人知识馆</strong>
        <span>短视频收藏 · 抖音分馆</span>
      </div>
      <nav class="portal-nav" aria-label="页面导航">
        <a href="/">总馆</a>
        <a href="/knowledge">知识检索</a>
        <a href="/chat">问答</a>
        <a href="/bilibili">B 站</a>
        <a href="/xiaohongshu">小红书</a>
        <a class="active" href="/douyin">抖音</a>
      </nav>
    </header>
    <section class="hero">
      <div class="hero-grid">
        <div>
          <div class="eyebrow">收藏馆 / 抖音连接器</div>
          <h1>抖音登录与收藏同步</h1>
          <p>先进入收藏视频页，再把真正识别到的视频同步到本地知识库。你会清楚看到每一步正在发生什么。</p>
          <div class="hero-highlights">
            <span class="hero-highlight">登录浏览器</span>
            <span class="hero-highlight">收藏视频预览</span>
            <span class="hero-highlight">页面分页</span>
            <span class="hero-highlight">内容库同步反馈</span>
          </div>
        </div>
        <div class="hero-panel">
          <div class="label">当前状态</div>
          <div id="notice" class="notice"></div>
        </div>
      </div>
    </section>

    <div class="step-list">
      <section class="step" id="step-login">
        <div class="step-head">
          <div style="display:flex; gap:12px;">
            <div class="step-index">1</div>
            <div>
              <h2 class="step-title">登录并进入收藏视频页</h2>
              <div class="step-desc">启动专用浏览器登录，登录成功后会自动进入你的抖音收藏视频页面。</div>
            </div>
          </div>
          <span id="step-login-status" class="status-pill">等待开始</span>
        </div>
        <div class="step-body">
          <div class="grid-2">
            <div class="panel">
              <h3>登录设置</h3>
              <div class="field">
                <label for="browserName">浏览器</label>
                <input id="browserName" value="chrome" />
              </div>
              <div class="field">
                <label for="favoritesTargetUrl">收藏视频地址</label>
                <input id="favoritesTargetUrl" placeholder="登录成功后要自动跳转到的抖音收藏视频页地址" />
              </div>
              <div class="button-row">
                <button type="button" id="btn-start" onclick="startLogin()">启动登录浏览器</button>
                <button type="button" id="btn-check" class="secondary" onclick="checkLogin()" disabled>检测并保存连接</button>
              </div>
            </div>
            <div class="panel">
              <h3>登录结果</h3>
              <div id="browserInfo" class="muted">点击按钮后，这里会显示浏览器和登录页信息。</div>
              <div style="height:12px;"></div>
              <div id="loginInfo" class="muted">还没有完成登录检测。</div>
            </div>
          </div>
        </div>
      </section>

      <section class="step" id="step-preview">
        <div class="step-head">
          <div style="display:flex; gap:12px;">
            <div class="step-index">2</div>
            <div>
              <h2 class="step-title">收藏视频预览</h2>
              <div class="step-desc">这里只展示真正识别到的抖音收藏视频，不再展示无关的页面信息。</div>
            </div>
          </div>
          <span id="step-preview-status" class="status-pill">未加载</span>
        </div>
        <div class="step-body">
          <div id="currentConnection" class="current-connection muted">当前还没有选中的连接。</div>
          <div class="button-row">
            <button type="button" id="btn-refresh-items" data-idle-label="刷新收藏视频预览" onclick="loadFavoritesPreview(true)" disabled>刷新收藏视频预览</button>
            <button type="button" id="btn-sync-items" data-idle-label="同步到内容库" class="secondary" onclick="syncPageItems()" disabled>同步到内容库</button>
            <button type="button" id="btn-open-library" class="ghost" onclick="openItemsLibrary()">查看内容库</button>
            <button type="button" id="btn-open-latest-items" class="ghost" onclick="openLatestSyncItems()" disabled>查看本次同步结果</button>
            <button type="button" id="btn-refresh" class="ghost" onclick="loadConnections()">加载已保存连接</button>
          </div>
          <div class="hint">只有点击“刷新收藏视频预览”时才会重新去抖音页面抓取；上一页和下一页只会在这次抓到的结果里本地翻页。同步到内容库只会写入当前预览结果，不会再驱动当前浏览器页面跳转。</div>
          <div id="previewSummary" class="muted">还没有加载收藏统计。</div>
          <div id="syncSummary" class="muted">还没有同步结果。</div>
          <div class="button-row">
            <button type="button" id="btn-prev-page" class="ghost" onclick="changePreviewPage(-1)" disabled>上一页</button>
            <button type="button" id="btn-next-page" class="ghost" onclick="changePreviewPage(1)" disabled>下一页</button>
          </div>
          <div id="itemsPanel" class="cards">
            <div class="muted">还没有收藏视频预览。</div>
          </div>
        </div>
      </section>

      <section class="step" id="step-list">
        <div class="step-head">
          <div style="display:flex; gap:12px;">
            <div class="step-index">3</div>
            <div>
              <h2 class="step-title">连接列表</h2>
              <div class="step-desc">这里会列出已经保存的抖音连接，并明确显示当前正在使用哪一个。</div>
            </div>
          </div>
          <span id="step-list-status" class="status-pill">未加载</span>
        </div>
        <div class="step-body">
          <div id="connectionsPanel" class="cards">
            <div class="muted">还没有连接记录。</div>
          </div>
        </div>
      </section>
    </div>

    <details>
      <summary>调试信息</summary>
      <pre id="output">等待操作...</pre>
    </details>
  </div>

  <script>
    const state = {
      browser: 'chrome',
      startResult: null,
      checkResult: null,
      itemsResult: null,
      syncResult: null,
      connectionId: null,
      connections: [],
      previewPage: 1,
      previewPageSize: 20,
      isPreviewLoading: false,
      isSyncing: false,
    };

    const $ = (id) => document.getElementById(id);
    const defaultTargetUrl = 'https://www.douyin.com/user/self?from_tab_name=main&showSubTab=video&showTab=favorite_collection';

    function setPill(id, text, status) {
      const el = $(id);
      if (!el) return;
      el.textContent = text;
      el.className = 'status-pill' + (status ? ' ' + status : '');
    }

    function setNotice(message, kind) {
      const notice = $('notice');
      if (!notice) return;
      notice.textContent = message || '';
      notice.className = message ? 'notice show ' + (kind || '') : 'notice';
    }

    function setOutput(value) {
      const el = $('output');
      if (!el) return;
      el.textContent = typeof value === 'string' ? value : JSON.stringify(value, null, 2);
    }

    function escapeHtml(text) {
      return String(text || '').replace(/[&<>"']/g, (char) => ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;',
      }[char]));
    }

    function saveTargetUrl() {
      const value = $('favoritesTargetUrl').value || defaultTargetUrl;
      localStorage.setItem('cangshi_douyin_target_url', value);
      return value;
    }

    function loadSavedTargetUrl() {
      const value = localStorage.getItem('cangshi_douyin_target_url') || defaultTargetUrl;
      $('favoritesTargetUrl').value = value;
    }

    function setConnectionId(value) {
      state.connectionId = value ? Number(value) : null;
      $('btn-refresh-items').disabled = !state.connectionId;
      $('btn-sync-items').disabled = !state.connectionId;
      renderConnections(state.connections || []);
      renderCurrentConnection();
      renderSavedConnectionStatus(getCurrentConnection());
    }

    function currentConnectionId() {
      return state.connectionId;
    }

    function getCurrentConnection() {
      return (state.connections || []).find((item) => Number(item.id) === Number(state.connectionId)) || null;
    }

    function renderBrowserInfo(result) {
      const el = $('browserInfo');
      if (!el) return;
      if (!result) {
        el.textContent = '点击按钮后，这里会显示浏览器和登录页信息。';
        return;
      }
      el.innerHTML = [
        '<div><strong>状态：</strong>' + escapeHtml(result.status || '') + '</div>',
        '<div><strong>浏览器：</strong>' + escapeHtml(result.browser || '') + '</div>',
        '<div><strong>登录页：</strong>' + escapeHtml(result.login_url || '') + '</div>',
        '<div><strong>Profile：</strong>' + escapeHtml(result.profile && result.profile.profile_path ? result.profile.profile_path : '') + '</div>',
      ].join('');
    }

    function renderCheckInfo(result) {
      const el = $('loginInfo');
      if (!el) return;
      if (!result) {
        el.textContent = '还没有完成登录检测。';
        return;
      }
      el.innerHTML = [
        '<div><strong>状态：</strong>' + escapeHtml(result.status || '') + '</div>',
        '<div><strong>账号：</strong>' + escapeHtml(result.account_name || '') + '</div>',
        '<div><strong>当前页：</strong>' + escapeHtml(result.page_title || '') + '</div>',
        '<div><strong>收藏视频页：</strong>' + escapeHtml(result.page_url || '') + '</div>',
      ].join('');
    }

    function renderSavedConnectionStatus(connection) {
      if (!connection) {
        if (!state.startResult) {
          renderBrowserInfo(null);
        }
        if (!state.checkResult) {
          renderCheckInfo(null);
        }
        return;
      }
      const session = connection.session_payload || {};
      const browser = session.browser || state.browser || 'chrome';
      const pageUrl = session.page_url || defaultTargetUrl;
      const loginUrl = session.profile_url || pageUrl || 'https://www.douyin.com/user/self';
      $('browserInfo').innerHTML = [
        '<div><strong>状态：</strong>connected</div>',
        '<div><strong>浏览器：</strong>' + escapeHtml(browser) + '</div>',
        '<div><strong>登录页：</strong>' + escapeHtml(loginUrl) + '</div>',
        '<div><strong>Profile：</strong>' + escapeHtml(connection.profile_path || '') + '</div>',
      ].join('');
      $('loginInfo').innerHTML = [
        '<div><strong>状态：</strong>已保存连接，可直接使用</div>',
        '<div><strong>账号：</strong>' + escapeHtml(connection.account_name || '未命名连接') + '</div>',
        '<div><strong>当前页：</strong>' + escapeHtml(session.page_title || connection.account_name || '') + '</div>',
        '<div><strong>收藏视频页：</strong>' + escapeHtml(pageUrl) + '</div>',
        '<div><strong>最近检测：</strong>' + escapeHtml(connection.last_checked_at || '') + '</div>',
      ].join('');
    }

    function renderCurrentConnection() {
      const el = $('currentConnection');
      if (!el) return;
      const current = getCurrentConnection();
      if (!current) {
        el.textContent = '当前还没有选中的连接。';
        return;
      }
      const session = current.session_payload || {};
      el.innerHTML = [
        '<div><strong>当前连接：</strong>' + escapeHtml(current.account_name || '未命名连接') + ' #' + escapeHtml(String(current.id || '')) + '</div>',
        '<div><strong>收藏视频页地址：</strong>' + escapeHtml(session.page_url || defaultTargetUrl) + '</div>',
      ].join('');
    }

    function renderConnections(connections) {
      const panel = $('connectionsPanel');
      if (!panel) return;
      state.connections = connections || [];
      if (!connections || !connections.length) {
        panel.innerHTML = '<div class="muted">还没有连接记录。</div>';
        return;
      }
      panel.innerHTML = connections.map((item) => {
        const session = item.session_payload || {};
        const active = Number(item.id) === Number(state.connectionId);
        return [
          '<div class="connection-card' + (active ? ' active' : '') + '">',
          '<h4>' + escapeHtml(item.account_name || '未命名连接') + (active ? ' <span style="font-size:13px;color:#e11d48;">当前连接</span>' : '') + '</h4>',
          '<div class="connection-meta">#' + escapeHtml(String(item.id || '')) + ' | ' + escapeHtml(item.status || '') + '</div>',
          '<div>收藏视频页：' + escapeHtml(session.page_url || defaultTargetUrl) + '</div>',
          '<div class="muted">最后检查：' + escapeHtml(item.last_checked_at || '') + '</div>',
          '<div class="button-row" style="margin-top:10px;">',
          '<button type="button" class="ghost" onclick="selectConnection(' + Number(item.id || 0) + ')">' + (active ? '当前连接' : '设为当前连接') + '</button>',
          '</div>',
          '</div>',
        ].join('');
      }).join('');
    }

    function renderPreviewSummary(result) {
      const el = $('previewSummary');
      if (!el) return;
      if (!result || result.status !== 'ok') {
        el.textContent = '还没有加载收藏统计。';
        $('btn-prev-page').disabled = true;
        $('btn-next-page').disabled = true;
        return;
      }
      const totalCount = Number(result.total_count || result.count || 0);
      const pageTotalCount = Number(result.page_total_count || totalCount || 0);
      const page = Number(result.page || 1);
      const pageSize = Number(result.page_size || state.previewPageSize || 20);
      const totalPages = Math.max(1, Number(result.total_pages || Math.ceil(Math.max(totalCount, 1) / Math.max(pageSize, 1))));
      el.textContent = '当前已识别 ' + String(totalCount) + ' 条，本页显示 ' + String(result.count || 0) + ' 条；页面显示总数 ' + String(pageTotalCount) + ' 条；第 ' + String(page) + ' / ' + String(totalPages) + ' 页。';
      $('btn-prev-page').disabled = !result.has_previous_page;
      $('btn-next-page').disabled = !result.has_next_page;
    }

    function renderEntries(entries, emptyText) {
      const panel = $('itemsPanel');
      if (!panel) return;
      if (!entries || !entries.length) {
        panel.innerHTML = '<div class="muted">' + escapeHtml(emptyText) + '</div>';
        return;
      }
      panel.innerHTML = entries.map((item) => {
        return [
          '<article class="entry-card">',
          '<h4>' + escapeHtml(item.title || '未命名条目') + '</h4>',
          '<div class="entry-meta">' + escapeHtml(item.author || '') + '</div>',
          '<div>' + escapeHtml(item.summary || item.content_text || '') + '</div>',
          item.url ? '<div class="muted" style="margin-top:6px;">' + escapeHtml(item.url) + '</div>' : '',
          '</article>',
        ].join('');
      }).join('');
    }

    function setButtonBusy(id, busy, busyLabel) {
      const el = $(id);
      if (!el) return;
      const idleLabel = el.dataset.idleLabel || el.textContent || '';
      if (!el.dataset.idleLabel) {
        el.dataset.idleLabel = idleLabel;
      }
      el.textContent = busy ? busyLabel : el.dataset.idleLabel;
      el.disabled = busy;
    }

    function setActionButtonStates() {
      const hasConnection = !!currentConnectionId();
      const previewReady = !!(state.itemsResult && state.itemsResult.status === 'ok');
      const canGoPrev = previewReady && !state.isPreviewLoading && !!state.itemsResult.has_previous_page;
      const canGoNext = previewReady && !state.isPreviewLoading && !!state.itemsResult.has_next_page;
      $('btn-refresh-items').disabled = !hasConnection || state.isPreviewLoading || state.isSyncing;
      $('btn-sync-items').disabled = !hasConnection || state.isPreviewLoading || state.isSyncing || !previewReady;
      $('btn-prev-page').disabled = !canGoPrev;
      $('btn-next-page').disabled = !canGoNext;
      $('btn-open-latest-items').disabled = !(state.syncResult && state.syncResult.items_page_url);
    }

    function renderSyncSummary(result) {
      const el = $('syncSummary');
      if (!el) return;
      if (!result) {
        el.textContent = '还没有同步结果。';
        return;
      }
      if (result.status !== 'ok') {
        el.textContent = result.message || result.error || '同步失败。';
        return;
      }
      el.textContent = '本次同步新增 ' + String(result.items_created || 0) + ' 条，跳过 ' + String(result.items_skipped || 0) + ' 条，共处理 ' + String(result.entries_seen || 0) + ' 条。';
    }

    function renderSyncResult(result) {
      state.syncResult = result || null;
      renderSyncSummary(result);
      setActionButtonStates();
      if (!result) return;
      if (result.status !== 'ok') {
        setNotice(result.message || result.error || '同步失败。', 'error');
        return;
      }
      setNotice('同步完成，已写入 ' + String(result.items_created || 0) + ' 条内容。', 'success');
    }

    function openItemsLibrary() {
      const target = (state.syncResult && state.syncResult.items_page_url) || '/items?platform=douyin&source_type=douyin_page_item';
      window.open(target, '_blank', 'noopener');
    }

    function openLatestSyncItems() {
      if (!state.syncResult || !state.syncResult.items_page_url) {
        return;
      }
      window.open(state.syncResult.items_page_url, '_blank', 'noopener');
    }

    async function requestJson(url, options) {
      const response = await fetch(url, options || {});
      const data = await response.json();
      if (!response.ok) {
        const message = data && data.detail ? data.detail : '请求失败';
        throw new Error(message);
      }
      return data;
    }

    async function loadConnections() {
      try {
        const data = await requestJson('/api/douyin/connections');
        renderConnections(data.connections || []);
        if (state.connectionId && !(data.connections || []).some((item) => Number(item.id) === Number(state.connectionId))) {
          state.connectionId = null;
        }
        if (!state.connectionId && data.connections && data.connections.length) {
          setConnectionId(data.connections[0].id);
        } else if (state.connectionId) {
          renderCurrentConnection();
          renderSavedConnectionStatus(getCurrentConnection());
        } else {
          renderCurrentConnection();
          renderSavedConnectionStatus(null);
        }
        setPill('step-list-status', (data.count || 0) > 0 ? '已加载' : '空列表', (data.count || 0) > 0 ? 'done' : '');
        setActionButtonStates();
        setOutput(data);
      } catch (error) {
        setOutput(String(error));
        setNotice(String(error), 'error');
      }
    }

    async function startLogin() {
      setNotice('正在启动登录浏览器，请稍候...', '');
      setOutput('正在启动登录浏览器...');
      setPill('step-login-status', '启动中', 'active');
      try {
        const browser = $('browserName').value || 'chrome';
        const data = await requestJson('/api/douyin/login/start', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ browser }),
        });
        state.browser = browser;
        state.startResult = data.start_result || data;
        renderBrowserInfo(state.startResult);
        setOutput(data);
        setNotice('登录浏览器已经打开，请在浏览器里完成登录。', 'success');
        setPill('step-login-status', '已启动', 'done');
        $('btn-check').disabled = false;
      } catch (error) {
        setOutput(String(error));
        setNotice(String(error), 'error');
        setPill('step-login-status', '启动失败', 'error');
      }
    }

    async function checkLogin() {
      setNotice('正在检测登录状态...', '');
      setOutput('正在检测登录状态...');
      setPill('step-login-status', '检测中', 'active');
      try {
        const targetUrl = saveTargetUrl();
        const data = await requestJson('/api/douyin/login/check', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ target_url: targetUrl }),
        });
        state.checkResult = data.login_result || data;
        renderCheckInfo(state.checkResult);
        setOutput(data);
        if (data.logged_in) {
          setPill('step-login-status', '已登录', 'done');
          if (data.connection && data.connection.id) {
            setConnectionId(data.connection.id);
          }
          renderConnections(data.connections || []);
          renderCurrentConnection();
          if (data.target_url) {
            $('favoritesTargetUrl').value = data.target_url;
            localStorage.setItem('cangshi_douyin_target_url', data.target_url);
          }
          state.previewPage = 1;
          state.itemsResult = null;
          setActionButtonStates();
          await loadFavoritesPreview(true);
          setNotice('已登录并自动进入收藏视频页。', 'success');
        } else {
          setNotice(data.login_result && data.login_result.error ? data.login_result.error : '当前还没有检测到登录状态。', 'error');
          setPill('step-login-status', '未登录', 'error');
        }
      } catch (error) {
        setOutput(String(error));
        setNotice(String(error), 'error');
        setPill('step-login-status', '检测失败', 'error');
      }
    }

    async function loadFavoritesPreview(forceRefresh) {
      const connectionId = currentConnectionId();
      if (!connectionId) {
        setNotice('请先登录并保存连接。', 'error');
        return;
      }
      state.isPreviewLoading = true;
      setActionButtonStates();
      setButtonBusy('btn-refresh-items', true, '刷新中...');
      setNotice(forceRefresh ? '正在重新抓取收藏视频，请稍候...' : '正在切换预览页...', '');
      setOutput(forceRefresh ? '正在刷新收藏视频预览...' : '正在切换收藏视频预览页...');
      setPill('step-preview-status', forceRefresh ? '刷新中' : '切页中', 'active');
      try {
        const refreshFlag = forceRefresh ? 'true' : 'false';
        const data = await requestJson(`/api/douyin/connections/${connectionId}/current-page/items?page=${state.previewPage}&page_size=${state.previewPageSize}&refresh=${refreshFlag}`);
        state.itemsResult = data;
        state.previewPage = Number(data.page || 1);
        renderEntries(data.items || [], '当前这一页没有可展示的收藏视频。');
        renderPreviewSummary(data);
        renderCurrentConnection();
        renderSyncSummary(state.syncResult);
        setOutput(data);
        setPill('step-preview-status', '已加载', 'done');
        if (forceRefresh) {
          setNotice('收藏视频预览已刷新。', 'success');
        } else {
          setNotice('', '');
        }
      } catch (error) {
        setOutput(String(error));
        setNotice(String(error), 'error');
        setPill('step-preview-status', '加载失败', 'error');
      } finally {
        state.isPreviewLoading = false;
        setButtonBusy('btn-refresh-items', false, '刷新中...');
        setActionButtonStates();
      }
    }

    async function syncPageItems() {
      const connectionId = currentConnectionId();
      if (!connectionId) {
        setNotice('请先登录并保存连接。', 'error');
        return;
      }
      state.isSyncing = true;
      setActionButtonStates();
      setButtonBusy('btn-sync-items', true, '同步中...');
      renderSyncSummary({ status: 'running', message: '正在同步到内容库，请稍候...' });
      setNotice('正在把当前收藏视频写入内容库，请稍候...', '');
      setOutput('正在同步收藏视频...');
      setPill('step-preview-status', '同步中', 'active');
      try {
        const data = await requestJson(`/api/douyin/connections/${connectionId}/current-page/sync-items`, {
          method: 'POST',
        });
        setOutput(data);
        renderSyncResult(data);
        setPill('step-preview-status', '已同步', 'done');
      } catch (error) {
        setOutput(String(error));
        setNotice(String(error), 'error');
        renderSyncSummary({ status: 'error', error: String(error) });
        setPill('step-preview-status', '同步失败', 'error');
      } finally {
        state.isSyncing = false;
        setButtonBusy('btn-sync-items', false, '同步中...');
        setActionButtonStates();
      }
    }

    async function changePreviewPage(delta) {
      if (state.isPreviewLoading) {
        return;
      }
      const currentPage = Number(state.previewPage || 1);
      const nextPage = Math.max(1, currentPage + Number(delta || 0));
      if (nextPage === currentPage) {
        return;
      }
      if (delta < 0 && state.itemsResult && !state.itemsResult.has_previous_page) {
        return;
      }
      if (delta > 0 && state.itemsResult && !state.itemsResult.has_next_page) {
        return;
      }
      state.previewPage = nextPage;
      await loadFavoritesPreview(false);
    }

    async function selectConnection(connectionId) {
      setConnectionId(connectionId);
      state.previewPage = 1;
      state.itemsResult = null;
      state.syncResult = null;
      setActionButtonStates();
      setNotice('已切换当前连接，正在刷新这条连接的收藏视频。', 'success');
      await loadFavoritesPreview(true);
    }

    window.addEventListener('DOMContentLoaded', () => {
      loadSavedTargetUrl();
      loadConnections();
      renderPreviewSummary(null);
      renderSyncSummary(null);
      setActionButtonStates();
    });
  </script>
</body>
</html>"""




