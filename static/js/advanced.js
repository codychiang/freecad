// 進階編輯：指令搜尋、跨專案剪貼、對齊與分佈、批次改尺寸、尺寸方案、干涉檢查、版本紀錄、拖曳調值
import { h, ic, toast, modal, menu, ask, fmt } from './ui.js';
import { S, api, apiJson, node, roots, consumed, commit, newId, uniqueName, select, load } from './store.js';
import { TYPES } from './schema.js';
import { withProgress } from './progress.js';
import { catalog, partDefaults, partSpec } from './library.js';
import { mates } from './automate.js';
import { copyJoints } from './joints.js';

const r3 = v => Math.round(v * 1e4) / 1e4;
const clone = o => JSON.parse(JSON.stringify(o));
/** 座標加上位移；原本是算式就保留算式 */
export const shift = (v, d) => Math.abs(d) < 1e-6 ? v : typeof v === 'string' && isNaN(+v) ? `${v} ${d < 0 ? '-' : '+'} ${r3(Math.abs(d))}` : r3(+(v || 0) + d);

// ---------- 剪貼簿 ----------
let clip = null;
const WORD = /[A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff]*/g;
export function copy(ids, tree) {
  ids = ids.filter(i => !consumed().has(i)); if (!ids.length) { toast('請選取頂層物件再複製'); return false; }
  const all = new Set(); ids.forEach(i => tree(i, all)); const nodes = S.doc.nodes.filter(n => all.has(n.id)), need = new Set(), P = new Map(S.doc.params.map(p => [p.name, p]));
  const scan = t => { for (const w of String(t).match(WORD) || []) if (P.has(w) && !need.has(w)) { need.add(w); scan(P.get(w).expr); } };
  JSON.stringify(nodes, (k, v) => { if (typeof v === 'string' && !['name', 'id', 'type'].includes(k)) scan(v); return v; });
  clip = clone({ ids, nodes, joints: (S.doc.joints || []).filter(j => all.has(j.a) && all.has(j.b)), params: S.doc.params.filter(p => need.has(p.name)) }); toast(`已複製 ${ids.length} 個物件，可貼到其他專案`, 'ok'); return true;
}
export function paste() {
  if (!clip) { toast('剪貼簿是空的，請先選取物件按 Ctrl+C'); return; }
  const c = clone(clip), map = Object.fromEntries(c.nodes.map((n, i) => [n.id, newId() + i])), have = new Map(S.doc.params.map(p => [p.name, String(p.expr)])), diff = c.params.filter(p => have.has(p.name) && have.get(p.name) !== String(p.expr)).map(p => p.name);
  commit(d => {
    d.params.push(...c.params.filter(p => !have.has(p.name)));
    for (const n of c.nodes) { const top = clip.ids.includes(n.id); n.id = map[n.id]; if (n.glue) n.glue = n.glue + '-' + map[c.nodes[0].id]; n.in = (n.in || []).map(i => map[i]).filter(Boolean); if (n.p?.ref?.node) { if (map[n.p.ref.node]) n.p.ref.node = map[n.p.ref.node]; } for (const r of n.p?.refs || []) if (map[r.node]) r.node = map[r.node]; if (top) n.name = uniqueName(n.name); d.nodes.push(n); }
    if (c.joints?.length) d.joints = [...(d.joints || []), ...copyJoints(c.joints, map)];
    (S.fresh ||= []).push(clip.ids.map(i => map[i])); // 重建後自動移到旁邊空位
  });
  select(clip.ids.map(i => ({ id: map[i] }))); toast(diff.length ? `已貼上。同名變數沿用目前專案的值：${diff.slice(0, 3).join('、')}` : '已貼上', 'ok');
}

