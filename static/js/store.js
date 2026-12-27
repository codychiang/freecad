// 文件狀態、復原/重做、與後端重建
import { toast } from './ui.js';
import { withProgress } from './progress.js';
export const S = {
  doc: { name: '未命名零件', params: [], nodes: [] },
  res: { nodes: {}, params: {}, paramErrors: {} },
  sel: [],            // [{id, sub?:{kind,i,h,m,info}}]
  file: null, dirty: false, extraShow: () => [],
};
const listeners = { change: [], result: [], busy: [], select: [] };
export const on = (ev, fn) => listeners[ev].push(fn);
export const emit = (ev, a) => listeners[ev].forEach(f => f(a));

export async function api(path, body, method) {
  let r;
  try {
    r = await fetch('api/' + path, body === undefined && !method ? {} : { method: method || 'POST', headers: { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch { throw new Error('無法連線到 EasyCAD 服務，請確認程式仍在執行'); }
  if (!r.ok) { const e = await r.json().catch(() => ({})); throw Object.assign(new Error(e.error || `錯誤 ${r.status}`), { status: r.status, data: e }); }
  return r;
}
export const apiJson = async (...a) => (await api(...a)).json();

export const node = id => S.doc.nodes.find(n => n.id === id);
export const layers = () => S.doc.layers || [];
export const layerOf = id => layers().find(l => l.id === id);
export const isVisible = n => !!n && n.visible !== false && (!n.layer || layerOf(n.layer)?.visible !== false);
export const isLocked = n => !!(n?.layer && layerOf(n.layer)?.locked);
export const consumed = () => new Set(S.doc.nodes.flatMap(n => n.in || []));
export const roots = () => { const c = consumed(); return S.doc.nodes.filter(n => !c.has(n.id)); };
export const parentsOf = id => S.doc.nodes.filter(n => (n.in || []).includes(id));
export function rootOf(id) { for (let g = 0; g < 99; g++) { const p = parentsOf(id)[0]; if (!p) return id; id = p.id; } return id; }
export const newId = () => { let i; do i = 'n' + Math.random().toString(36).slice(2, 8); while (node(i)); return i; };
export function uniqueName(base) {
  const used = new Set(S.doc.nodes.map(n => n.name));
  if (!used.has(base)) return base;
  let i = 2; while (used.has(`${base} ${i}`)) i++;
  return `${base} ${i}`;
}

let undo = [], redo = [], lastKey = null, lastT = 0;
const snap = () => JSON.stringify(S.doc);
/** 修改文件。key 相同且間隔短的連續修改會合併成一步。 */
export function commit(fn, key) {
  const before = snap();
  fn(S.doc);
  if (snap() === before) return;
  const now = Date.now();
  if (!(key && key === lastKey && now - lastT < 1200)) { undo.push(before); if (undo.length > 150) undo.shift(); }
  lastKey = key; lastT = now; redo = [];
  S.dirty = true;
  changed();
}
/** 延續上一步的修改（例如跟著動的零件），不另外佔一步復原 */
export function amend(fn) { fn(S.doc); S.dirty = true; changed(); }
function changed() { S.sel = S.sel.filter(s => node(s.id)); emit('change'); rebuild(); }
export const canUndo = () => undo.length > 0, canRedo = () => redo.length > 0;
export function doUndo() { if (!undo.length) return; redo.push(snap()); S.doc = JSON.parse(undo.pop()); lastKey = null; S.dirty = true; changed(); }
export function doRedo() { if (!redo.length) return; undo.push(snap()); S.doc = JSON.parse(redo.pop()); lastKey = null; S.dirty = true; changed(); }
export function load(doc, file = null, dirty = false) {
  S.doc = { name: '未命名零件', params: [], nodes: [], ...doc };
  S.sel = []; undo = []; redo = []; S.file = file; S.dirty = dirty; S.fit = true;
  changed(); emit('select');
}

let seq = 0, timer = null, running = false, again = false;
export function rebuild(delay = 90) { clearTimeout(timer); timer = setTimeout(run, delay); }
export const building = () => !!timer || running; // 尚有未完成的重建
const run = () => { timer = null; return withProgress('', work); };
async function work() {
  if (running) { again = true; return; }
  running = true;
  const my = ++seq, spin = setTimeout(() => emit('busy', true), 250);
  try {
    const show = [...roots().filter(n => isVisible(n)).map(n => n.id), ...S.extraShow()];
    const r = await apiJson('rebuild', { doc: { params: S.doc.params, nodes: S.doc.nodes }, show });
    if (my === seq && !again) { S.res = r; await Promise.all(listeners.result.map(f => f(r))); }
  } catch (e) { toast(e.message, 'err'); }
  clearTimeout(spin); emit('busy', false); running = false;
  if (again) { again = false; run(); }
}
let saveT; on('change', () => { clearTimeout(saveT); saveT = setTimeout(() => api('autosave', { doc: S.doc, file: S.file, dirty: S.dirty }, 'PUT').catch(() => {}), 1500); });

export const isSolid = id => { const n = node(id); return !!n && n.type !== 'sketch'; };
export function select(list) { S.sel = list; emit('select'); }
