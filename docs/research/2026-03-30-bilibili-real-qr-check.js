const fs = require('fs');
const vm = require('vm');
const lib = fs.readFileSync('docs/research/2026-03-30-bilibili-qrcode-asset-live.js', 'utf8');
const app = fs.readFileSync('docs/research/2026-03-30-bilibili-wizard-live.js', 'utf8');
const elements = new Map();
function getNode(id) {
  if (elements.has(id)) return elements.get(id);
  const node = {
    id,
    textContent: '',
    innerHTML: '',
    value: '',
    href: '',
    style: {},
    disabled: false,
    dataset: {},
    className: '',
    classList: { add() {}, remove() {} },
    addEventListener() {},
    removeAttribute(name) { if (name === 'href') this.href = ''; },
  };
  elements.set(id, node);
  return node;
}
const document = { getElementById: getNode };
const fetch = async () => ({ ok: true, statusText: 'OK', async text() { return '{"connections":[]}'; } });
const context = { console, document, fetch, window: { location: { href: '' } } };
vm.createContext(context);
vm.runInContext(lib, context);
vm.runInContext(app, context);
(async () => {
  await new Promise((resolve) => setTimeout(resolve, 0));
  context.renderQrCode('https://passport.bilibili.com/h5-app/passport/login/scan?navhide=1&foo=bar');
  const html = document.getElementById('qrcodeImage').innerHTML;
  const hint = document.getElementById('qrcodeHint').textContent;
  if (!html.includes('<svg')) throw new Error('svg_not_rendered');
  if (!hint.includes('B 站 App')) throw new Error('hint_not_updated');
  console.log('real_qr_render_ok');
})().catch((error) => { console.error(error.stack || String(error)); process.exit(1); });