// ---------- 對齊與分佈 ----------
/** 由 app.js 接上：對齊後會重疊的零件要往哪裡移開 */
export const hooks = { arrange: sets => sets.map(() => null) };
export function alignPanel(ids, vp) {
  ids = ids.filter(i => node(i)?.type !== 'sketch' && !consumed().has(i)); if (!ids.length) return [];
  const span = (i, a) => { const b = vp.box([i]); return b.isEmpty() ? null : [b.min[a], b.max[a]]; };
  const go = (f, note) => {
    const mv = f(); if (!mv?.length) return; const own = new Set(mv.map(q => q[0])), seen = new Set(), sets = mv.map(([i, a, d]) => [[i, ...mates(i).filter(j => !own.has(j))].filter(j => !seen.has(j) && seen.add(j)), a, d]);
    const off = hooks.arrange(sets.map(([l, a, d]) => [l, a, d]), 'xyz'.indexOf(mv[0][1])), aside = sets.flatMap(([l], k) => off[k] ? l.map(i => [i, 'xyz'[off[k][0]], off[k][1]]) : []);
    const put = list => commit(() => { for (const [i, a, d] of list) { const n = node(i); if (!n) continue; const k = 'xyz'.indexOf(a); n.pos ||= [0, 0, 0]; n.pos[k] = shift(n.pos[k], d); if (n.motion && n.motion.kind !== 'slide') n.motion['c' + a] = shift(n.motion['c' + a] ?? 0, d); } });
    put([...sets.flatMap(([l, a, d]) => l.map(i => [i, a, d])), ...aside]); const doc = S.doc;
    document.querySelector('.toast.aside')?.remove(); if (aside.length) toast(`${note}，並往旁邊移開，避免重疊`, 'ok aside', { label: '仍要重疊', run: () => { if (S.doc === doc) put(aside.map(([i, a, d]) => [i, a, -d])); } }); else toast(note, 'ok');
  };
  const at = ([lo, hi], t) => lo + (hi - lo) * t, btn = (l, title, fn) => h('button', { class: 'btn sm', title, onclick: fn }, l);
  const row = a => h('div', { class: 'al' }, h('b', {}, a.toUpperCase()), ...[['最小', 0], ['中心', 0.5], ['最大', 1]].map(([l, t]) => btn(l, `${a.toUpperCase()} 向${l}對齊`, () => go(() => { const s = ids.map(i => [i, span(i, a)]).filter(q => q[1]), to = ids.length > 1 ? at(s[0][1], t) : 0; return s.slice(ids.length > 1 ? 1 : 0).map(([i, q]) => [i, a, to - at(q, t)]); }, ids.length > 1 ? `已對齊到「${node(ids[0]).name}」` : '已對齊到原點'))),
    ids.length > 2 && btn('等距', `${a.toUpperCase()} 向等距分佈`, () => go(() => { const s = ids.map(i => [i, span(i, a)]).filter(q => q[1]).sort((p, q) => at(p[1], 0.5) - at(q[1], 0.5)), c0 = at(s[0][1], 0.5), c1 = at(s.at(-1)[1], 0.5); return s.map(([i, q], k) => [i, a, c0 + (c1 - c0) * k / (s.length - 1) - at(q, 0.5)]); }, '已等距分佈')));
  return [h('div', { class: 'sec' }, '對齊'), h('p', { class: 'note', style: { marginTop: 0 } }, ids.length > 1 ? `以第一個選取的「${node(ids[0]).name}」為基準。` : '單一物件會對齊到原點；選取多個時以第一個為基準。'), ...['x', 'y', 'z'].map(row),
    h('div', { class: 'acts' }, btn('放到地面', '底部貼齊 Z = 0', () => go(() => ids.map(i => [i, span(i, 'z')]).filter(q => q[1]).map(([i, q]) => [i, 'z', -q[0]]), '已放到地面')))];
}

// ---------- 批次修改共同尺寸 ----------
export function batchPanel(ids, rerender) {
  const ns = ids.map(node), F = n => n.type === 'part' ? (partSpec(n.p.part)?.params || []).map(p => ({ k: p.key, l: p.label || p.name || p.key, t: p.type === 'num' || p.type === 'int' ? 'num' : p.type })) : TYPES[n.type].f;
  const lists = ns.map(n => new Map(F(n).filter(f => f.t === 'num' && (!f.w || f.w(n.p))).map(f => [f.k, f]))), same = [...lists[0]].filter(([k, f]) => lists.every(m => m.get(k)?.l === f.l)); if (ns.length < 2 || !same.length) return [];
  const apply = (k, t) => {
    t = t.trim(); if (!t) return; const m = t.match(/^([+\-*/])=\s*(.+)$/), bad = [];
    commit(() => { for (const n of ids.map(node)) { const v = n.p[k]; if (!m) { n.p[k] = isNaN(+t) ? t : +t; continue; } const fx = isNaN(+v) || isNaN(+m[2]); if (fx) n.p[k] = `(${v})${m[1]}(${m[2]})`; else { const x = { '+': +v + +m[2], '-': v - m[2], '*': v * m[2], '/': v / m[2] }[m[1]]; if (Number.isFinite(x)) n.p[k] = r3(x); else bad.push(n.name); } } });
    if (bad.length) toast('除數不可為 0', 'err'); rerender();
  };
  return [h('div', { class: 'sec' }, '共同尺寸'), ...same.map(([k, f]) => { const vs = [...new Set(ns.map(n => String(n.p[k] ?? f.d ?? '')))]; return h('div', { class: 'fld' }, h('label', { for: 'b-' + k }, f.l), h('input', { type: 'text', id: 'b-' + k, value: vs.length === 1 ? vs[0] : '', placeholder: vs.length > 1 ? '多個值' : '', onchange: e => apply(k, e.target.value) })); }), h('p', { class: 'note' }, '一次改全部。也可輸入 +=2、-=1、*=1.5 在各自的值上調整。')];
}

