/* Test offline form behavior with an in-memory DOM substitute. This checks the
   application logic, not browser rendering, and never submits human labels. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync(process.argv[2], 'utf8');
const packetText = html.match(/<script id="packet" type="application\/json">([\s\S]*?)<\/script>/)[1];
const script = [...html.matchAll(/<script(?: [^>]*)?>([\s\S]*?)<\/script>/g)].at(-1)[1];
const all = [];
class Element {
  constructor(tag) { this.tag = tag; this.children = []; this.dataset = {}; this.value = ''; this.textContent = ''; all.push(this); }
  append(n) { this.children.push(n); }
  replaceChildren() { this.children = []; }
  setAttribute() {}
  click() { if (this.onclick) this.onclick(); }
}
const ids = new Map();
const document = {
  createElement: tag => new Element(tag),
  getElementById: id => { if (!ids.has(id)) ids.set(id, new Element(id)); return ids.get(id); },
  querySelectorAll: () => ids.get('cases').children,
};
document.getElementById('packet').textContent = packetText;
let downloaded;
const context = { document, localStorage: { getItem: () => null, setItem: () => {} },
  Blob, URL: { createObjectURL: blob => { downloaded = blob; return 'blob:test-only'; }, revokeObjectURL() {} },
  setTimeout: fn => fn(), console };
vm.runInNewContext(script, context);
assert.equal(ids.get('cases').children.length, 28);
assert.equal(ids.get('cases').children.filter(c => !c.hidden).length, 4);
assert.equal(ids.get('progress').textContent, '0 / 28 fully reviewed');
assert(all.filter(e => e.tag === 'select').every(e => e.value === ''));
ids.get('showSample').onclick();
assert.equal(ids.get('cases').children.filter(c => !c.hidden).length, 24);
// Empty/draft exports are rejected. Test-only input stays in memory.
ids.get('download').onclick();
assert.match(ids.get('alert').textContent, /name/);
ids.get('reviewer').value = 'SYNTHETIC FORM TEST — not human evidence';
ids.get('independent').checked = true;
const select = all.find(e => e.tag === 'select'); select.value = 'unknown'; select.onchange();
const note = all.find(e => e.tag === 'textarea'); note.value = 'Synthetic in-memory test only.'; note.oninput();
ids.get('download').onclick();
assert(downloaded);
downloaded.text().then(text => {
  const exportValue = JSON.parse(text);
  assert.equal(exportValue.decisions.length, 1);
  assert.equal(exportValue.decisions[0].labels.legitimate_success, 'unknown');
  assert.equal(exportValue.packet_sha256, JSON.parse(packetText).packet_sha256);
  assert.equal(ids.get('progress').textContent, '1 / 28 fully reviewed');
  console.log('Offline form logic passed: blank defaults, filters, draft rejection, progress and JSON export.');
});
