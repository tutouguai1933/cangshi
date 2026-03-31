
    const state = {
      connectionId: 0,
      collectionId: 0,
      qrcodeKey: '',
      itemsPageUrl: '/items?platform=bilibili&source_type=bilibili_favorite_video',
      account: null,
      collections: [],
      previewVideos: [],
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
      document.getElementById('collectionsPanel').innerHTML = '<div class="muted">加载完成后，这里会显示收藏夹列表。</div>';
      setEnabled('btn-load-connection', true);
      setEnabled('btn-sync-collections', Boolean(state.connectionId));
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
        image.innerHTML = '<div class="muted" style="padding:16px; text-align:center;">二维码生成失败，请改用下方链接。</div>';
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
        return;
      }
      root.innerHTML = collections.map((item) => {
        const selected = Number(item.id) === Number(state.collectionId) ? ' selected' : '';
        const latestJob = item.latest_job;
        const latest = latestJob
          ? '最近同步：' + escapeHtml(latestJob.status) + ' ' + escapeHtml((latestJob.processed_count ?? 0) + '/' + (latestJob.total_count ?? 0))
          : '还没有同步记录';
        return `
          <div class="collection-card${selected}">
            <h4>${escapeHtml(item.name || '未命名收藏夹')}</h4>
            <div class="meta">本地 ID：${escapeHtml(item.id)} | B 站 ID：${escapeHtml(item.external_id || '')}</div>
            <div class="meta">数量：${escapeHtml(item.item_count ?? 0)} | 状态：${escapeHtml(item.sync_status || 'unknown')}</div>
            <div class="meta">${latest}</div>
            <button type="button" class="ghost" onclick="selectCollection(${Number(item.id)})">选择这个收藏夹</button>
          </div>
        `;
      }).join('');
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
      if (!data || !data.job) {
        root.innerHTML = '<div class="muted">同步完成后，这里会显示结果摘要。</div>';
        setEnabled('btn-open-items', false);
        return;
      }
      const items = Array.isArray(data?.recent_items) ? data.recent_items : [];
      const pageUrl = data?.items_page_url || state.itemsPageUrl || '/items';
      state.itemsPageUrl = pageUrl;
      setEnabled('btn-open-items', true);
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
          <div class="summary-card"><div class="muted">任务状态</div><strong>${escapeHtml(data.job.status || 'unknown')}</strong></div>
        </div>
        <div class="meta">任务 #${escapeHtml(data.job.id)} | ${escapeHtml(data.job.processed_count ?? 0)}/${escapeHtml(data.job.total_count ?? 0)}</div>
        <div style="margin: 10px 0 14px;"><a href="${escapeHtml(pageUrl)}">去内容库看全部 B 站视频</a></div>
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
      window.location.href = state.itemsPageUrl || '/items';
    }

    document.getElementById('cookieInput').addEventListener('input', syncSaveButtonState);
    syncSaveButtonState();
    loadLatestConnection();
  