// ---------- 尺寸方案 ----------
export function schemes(anchor) {
  if (!S.doc.params.length) { toast('先新增設計變數，再把不同尺寸存成方案'); return; }
  const cs = S.doc.schemes || [], cur = () => Object.fromEntries(S.doc.params.map(p => [p.name, p.expr])), same = c => S.doc.params.every(p => !(p.name in c.values) || String(c.values[p.name]) === String(p.expr));
  menu(anchor, [...cs.map(c => ({ label: `套用「${c.name}」`, icon: same(c) ? 'check' : 'scale', run: () => { commit(d => d.params.forEach(p => { if (p.name in c.values) p.expr = c.values[p.name]; })); toast(`已套用「${c.name}」`, 'ok'); } })), cs.length > 0 && null,
    { label: '把目前尺寸存成方案…', icon: 'save', run: async () => { const name = await ask({ title: '儲存尺寸方案', value: `方案 ${cs.length + 1}`, ok: '儲存' }); if (name) { commit(d => { d.schemes = [...(d.schemes || []).filter(c => c.name !== name), { name, values: cur() }]; }); toast(`已儲存方案「${name}」`, 'ok'); } } },
    cs.length > 0 && { label: '刪除方案…', icon: 'trash', run: () => { const m = modal({ title: '刪除尺寸方案', body: h('div', { class: 'body' }, cs.map(c => h('div', { class: 'pickrow' }, h('span', {}, c.name), h('button', { class: 'btn sm', onclick: () => { commit(d => { d.schemes = d.schemes.filter(q => q.name !== c.name); }); m.close(); toast(`已刪除方案「${c.name}」`); } }, '刪除')))) }); } }].filter(x => x !== false));
}

// ---------- 干涉檢查 ----------
export async function interference() {
  if (roots().filter(n => n.type !== 'sketch' && n.visible !== false).length < 2) { toast('至少需要兩個顯示中的物件才能檢查干涉'); return; }
  try {
    const r = await withProgress('正在檢查零件干涉', () => apiJson('interference', { doc: { params: S.doc.params, nodes: S.doc.nodes } }));
    if (!r.pairs.length) { toast(`檢查了 ${r.count} 個零件，沒有互相重疊`, 'ok'); return; }
    const m = modal({ title: '干涉檢查', body: h('div', { class: 'body' }, h('p', { class: 'note', style: { marginTop: 0 } }, `${r.pairs.length} 組零件互相重疊。點選一組可在畫面上標示；螺紋咬合另外註明。`), r.pairs.map(p => h('button', { class: 'pickrow', onclick: () => { m.close(); select([...new Set([p.a, p.b])].map(id => ({ id }))); } }, h('span', {}, `${p.an} 與 ${p.bn}`), h('small', {}, `${fmt(p.v, 1)} mm³${p.thread ? '（螺紋咬合）' : ''}`)))) });
  } catch (e) { toast(e.message, 'err'); }
}

// ---------- 版本紀錄 ----------
export async function history(name, open) {
  let L; try { L = await apiJson(`history/${encodeURIComponent(name)}`); } catch (e) { toast(e.message, 'err'); return; }
  if (!L.length) { toast('還沒有舊版本。每次儲存都會保留前一版，最多 20 份。'); return; }
  const m = modal({ title: `版本紀錄：${name}`, body: h('div', { class: 'body' }, h('p', { class: 'note', style: { marginTop: 0 } }, '開啟舊版後需再按儲存，才會取代目前的檔案。'), L.map(v => h('div', { class: 'pickrow' }, h('span', {}, new Date(v.t * 1000).toLocaleString('zh-TW')), h('small', {}, `${v.count} 個特徵`), h('button', { class: 'btn sm', onclick: async () => { try { const d = await apiJson(`history/${encodeURIComponent(name)}?v=${encodeURIComponent(v.id)}`); m.close(); open(() => load(d, name, true)); } catch (e) { toast(e.message, 'err'); } } }, '開啟')))) });
}

