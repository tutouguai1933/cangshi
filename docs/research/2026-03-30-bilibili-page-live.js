
    function escapeHtml(value) {
      return String(value ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
    }

    function setOutput(value) {
      const text = typeof value === 'string' ? value : JSON.stringify(value, null, 2);
      document.getElementById('output').textContent = text;
    }

    function renderQrCode(qrcodeUrl) {
      const image = document.getElementById('qrcodeImage');
      const hint = document.getElementById('qrcodeHint');
      const link = document.getElementById('qrcodeLink');
      if (!qrcodeUrl) {
        image.removeAttribute('src');
        hint.textContent = '????????????????';
        link.style.display = 'none';
        link.removeAttribute('href');
        return;
      }
      image.src = 'https://api.qrserver.com/v1/create-qr-code/?size=280x280&data=' + encodeURIComponent(qrcodeUrl);
      hint.textContent = '???? B ? App ????????';
      link.href = qrcodeUrl;
      link.style.display = 'inline';
    }

    function cookieHeader() {
      return document.getElementById('cookieInput').value.trim();
    }

    function currentConnectionId() {
      return document.getElementById('connectionId').value.trim();
    }

    function currentCollectionId() {
      return document.getElementById('collectionId').value.trim();
    }

    function selectCollection(id) {
      document.getElementById('collectionId').value = String(id);
    }

    function renderCollections(data) {
      const root = document.getElementById('collectionList');
      const collections = Array.isArray(data?.collections) ? data.collections : [];
      if (collections.length === 0) {
        root.innerHTML = '<p class="muted">当前还没有本地收藏夹记录。</p>';
        return;
      }
      root.innerHTML = collections.map((item) => {
        const latestJob = item.latest_job;
        const latestJobText = latestJob
          ? '最近任务 #' + latestJob.id + ' | ' + latestJob.status + ' | ' + (latestJob.processed_count ?? 0) + '/' + (latestJob.total_count ?? 0)
          : '还没有视频同步任务';
        return `
          <div class="mini-card">
            <h3>${escapeHtml(item.name || '未命名收藏夹')}</h3>
            <div class="meta">本地 ID: ${escapeHtml(item.id)} | B 站 ID: ${escapeHtml(item.external_id || '')}</div>
            <div class="meta">内容数: ${escapeHtml(item.item_count ?? 0)} | 状态: ${escapeHtml(item.sync_status || 'unknown')}</div>
            <div class="meta">${escapeHtml(latestJobText)}</div>
            <button type="button" class="ghost" onclick="selectCollection(${Number(item.id)})">选择这个收藏夹</button>
          </div>
        `;
      }).join('');
    }

    function renderSyncSummary(data) {
      const root = document.getElementById('syncSummary');
      if (!data || !data.job) {
        root.innerHTML = '<p class="muted">还没有同步结果。</p>';
        return;
      }
      const items = Array.isArray(data.recent_items) ? data.recent_items : [];
      const itemLinks = items.length > 0
        ? `<div class="list">${items.map((item) => `
            <div class="mini-card">
              <h3><a href="${escapeHtml(item.detail_url)}">${escapeHtml(item.title || '未命名内容')}</a></h3>
              <div class="meta">#${escapeHtml(item.id)} | ${escapeHtml(item.author || '未知作者')}</div>
              <div><a href="${escapeHtml(item.url)}" target="_blank" rel="noreferrer">打开原视频</a></div>
            </div>
          `).join('')}</div>`
        : '<p class="muted">这次没有新增内容，通常表示这些视频已经同步过了。</p>';
      root.innerHTML = `
        <div class="summary-grid">
          <div class="summary-box"><div class="muted">新增</div><strong>${escapeHtml(data.items_created ?? 0)}</strong></div>
          <div class="summary-box"><div class="muted">跳过</div><strong>${escapeHtml(data.items_skipped ?? 0)}</strong></div>
          <div class="summary-box"><div class="muted">总视频数</div><strong>${escapeHtml(data.videos_total ?? data.videos_seen ?? 0)}</strong></div>
          <div class="summary-box"><div class="muted">任务状态</div><strong>${escapeHtml(data.job.status || 'unknown')}</strong></div>
        </div>
        <p class="meta">任务 #${escapeHtml(data.job.id)} | ${escapeHtml(data.job.processed_count ?? 0)}/${escapeHtml(data.job.total_count ?? 0)} | ${escapeHtml(data.job.finished_at || data.job.updated_at || '')}</p>
        <p><a href="${escapeHtml(data.items_overview_url || data.items_page_url || '/items')}">去内容列表看全部 B 站视频</a></p>
        ${itemLinks}
      `;
    }

    async function readJson(response) {
      const text = await response.text();
      try {
        return text ? JSON.parse(text) : {};
      } catch (error) {
        return { status: 'error', error: String(error), raw: text };
      }
    }

    async function generateQrcode() {
      const response = await fetch('/api/bilibili/qrcode');
      const data = await readJson(response);
      if (data && data.qrcode_key) {
        document.getElementById('qrcodeKey').value = data.qrcode_key;
      }
      renderQrCode(data?.qrcode_url || '');
      setOutput(data);
    }

    async function pollStatus() {
      const key = document.getElementById('qrcodeKey').value.trim();
      if (!key) {
        setOutput({ error: '请先生成二维码 Key' });
        return;
      }
      const response = await fetch('/api/bilibili/qrcode/' + encodeURIComponent(key) + '/poll');
      const data = await readJson(response);
      if (data && data.cookies) {
        document.getElementById('cookieInput').value = [
          data.cookies.SESSDATA ? 'SESSDATA=' + data.cookies.SESSDATA : '',
          data.cookies.bili_jct ? 'bili_jct=' + data.cookies.bili_jct : '',
          data.cookies.DedeUserID ? 'DedeUserID=' + data.cookies.DedeUserID : ''
        ].filter(Boolean).join('; ');
      }
      setOutput(data);
    }

    async function saveConnection() {
      const response = await fetch('/api/bilibili/connections', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ cookie: cookieHeader() })
      });
      const data = await readJson(response);
      if (data && data.connection && data.connection.id) {
        document.getElementById('connectionId').value = String(data.connection.id);
      }
      setOutput(data);
    }

    async function loadConnections() {
      const response = await fetch('/api/bilibili/connections');
      setOutput(await readJson(response));
    }

    async function getUserInfo() {
      const response = await fetch('/api/bilibili/me', {
        headers: { 'X-Bilibili-Cookie': cookieHeader() }
      });
      setOutput(await readJson(response));
    }

    async function loadFavorites() {
      const connectionId = currentConnectionId();
      if (!connectionId) {
        setOutput({ error: '请先填写连接 ID' });
        return;
      }
      const response = await fetch('/api/bilibili/connections/' + encodeURIComponent(connectionId) + '/favorites');
      setOutput(await readJson(response));
    }

    async function syncFavorites() {
      const connectionId = currentConnectionId();
      if (!connectionId) {
        setOutput({ error: '请先填写连接 ID' });
        return;
      }
      const response = await fetch('/api/bilibili/connections/' + encodeURIComponent(connectionId) + '/sync', { method: 'POST' });
      const data = await readJson(response);
      if (data && data.collections && data.collections.length > 0) {
        document.getElementById('collectionId').value = String(data.collections[0].id);
      }
      renderCollections(data);
      setOutput(data);
    }

    async function loadCollections() {
      const connectionId = currentConnectionId();
      if (!connectionId) {
        setOutput({ error: '请先填写连接 ID' });
        return;
      }
      const response = await fetch('/api/bilibili/connections/' + encodeURIComponent(connectionId) + '/collections');
      const data = await readJson(response);
      if (data && data.collections && data.collections.length > 0) {
        document.getElementById('collectionId').value = String(data.collections[0].id);
      }
      renderCollections(data);
      setOutput(data);
    }

    async function syncCollectionItems() {
      const collectionId = currentCollectionId();
      if (!collectionId) {
        setOutput({ error: '请先填写收藏夹 ID' });
        return;
      }
      const response = await fetch('/api/bilibili/collections/' + encodeURIComponent(collectionId) + '/sync-items', { method: 'POST' });
      const data = await readJson(response);
      renderSyncSummary(data);
      setOutput(data);
    }
  