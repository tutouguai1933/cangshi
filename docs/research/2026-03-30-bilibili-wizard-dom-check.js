const fs = require('fs');
const vm = require('vm');

const script = fs.readFileSync('docs/research/2026-03-30-bilibili-wizard-live.js', 'utf8');
const elements = new Map();

function makeElement(id) {
  const element = {
    id,
    textContent: '',
    innerHTML: '',
    value: '',
    href: '',
    style: {},
    disabled: false,
    dataset: {},
    className: '',
    attributes: {},
    classList: {
      _set: new Set(),
      add(...names) { names.forEach((n) => this._set.add(n)); },
      remove(...names) { names.forEach((n) => this._set.delete(n)); },
      contains(name) { return this._set.has(name); },
    },
    addEventListener() {},
    removeAttribute(name) { delete this.attributes[name]; if (name === 'href') this.href = ''; },
    setAttribute(name, value) { this.attributes[name] = value; if (name === 'href') this.href = value; },
  };
  elements.set(id, element);
  return element;
}

const document = {
  getElementById(id) {
    return elements.get(id) || makeElement(id);
  },
};

const fetchQueue = [];
async function fetchStub() {
  if (!fetchQueue.length) throw new Error('unexpected_fetch');
  return fetchQueue.shift();
}
function queueJson(ok, data) {
  fetchQueue.push({
    ok,
    statusText: ok ? 'OK' : 'ERR',
    async text() { return JSON.stringify(data); },
  });
}
queueJson(true, { connections: [] });

const context = {
  console,
  document,
  window: { location: { href: '' } },
  fetch: fetchStub,
  qrcode() {
    return {
      addData() {},
      make() {},
      createSvgTag() { return '<svg><rect width="1" height="1"></rect></svg>'; },
    };
  },
};
vm.createContext(context);
vm.runInContext(script, context);

(async () => {
  await new Promise((resolve) => setTimeout(resolve, 0));

  context.renderQrCode('https://example.com/scan');
  if (!document.getElementById('qrcodeImage').innerHTML.includes('<svg>')) throw new Error('qr_not_rendered');
  if (document.getElementById('qrcodeLink').style.display !== 'inline') throw new Error('qr_link_hidden');

  document.getElementById('cookieInput').value = 'SESSDATA=test';
  context.syncSaveButtonState();
  if (document.getElementById('btn-save').disabled) throw new Error('save_not_enabled');

  queueJson(true, { connections: [] });
  await context.loadLatestConnection();
  if (!document.getElementById('notice').textContent.includes('还没有已保存的 B 站连接')) throw new Error('empty_connection_notice_missing');

  queueJson(true, { connections: [{ id: 8, session_payload: { user: { uname: 'tester', mid: '1' } } }] });
  await context.loadLatestConnection();
  if (!document.getElementById('accountPanel').innerHTML.includes('tester')) throw new Error('account_not_rendered');
  if (document.getElementById('btn-sync-collections').disabled) throw new Error('collections_not_enabled');

  queueJson(true, { collections: [{ id: 11, name: '收藏夹A', external_id: 'fav-1', item_count: 3, sync_status: 'synced', latest_job: null }] });
  await context.syncFavorites();
  if (!document.getElementById('collectionsPanel').innerHTML.includes('收藏夹A')) throw new Error('collections_not_rendered');
  if (!document.getElementById('step-preview-status').textContent.includes('请选择一个收藏夹')) throw new Error('preview_not_unlocked');

  queueJson(true, { collection: { id: 11, name: '收藏夹A' }, videos: [{ title: '视频A', url: 'https://example.com/v/1', author: 'UP', saved_at: 'now', summary: '简介' }] });
  await context.selectCollection(11);
  if (!document.getElementById('videosPanel').innerHTML.includes('视频A')) throw new Error('preview_not_rendered');
  if (document.getElementById('btn-sync-items').disabled) throw new Error('sync_button_not_enabled');

  queueJson(true, { job: { id: 3, status: 'completed', processed_count: 1, total_count: 1 }, items_created: 1, items_skipped: 0, videos_total: 1, recent_items: [{ id: 9, title: '视频A', detail_url: '/items/9', url: 'https://example.com/v/1', author: 'UP' }], items_page_url: '/items?platform=bilibili' });
  await context.syncCollectionItems();
  if (!document.getElementById('syncSummary').innerHTML.includes('视频A')) throw new Error('sync_summary_not_rendered');
  if (document.getElementById('btn-open-items').disabled) throw new Error('open_items_not_enabled');

  console.log('wizard_dom_flow_ok');
})().catch((error) => {
  console.error(error.stack || error.message || String(error));
  process.exit(1);
});