// ---------- 拖曳調值 ----------
/** 在標籤或數值上左右拖曳調整數字；get 回傳數字才啟用 */
export function scrub(el, get, set) {
  el.classList.add('scrub'); el.title = [el.title, '左右拖曳調整（Shift ×10、Alt ×0.1）'].filter(Boolean).join('\n');
  el.addEventListener('pointerdown', e => {
    const v0 = get(); if (e.button || typeof v0 !== 'number' || !Number.isFinite(v0)) return; const x0 = e.clientX, unit = Number.isInteger(v0) ? 1 : 0.1; let on = false; e.preventDefault();
    const mv = q => { const dx = q.clientX - x0; if (!on && Math.abs(dx) < 4) return; on = true; document.body.classList.add('scrubbing'); set(r3(v0 + Math.round(dx / 5) * unit * (q.shiftKey ? 10 : q.altKey ? 0.1 : 1))); };
    const up = () => { removeEventListener('pointermove', mv); removeEventListener('pointerup', up); removeEventListener('pointercancel', up); document.body.classList.remove('scrubbing'); };
    addEventListener('pointermove', mv); addEventListener('pointerup', up); addEventListener('pointercancel', up);
  });
}

// ---------- 指令搜尋 ----------
export async function palette({ tools, openExample, insertPart }) {
  const inp = h('input', { type: 'text', placeholder: '輸入工具、零件、範例、物件或變數名稱', 'aria-label': '搜尋指令', autofocus: true, role: 'combobox', 'aria-expanded': 'true' }), list = h('div', { class: 'pal', role: 'listbox' });
  const m = modal({ title: '指令搜尋', cls: 'palette', body: h('div', { class: 'body' }, inp, list) }); let all = [...tools.map(t => ({ g: '工具', ...t })), ...S.doc.nodes.map(n => ({ g: '物件', l: n.name, i: n.type, run: () => select([{ id: n.id }]) })), ...S.doc.params.map((p, i) => ({ g: '變數', l: p.name, s: String(p.expr), i: 'text', run: () => { const q = document.querySelectorAll('#vars .var')[i]?.querySelectorAll('input')[1]; q?.focus(); q?.select(); } }))], hits = [], at = 0;
  const go = q => { m.close(); q?.run(); };
  const draw = () => {
    const w = inp.value.trim().toLowerCase().split(/\s+/).filter(Boolean); hits = all.filter(q => w.every(t => `${q.l} ${q.s || ''} ${q.x || ''}`.toLowerCase().includes(t))); if (w.length) hits.sort((a, b) => !a.l.toLowerCase().startsWith(w[0]) - !b.l.toLowerCase().startsWith(w[0])); hits = hits.slice(0, 40); at = Math.min(at, Math.max(0, hits.length - 1));
    list.replaceChildren(...(hits.length ? hits.map((q, i) => h('button', { class: i === at ? 'on' : '', role: 'option', 'aria-selected': String(i === at), tabIndex: -1, onclick: () => go(q) }, ic(q.i || 'select'), h('span', {}, q.l), q.s && h('small', {}, q.s), h('em', {}, q.g))) : [h('p', { class: 'none' }, '找不到符合的項目')])); list.children[at]?.scrollIntoView?.({ block: 'nearest' });
  };
  inp.addEventListener('input', () => { at = 0; draw(); }); inp.addEventListener('keydown', e => { if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); at = (at + (e.key === 'ArrowDown' ? 1 : -1) + hits.length) % (hits.length || 1); draw(); } if (e.key === 'Enter') { e.preventDefault(); if (hits.length) go(hits[at]); } }); draw(); inp.focus();
  try { const [c, p] = await Promise.all([catalog(), apiJson('projects')]); all = [...all, ...c.parts.map(q => ({ g: '零件', l: q.name, s: q.std || '', x: q.tags || q.kw || '', i: 'part', run: () => insertPart(q, partDefaults(q)) })), ...p.examples.map(e => ({ g: '範例', l: e.title, s: e.cat, i: 'open', run: () => openExample(e) }))]; draw(); } catch { /* 只搜尋工具與物件 */ }
}
