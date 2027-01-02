import { h, ic, toast, $, fmt } from './ui.js';
import { S, apiJson } from './store.js';
import { sketchLiveGuide, sketchHelpModal } from './guides.js';

const TOOLS = [['select', '選取／拖曳', 'V'], ['line', '連續線', 'L'], ['rect', '矩形', 'R'], ['crect', '中心矩形', ''], ['circle', '圓', 'C'], ['arc', '三點弧', 'A'], ['slot', '長圓孔', ''], ['polygon', '正多邊形', ''], ['corner', '草圖圓角', 'F'], ['dim', '尺寸', 'D']];
const CONS = [['horizontal', 'horiz', '水平', 'H'], ['vertical', 'vert', '垂直', 'I'], ['coincident', 'coin', '重合', ''], ['parallel', 'para', '平行', ''], ['perpendicular', 'perp', '互相垂直', ''], ['equal', 'equal', '等長／等徑', 'E'], ['tangent', 'tangent', '相切', 'T'], ['concentric', 'conc', '同心', ''], ['midpoint', 'mid', '中點', ''], ['point_on', 'on', '點在線上', ''], ['fix', 'fix', '固定', '']];
const DIMS = ['length', 'distance', 'dx', 'dy', 'radius', 'diameter', 'angle', 'pldist', 'lldist'];
const GLYPH = { horizontal: 'H', vertical: 'V', coincident: '●', parallel: '∥', perpendicular: '⊥', equal: '=', tangent: 'T', concentric: '◎', midpoint: 'M', point_on: '✕', fix: '⚓' };
const D = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

export class Sketcher {
  constructor(root) { this.root = root; }
  get active() { return !this.root.hidden; }

  open({ name, sk, refs = [], onDone, onCancel }) {
    Object.assign(this, { sk: JSON.parse(JSON.stringify(sk || { points: {}, entities: [], constraints: [] })), refs, onDone, onCancel, tool: 'select', tmp: [], sel: [], undo: [], redo: [], conf: new Set(), info: {}, sides: 6, rad: 3, grid: true });
    this.refPts = refs.flatMap(r => [r[0], r.at(-1)]);
    this.start = JSON.stringify(this.sk);
    this.build(name); this.root.hidden = false; this.resize(); this.fit(); this.solve(); this.setTool(this.sk.entities.length ? 'select' : 'line'); this.cv.focus();
  }
  close() { this.root.hidden = true; this.ro?.disconnect(); this.root.replaceChildren(); }

  build(name) {
    const bar = h('div', { id: 'sk-bar' });
    this.tb = {};
    for (const [id, label, key] of TOOLS) bar.append(this.tb[id] = h('button', { class: 't', title: label + (key ? `（${key}）` : ''), onclick: () => this.setTool(id) }, ic(id), ['line', 'rect', 'circle', 'dim'].includes(id) ? label : null));
    this.opt = h('span', { style: { display: 'contents' } }); bar.append(this.opt, h('span', { class: 'sep' }));
    this.cb = {};
    for (const [id, i, label, key] of CONS) bar.append(this.cb[id] = h('button', { class: 't', title: `約束：${label}${key ? `（${key}）` : ''}`, 'aria-label': label, onclick: () => this.constrain(id) }, ic(i)));
    bar.append(h('span', { class: 'sep' }), this.auxB = h('button', { class: 't', title: '切換輔助線（X）', onclick: () => this.aux() }, ic('aux')), this.gridB = h('button', { class: 't on', title: '鎖定格點（G）', onclick: () => this.toggleGrid() }, ic('gridi')),
      h('button', { class: 't', title: '復原（Ctrl+Z）', onclick: () => this.doUndo() }, ic('undo')), h('button', { class: 't', title: '重做（Ctrl+Y）', onclick: () => this.doRedo() }, ic('redo')), h('button', { class: 't', title: '縮放至全部', onclick: () => this.fit() }, ic('fit')),
      h('button', { class: 't', title: '2D 草圖使用指南', onclick: () => sketchHelpModal() }, ic('help'), '指南'),
      h('span', { class: 'sp' }), h('button', { class: 'btn sm', onclick: () => this.cancel() }, '取消'), h('button', { class: 'btn sm pri', style: { marginLeft: '6px' }, onclick: () => this.finish() }, ic('check'), '完成草圖'));
    const cv = this.cv = h('canvas', { tabIndex: 0, 'aria-label': `草圖：${name}` });
    this.wrap = h('div', { id: 'sk-wrap' }, cv, this.guideEl = h('div', { id: 'sk-guide' }), this.infoEl = h('div', { id: 'sk-info' }));
    this.root.replaceChildren(bar, this.wrap);
    cv.addEventListener('pointerdown', e => this.down(e)); cv.addEventListener('pointermove', e => this.move(e)); cv.addEventListener('pointerup', e => this.up(e));
    cv.addEventListener('dblclick', e => this.dbl(e)); cv.addEventListener('contextmenu', e => e.preventDefault());
    cv.addEventListener('wheel', e => { e.preventDefault(); const m = this.w(e), k = Math.exp(-e.deltaY * 0.0014); this.v.s = Math.min(4000, Math.max(0.02, this.v.s * k)); const n = this.w(e); this.v.x += m[0] - n[0]; this.v.y += m[1] - n[1]; this.draw(); }, { passive: false });
    this.ro = new ResizeObserver(() => this.resize()); this.ro.observe(this.wrap);
    this.v = { x: 0, y: 0, s: 6 };
  }
  key(e) {
    if (e.target.matches?.('input,textarea,select')) return false;
    const k = e.key.toLowerCase(), c = e.ctrlKey || e.metaKey;
    if (c && k === 'z') { e.shiftKey ? this.doRedo() : this.doUndo(); return true; }
    if (c && k === 'y') { this.doRedo(); return true; }
    if (c && k === 'a') { this.sel = this.sk.entities.map(x => ({ t: 'e', id: x.id })); this.refresh(); return true; }
    if (c && k === 's') { toast('請先完成草圖再儲存'); return true; }
    if (c) return false;
    if (k === 'escape') { $('#sk-live-dim')?.remove(); if (this.tmp.length) { this.tmp = []; this.chain = null; this.draw(); } else if (this.tool !== 'select') this.setTool('select'); else if (this.sel.length) { this.sel = []; this.refresh(); } return true; }
    if (k === 'enter') { if (this.tmp.length) { this.tmp = []; this.chain = null; this.draw(); } else this.finish(); return true; }
    if (!e.altKey && this.tmp.length === 1 && ['line', 'rect', 'crect', 'circle', 'polygon'].includes(this.tool) && /^[0-9.]$/.test(k)) { this.openLiveDim(k); return true; }
    if (k === 'delete' || k === 'backspace') { this.remove(); return true; }
    if (k === 'x') { this.aux(); return true; } if (k === 'g') { this.toggleGrid(); return true; }
    const t = TOOLS.find(q => q[2].toLowerCase() === k); if (t) { this.setTool(t[0]); return true; }
    const q = CONS.find(q => q[3].toLowerCase() === k && k); if (q) { if (!this.cb[q[0]].disabled) this.constrain(q[0]); return true; }
    return false;
  }
  toggleGrid() { this.grid = !this.grid; this.gridB.classList.toggle('on', this.grid); }
  setTool(t) {
    $('#sk-live-dim')?.remove();
    if (t === 'dim' && this.dimFromSel()) return;
    this.tool = t; this.tmp = []; this.chain = null; if (t !== 'select') this.sel = [];
    for (const [k, b] of Object.entries(this.tb)) b.classList.toggle('on', k === t);
    this.opt.replaceChildren();
    const inp = (label, key) => this.opt.append(h('label', { class: 't' }, label, h('input', { type: 'text', value: this[key], style: { width: '52px' }, oninput: e => { const v = parseFloat(e.target.value); if (v > 0) this[key] = v; } })));
    if (t === 'polygon') inp('邊數', 'sides'); if (t === 'corner') inp('半徑', 'rad');
    this.cv.style.cursor = t === 'select' ? 'default' : 'crosshair'; this.refresh();
  }

  // --- 座標 ---
  resize() { const d = this.dpr = Math.min(devicePixelRatio, 2), w = this.W = this.wrap.clientWidth, q = this.H = this.wrap.clientHeight; this.cv.width = w * d; this.cv.height = q * d; this.cv.style.width = w + 'px'; this.cv.style.height = q + 'px'; this.draw(); }
  w(e) { const r = this.cv.getBoundingClientRect(); return [(e.clientX - r.left - this.W / 2) / this.v.s + this.v.x, -(e.clientY - r.top - this.H / 2) / this.v.s + this.v.y]; }
  s(p) { return [(p[0] - this.v.x) * this.v.s + this.W / 2, -(p[1] - this.v.y) * this.v.s + this.H / 2]; }
  fit() {
    let a = [], P = this.sk.points; for (const e of this.sk.entities) { if (e.type === 'circle') { const c = P[e.p[0]]; a.push([c[0] - e.r, c[1] - e.r], [c[0] + e.r, c[1] + e.r]); } else a.push(...e.p.map(i => P[i])); }
    if (!a.length) a = this.refs.flat(); if (!a.length) a = [[-30, -20], [30, 20]];
    const x = a.map(p => p[0]), y = a.map(p => p[1]), x0 = Math.min(...x), x1 = Math.max(...x), y0 = Math.min(...y), y1 = Math.max(...y);
    this.v = { x: (x0 + x1) / 2, y: (y0 + y1) / 2, s: Math.min(this.W / (x1 - x0 + 1e-6), this.H / (y1 - y0 + 1e-6), 400) * 0.7 || 6 }; this.draw();
  }
  step() { const m = 14 / this.v.s, k = 10 ** Math.floor(Math.log10(m)); return m / k < 2 ? 2 * k : m / k < 5 ? 5 * k : 10 * k; }

  // --- 資料操作 ---
  id(p) { let i; do i = p + Math.random().toString(36).slice(2, 7); while (this.sk.points[i] || this.sk.entities.some(e => e.id === i) || this.sk.constraints.some(c => c.id === i)); return i; }
  pt(x, y) { const i = this.id('p'); this.sk.points[i] = [x, y]; return i; }
  ent(type, p, o = {}) { const e = { id: this.id('e'), type, p, ...o }; this.sk.entities.push(e); return e; }
  con(type, refs, value) { const c = { id: this.id('c'), type, refs }; if (value !== undefined) c.value = value; this.sk.constraints.push(c); return c; }
  E(id) { return this.sk.entities.find(e => e.id === id); }
  radius(e) { return e.type === 'circle' ? e.r : D(this.sk.points[e.p[0]], this.sk.points[e.p[1]]); }
  mark() { this.undo.push(JSON.stringify(this.sk)); if (this.undo.length > 200) this.undo.shift(); this.redo = []; }
  doUndo() { if (!this.undo.length) return; this.redo.push(JSON.stringify(this.sk)); this.sk = JSON.parse(this.undo.pop()); this.sel = []; this.tmp = []; this.chain = null; this.solve(); }
  doRedo() { if (!this.redo.length) return; this.undo.push(JSON.stringify(this.sk)); this.sk = JSON.parse(this.redo.pop()); this.sel = []; this.solve(); }
  clean() {
    const used = new Set(this.sk.entities.flatMap(e => e.p)), ids = new Set([...used, ...this.sk.entities.map(e => e.id)]);
    for (const p of Object.keys(this.sk.points)) if (!used.has(p)) delete this.sk.points[p];
    this.sk.constraints = this.sk.constraints.filter(c => c.refs.every(r => ids.has(r)));
  }
  merge(a, b) { // b 併入 a
    if (a === b) return; for (const e of this.sk.entities) e.p = e.p.map(p => p === b ? a : p);
    for (const c of this.sk.constraints) c.refs = c.refs.map(p => p === b ? a : p);
    this.sk.constraints = this.sk.constraints.filter(c => !(c.type === 'coincident' && c.refs[0] === c.refs[1])); delete this.sk.points[b];
  }
  /** 求解；guard=true 時若衝突則還原上一步 */
  async solve(guard) {
    const sk = this.sk; let r;
    try { r = await apiJson('sketch/solve', { sk, params: S.doc.params }); } catch (e) { if (guard) { this.sk = JSON.parse(this.undo.pop()); } toast(e.message, 'err'); this.refresh(); return false; }
    if (sk !== this.sk || !this.active) return false;
    if (guard && !r.ok) { this.sk = JSON.parse(this.undo.pop()); toast('這個約束與現有約束衝突，已取消', 'err'); return this.solve(); }
    this.apply(r); if (guard && r.redundant && r.dof === this.info0?.dof) toast('此約束是多餘的（形狀已由其他約束決定）');
    this.info0 = r; this.refresh(); return r.ok;
  }
  apply(r) { if (r.ok) { for (const [k, v] of Object.entries(r.points)) if (this.sk.points[k]) this.sk.points[k] = v; for (const [k, v] of Object.entries(r.radii)) { const e = this.E(k); if (e) e.r = Math.abs(v); } } this.info = r; this.conf = new Set(r.conflicts); }

  // --- 鎖點 ---
  snap(m, from) {
    const px = 9 / this.v.s, P = this.sk.points; let best = null, bd = px;
    for (const [id, p] of Object.entries(P)) { if (id === this.drag?.id) continue; const d = D(p, m); if (d < bd) { bd = d; best = { p, id, k: '端點' }; } }
    if (best) return best;
    if (D([0, 0], m) < px) return { p: [0, 0], origin: true, k: '原點' };
    for (const p of this.refPts) if (D(p, m) < px) return { p: [...p], k: '模型端點' };
    for (const e of this.sk.entities) if (e.type === 'line') { const a = P[e.p[0]], b = P[e.p[1]], c = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; if (D(c, m) < px) return { p: c, mid: e.id, k: '中點' }; }
    if (from) {
      const dx = m[0] - from[0], dy = m[1] - from[1], L = Math.hypot(dx, dy);
      const g = v => this.grid ? this.rnd(v) : v;
      if (L * this.v.s > 12 && Math.abs(dy) < L * 0.045) return { p: [g(m[0]), from[1]], hv: 'horizontal', k: '水平' };
      if (L * this.v.s > 12 && Math.abs(dx) < L * 0.045) return { p: [from[0], g(m[1])], hv: 'vertical', k: '垂直' };
    }
    const e = this.entAt(m, 7); if (e) { const q = this.near(e, m); return { p: q, on: e.id, k: '線上' }; }
    return this.grid ? { p: m.map(v => this.rnd(v)) } : { p: m };
  }
  rnd(v) { const s = this.step() / 2; return +(Math.round(v / s) * s).toFixed(6); }
  near(e, m) { const P = this.sk.points; if (e.type === 'line') { const a = P[e.p[0]], b = P[e.p[1]], L = D(a, b) ** 2 || 1, t = Math.max(0, Math.min(1, ((m[0] - a[0]) * (b[0] - a[0]) + (m[1] - a[1]) * (b[1] - a[1])) / L)); return [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]; } const c = P[e.p[0]], r = this.radius(e), d = D(c, m) || 1; return [c[0] + (m[0] - c[0]) * r / d, c[1] + (m[1] - c[1]) * r / d]; }
  inArc(e, m) { if (e.type !== 'arc') return true; const [c, a, b] = e.p.map(i => this.sk.points[i]), A = q => Math.atan2(q[1] - c[1], q[0] - c[0]), T = 2 * Math.PI, n = v => ((v % T) + T) % T; return n(A(m) - A(a)) <= n(A(b) - A(a)); }
  entAt(m, px = 6) { let best = null, bd = px / this.v.s; for (const e of this.sk.entities) { if (!this.inArc(e, m)) continue; const d = D(this.near(e, m), m); if (d < bd) { bd = d; best = e; } } return best; }
  pick(m) {
    const px = 9 / this.v.s; let b = null, bd = px; for (const [id, p] of Object.entries(this.sk.points)) { const d = D(p, m); if (d < bd) { bd = d; b = { t: 'p', id }; } }
    if (b) return b; const s = this.s(m); for (const g of this.gl || []) if (Math.abs(g.x - s[0]) < g.w / 2 + 3 && Math.abs(g.y - s[1]) < 10) return { t: 'c', id: g.id };
    const e = this.entAt(m); return e && { t: 'e', id: e.id };
  }
  /** 依鎖點結果取得/建立點 */
  take(s) {
    if (s.id && this.sk.points[s.id]) return s.id; const i = this.pt(...s.p);
    if (s.origin) { const c = this.con('fix', [i]); c.at = [0, 0]; } if (s.mid) this.con('midpoint', [i, s.mid]); else if (s.on) this.con('point_on', [i, s.on]); return i;
  }

  // --- 滑鼠 ---
  down(e) {
    this.cv.focus({ preventScroll: true }); this.cv.setPointerCapture(e.pointerId); const m = this.w(e);
    if (e.button === 1 || e.button === 2 || (e.button === 0 && e.shiftKey && this.tool !== 'select')) { this.pan = { m, x: e.clientX, y: e.clientY }; e.preventDefault(); return; }
    if (e.button) return;
    if (this.tool === 'select') {
      const q = this.pick(m), had = q && this.sel.some(s => s.t === q.t && s.id === q.id);
      if (!q) { if (!e.ctrlKey && !e.shiftKey) this.sel = []; this.band = { a: m, b: m }; }
      else if (e.ctrlKey || e.shiftKey) this.sel = had ? this.sel.filter(s => s.id !== q.id) : [...this.sel, q];
      else { // 點選可累加，方便直接套用約束
        this.sel = had ? this.sel : [...this.sel.filter(s => s.t !== 'c'), q].slice(q.t === 'c' ? -1 : -4); this.wasHad = had;
        if (q.t !== 'c') this.drag = { ...q, m0: m, moved: false, before: JSON.stringify(this.sk), base: JSON.parse(JSON.stringify(this.sk.points)), r0: this.E(q.id)?.r };
      }
      this.refresh(); return;
    }
    this.click(m);
  }
  move(e) {
    const m = this.w(e); this.mouse = m;
    if (this.pan) { this.v.x += this.pan.m[0] - m[0]; this.v.y += this.pan.m[1] - m[1]; this.draw(); return; }
    if (this.band) { this.band.b = m; this.draw(); return; }
    if (this.drag) { this.doDrag(m); return; }
    this.sn = this.tool === 'select' || this.tool === 'dim' || this.tool === 'corner' ? null : this.snap(m, this.tool === 'line' && this.tmp[0] ? this.tmp[0].p : null);
    this.hov = this.tool === 'select' || this.tool === 'dim' || this.tool === 'corner' ? this.pick(m) : null;
    if (this.tool === 'select') this.cv.style.cursor = this.hov ? 'pointer' : 'default'; this.draw();
  }
  up() {
    if (this.pan) { this.pan = null; return; }
    if (this.band) {
      const { a, b } = this.band; this.band = null; const x0 = Math.min(a[0], b[0]), x1 = Math.max(a[0], b[0]), y0 = Math.min(a[1], b[1]), y1 = Math.max(a[1], b[1]), P = this.sk.points;
      if ((x1 - x0) * this.v.s > 4) for (const e of this.sk.entities) if (e.p.every(i => P[i][0] >= x0 && P[i][0] <= x1 && P[i][1] >= y0 && P[i][1] <= y1)) this.sel.push({ t: 'e', id: e.id }); this.refresh(); return;
    }
    if (this.drag) {
      const d = this.drag; this.drag = null;
      if (d.moved) { this.undo.push(d.before); this.redo = []; const s = d.t === 'p' && this.sn; if (s?.id && s.id !== d.id) this.merge(s.id, d.id); this.sn = null; this.sel = []; this.solve(); }
      else if (this.wasHad) { this.sel = this.sel.filter(s => s.id !== d.id); this.refresh(); }
    }
  }
  async doDrag(m) {
    const d = this.drag, P = this.sk.points; if (!d.moved && D(m, d.m0) * this.v.s < 4) return; d.moved = true;
    if (d.t === 'p') { this.sn = this.snap(m); const q = this.sn.id ? this.sn.p : this.sn.p; P[d.id] = [...q]; d.req = [d.id, ...q]; }
    else { const e = this.E(d.id); if (e.type === 'circle') { if (!this.sk.constraints.some(c => ['radius', 'diameter'].includes(c.type) && c.refs[0] === e.id)) { e.r = Math.max(1e-3, this.grid ? this.rnd(D(m, P[e.p[0]])) || e.r : D(m, P[e.p[0]])); } d.req = null; } else { const v = [m[0] - d.m0[0], m[1] - d.m0[1]].map(q => this.grid ? this.rnd(q) : q); for (const i of e.p) P[i] = [d.base[i][0] + v[0], d.base[i][1] + v[1]]; d.req = null; } }
    this.draw(); if (this.fly) return; this.fly = true;
    try { const r = await apiJson('sketch/solve', { sk: this.sk, params: S.doc.params, drag: d.req }); if (this.drag === d) { this.apply(r); this.draw(); this.stat(); } } catch { /* 下次移動再試 */ } this.fly = false;
  }
  click(m) {
    const t = this.tool, P = this.sk.points;
    if (t === 'dim') { const q = this.pick(m); if (q && q.t !== 'c') { this.sel.push(q); const e = q.t === 'e' && this.E(q.id); if (e && this.sel.length === 1 || this.sel.length === 2) { this.dimFromSel(); } else this.refresh(); } return; }
    if (t === 'corner') { const q = this.pick(m); if (q?.t === 'p') this.corner(q.id); else toast('請點選兩條直線的交點'); return; }
    const s = this.sn || this.snap(m); this.tmp.push(s); const n = this.tmp.length, [a, b, c] = this.tmp;
    if (t === 'line') {
      if (n < 2) { this.draw(); return; } if (D(a.p, b.p) < 1e-6) { this.tmp.pop(); return; }
      this.mark(); const i = this.chain?.id && P[this.chain.id] ? this.chain.id : this.take(a), j = this.take(b); if (i === j) { this.tmp.pop(); return; } const e = this.ent('line', [i, j]); if (b.hv) this.con(b.hv, [e.id]);
      const closed = b.id && this.sk.entities.filter(x => x !== e && x.p.includes(b.id)).length; this.chain = closed ? null : { id: j }; this.tmp = closed ? [] : [{ p: [...P[j]], id: j }]; this.solve();
    } else if (t === 'rect' && n === 2) {
      if (Math.abs(a.p[0] - b.p[0]) < 1e-6 || Math.abs(a.p[1] - b.p[1]) < 1e-6) { this.tmp.pop(); return; } this.mark(); this.rect(this.take(a), this.take(b)); this.done();
    } else if (t === 'crect' && n === 2) {
      const dx = Math.abs(b.p[0] - a.p[0]), dy = Math.abs(b.p[1] - a.p[1]); if (dx < 1e-6 || dy < 1e-6) { this.tmp.pop(); return; } this.mark();
      const o = this.take(a), i = this.pt(a.p[0] - dx, a.p[1] - dy), j = this.pt(a.p[0] + dx, a.p[1] + dy); this.rect(i, j); const x = this.ent('line', [i, j], { aux: true }); this.con('midpoint', [o, x.id]); if (!this.sk.entities.some(e => e.p.includes(o))) this.ent('circle', [o], { r: Math.min(dx, dy) * 0.05, aux: true }); this.done();
    } else if (t === 'circle' && n === 2) { const r = D(a.p, b.p); if (r < 1e-6) { this.tmp.pop(); return; } this.mark(); this.ent('circle', [this.take(a)], { r }); this.done(); }
    else if (t === 'polygon' && n === 2) {
      const r = D(a.p, b.p); if (r < 1e-6) { this.tmp.pop(); return; } this.mark(); const N = Math.max(3, Math.min(60, Math.round(this.sides))), t0 = Math.atan2(b.p[1] - a.p[1], b.p[0] - a.p[0]), o = this.take(a), k = this.ent('circle', [o], { r, aux: true });
      const v = [...Array(N)].map((_, i) => this.pt(a.p[0] + r * Math.cos(t0 + 2 * Math.PI * i / N), a.p[1] + r * Math.sin(t0 + 2 * Math.PI * i / N))), l = v.map((p, i) => this.ent('line', [p, v[(i + 1) % N]])); v.forEach(p => this.con('point_on', [p, k.id])); l.slice(1).forEach(x => this.con('equal', [l[0].id, x.id])); this.done();
    } else if (t === 'arc' && n === 3) {
      const [x1, y1] = a.p, [x2, y2] = b.p, [x3, y3] = c.p, d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2)); if (Math.abs(d) < 1e-9) { this.tmp.pop(); return; }
      const q1 = x1 * x1 + y1 * y1, q2 = x2 * x2 + y2 * y2, q3 = x3 * x3 + y3 * y3, o = [(q1 * (y2 - y3) + q2 * (y3 - y1) + q3 * (y1 - y2)) / d, (q1 * (x3 - x2) + q2 * (x1 - x3) + q3 * (x2 - x1)) / d];
      this.mark(); const i = this.take(a), j = this.take(b), ccw = (x3 - x1) * (y2 - y3) - (y3 - y1) * (x2 - x3) > 0; this.ent('arc', [this.pt(...o), ...(ccw ? [i, j] : [j, i])]); this.done();
    } else if (t === 'slot' && n === 3) {
      const L = D(a.p, b.p); if (L < 1e-6) { this.tmp = []; return; } const u = [(b.p[0] - a.p[0]) / L, (b.p[1] - a.p[1]) / L], w = [-u[1], u[0]], r = Math.abs((c.p[0] - a.p[0]) * w[0] + (c.p[1] - a.p[1]) * w[1]); if (r < 1e-6) { this.tmp.pop(); return; }
      this.mark(); const o1 = this.take(a), o2 = this.take(b), q = (o, s) => this.pt(o[0] + w[0] * r * s, o[1] + w[1] * r * s), a1 = q(a.p, 1), a2 = q(a.p, -1), b1 = q(b.p, 1), b2 = q(b.p, -1);
      const A = this.ent('arc', [o1, a1, a2]), l1 = this.ent('line', [a2, b2]), B = this.ent('arc', [o2, b2, b1]), l2 = this.ent('line', [b1, a1]); for (const [l, k] of [[l1, A], [l1, B], [l2, A], [l2, B]]) this.con('tangent', [l.id, k.id]); this.done();
    } else this.draw();
  }
  rect(i, j) {
    const P = this.sk.points, a = P[i], b = P[j], k = this.pt(b[0], a[1]), l = this.pt(a[0], b[1]), v = [i, k, j, l];
    return v.map((p, n) => { const e = this.ent('line', [p, v[(n + 1) % 4]]); this.con(n % 2 ? 'vertical' : 'horizontal', [e.id]); return e; });
  }
  done() { $('#sk-live-dim')?.remove(); this.tmp = []; this.sn = null; this.solve(); }

  /** 繪圖途中直接敲數字鍵：即時彈出尺寸框（支援 Tab 切換寬高／長角，Enter 自動落點並上約束） */
  openLiveDim(ch) {
    $('#sk-live-dim')?.remove();
    if (!this.tmp.length) return;
    const a = this.tmp[0], t = this.tool, P = this.sk.points;
    const cur = this.sn?.p || this.mouse || [a.p[0] + 20, a.p[1] + 15];
    const [sx, sy] = this.s(cur);
    const dx0 = cur[0] - a.p[0], dy0 = cur[1] - a.p[1], L0 = Math.max(1, D(a.p, cur));
    const mkInp = (val, aria) => h('input', { type: 'text', value: String(val), 'aria-label': aria });
    let fields = [];
    if (t === 'rect' || t === 'crect') {
      const hDef = Math.max(1, +(Math.abs(dy0) * (t === 'crect' ? 2 : 1)).toFixed(1));
      fields = [['寬', mkInp(ch, '草圖寬度')], ['高', mkInp(hDef, '草圖高度')]];
    } else if (t === 'line') {
      const angDef = Math.round(Math.atan2(dy0, dx0) * 180 / Math.PI);
      fields = [['長', mkInp(ch, '線段長度')], ['角°', mkInp(angDef, '線段角度')]];
    } else if (t === 'circle') {
      fields = [['直徑 ø', mkInp(ch, '圓直徑')]];
    } else if (t === 'polygon') {
      fields = [['半徑 R', mkInp(ch, '多邊形外接半徑')]];
    } else return;

    const evalV = raw => {
      const s = String(raw).trim();
      if (!s) return null;
      if (!isNaN(+s)) return { num: +s, expr: +(+s).toFixed(3) };
      const hit = S.doc.params?.find(p => p.name === s);
      if (hit && !isNaN(+S.res?.params?.[s])) return { num: +S.res.params[s], expr: s };
      return null;
    };
    let closed = false;
    const close = () => { if (closed) return; closed = true; box.remove(); this.cv.focus(); };
    const commitDim = () => {
      if (closed) return;
      if (t === 'rect' || t === 'crect') {
        const wv = evalV(fields[0][1].value), hv = evalV(fields[1][1].value);
        if (!wv || !hv || wv.num <= 0 || hv.num <= 0) { toast('請輸入大於 0 的寬與高（或設計變數名）', 'err'); return; }
        closed = true; box.remove();
        this.mark();
        let edges;
        if (t === 'rect') {
          const sgX = dx0 < -1e-6 ? -1 : 1, sgY = dy0 < -1e-6 ? -1 : 1;
          const i = this.take(a), j = this.pt(a.p[0] + sgX * wv.num, a.p[1] + sgY * hv.num);
          edges = this.rect(i, j);
        } else {
          const o = this.take(a), hw = wv.num / 2, hh = hv.num / 2;
          const i = this.pt(a.p[0] - hw, a.p[1] - hh), j = this.pt(a.p[0] + hw, a.p[1] + hh);
          edges = this.rect(i, j);
          const x = this.ent('line', [i, j], { aux: true });
          this.con('midpoint', [o, x.id]);
          if (!this.sk.entities.some(e => e.p.includes(o))) this.ent('circle', [o], { r: Math.min(hw, hh) * 0.1, aux: true });
        }
        this.con('length', [edges[0].id], wv.expr);
        this.con('length', [edges[1].id], hv.expr);
        this.cv.focus();
        this.done();
      } else if (t === 'circle') {
        const dv = evalV(fields[0][1].value);
        if (!dv || dv.num <= 0) { toast('請輸入大於 0 的直徑', 'err'); return; }
        closed = true; box.remove();
        this.mark();
        const e = this.ent('circle', [this.take(a)], { r: dv.num / 2 });
        this.con('diameter', [e.id], dv.expr);
        this.cv.focus();
        this.done();
      } else if (t === 'polygon') {
        const rv = evalV(fields[0][1].value);
        if (!rv || rv.num <= 0) { toast('請輸入大於 0 的半徑', 'err'); return; }
        closed = true; box.remove();
        this.mark();
        const N = Math.max(3, Math.min(60, Math.round(this.sides))), t0 = Math.atan2(dy0, dx0) || 0;
        const o = this.take(a), k = this.ent('circle', [o], { r: rv.num, aux: true });
        const v = [...Array(N)].map((_, idx) => this.pt(a.p[0] + rv.num * Math.cos(t0 + 2 * Math.PI * idx / N), a.p[1] + rv.num * Math.sin(t0 + 2 * Math.PI * idx / N)));
        const l = v.map((p, idx) => this.ent('line', [p, v[(idx + 1) % N]]));
        v.forEach(p => this.con('point_on', [p, k.id]));
        l.slice(1).forEach(x => this.con('equal', [l[0].id, x.id]));
        this.con('radius', [k.id], rv.expr);
        this.cv.focus();
        this.done();
      } else if (t === 'line') {
        const lv = evalV(fields[0][1].value), av = +fields[1][1].value;
        if (!lv || lv.num <= 0 || !Number.isFinite(av)) { toast('請輸入有效的線段長度與角度', 'err'); return; }
        closed = true; box.remove();
        const rad = av * Math.PI / 180;
        const nx = +(a.p[0] + lv.num * Math.cos(rad)).toFixed(6), ny = +(a.p[1] + lv.num * Math.sin(rad)).toFixed(6);
        this.mark();
        const i = this.chain?.id && P[this.chain.id] ? this.chain.id : this.take(a);
        const snEnd = this.snap([nx, ny]);
        const j = (snEnd.id && snEnd.id !== i && D(snEnd.p, [nx, ny]) < 1e-3) ? snEnd.id : this.pt(nx, ny);
        const e = this.ent('line', [i, j]);
        const mod180 = ((av % 180) + 180) % 180;
        if (Math.abs(mod180) < 1e-4) this.con('horizontal', [e.id]);
        else if (Math.abs(mod180 - 90) < 1e-4) this.con('vertical', [e.id]);
        this.con('length', [e.id], lv.expr);
        const isClosed = this.sk.entities.filter(x => x !== e && x.p.includes(j)).length > 0;
        this.chain = isClosed ? null : { id: j };
        this.tmp = isClosed ? [] : [{ p: [...P[j]], id: j }];
        this.cv.focus();
        this.solve();
      }
    };

    fields.forEach(([, inp], idx) => {
      inp.addEventListener('pointerdown', ev => ev.stopPropagation());
      inp.addEventListener('focus', () => { if (idx > 0) inp.select(); });
      inp.addEventListener('keydown', ev => {
        ev.stopPropagation();
        if (ev.key === 'Enter') { ev.preventDefault(); commitDim(); }
        else if (ev.key === 'Escape') { ev.preventDefault(); close(); }
        else if (ev.key === 'Tab' && fields.length > 1) {
          ev.preventDefault();
          const next = fields[(idx + 1) % fields.length][1];
          next.focus();
          next.select();
        }
      });
    });

    const box = h('div', {
      id: 'sk-live-dim',
      style: {
        left: Math.max(16, Math.min(this.W - 230, sx)) + 'px',
        top: Math.max(46, Math.min(this.H - 36, sy)) + 'px',
      },
      onpointerdown: ev => ev.stopPropagation(),
    }, ...fields.map(([lab, inp]) => h('label', {}, lab, inp)));
    this.wrap.append(box);
    const first = fields[0][1];
    first.focus();
    first.setSelectionRange(ch.length, ch.length);
  }

  /** 一鍵自動焊接／補線封閉開放端點 */
  async autoCloseContour() {
    let ops = this.open_();
    if (ops.length < 2) { toast('目前草圖輪廓已經封閉！', 'ok'); return; }
    this.mark();
    const P = this.sk.points, snapTol = Math.max(2.5, 16 / this.v.s);
    for (let step = 0; step < 16 && (ops = this.open_()).length >= 2; step++) {
      const a = ops[0];
      let best = ops[1], bd = D(P[a], P[best]);
      for (const q of ops.slice(2)) { const d = D(P[a], P[q]); if (d < bd) { bd = d; best = q; } }
      const direct = this.sk.entities.some(e => e.type === 'line' && !e.aux && e.p.includes(a) && e.p.includes(best));
      if (!direct && bd <= snapTol) this.merge(a, best);
      else this.ent('line', [a, best]);
    }
    this.clean();
    await this.solve();
    toast('已自動封閉開放端點，現在可直接完成草圖並擠出！', 'ok');
  }
  corner(pid) {
    const P = this.sk.points, ls = this.sk.entities.filter(e => e.type === 'line' && !e.aux && e.p.includes(pid)); if (ls.length !== 2) { toast('圓角需要剛好兩條直線的交點'); return; }
    const o = P[pid], dir = ls.map(l => { const q = P[l.p.find(x => x !== pid)], L = D(q, o); return { u: [(q[0] - o[0]) / L, (q[1] - o[1]) / L], L }; }), ang = Math.acos(Math.max(-1, Math.min(1, dir[0].u[0] * dir[1].u[0] + dir[0].u[1] * dir[1].u[1]))), r = this.rad, d = r / Math.tan(ang / 2);
    if (!(ang > 0.02 && ang < Math.PI - 0.02) || d >= Math.min(dir[0].L, dir[1].L) - 1e-6) { toast('半徑過大，或兩線接近平行', 'err'); return; }
    this.mark(); const t = dir.map(q => this.pt(o[0] + q.u[0] * d, o[1] + q.u[1] * d)), bi = [dir[0].u[0] + dir[1].u[0], dir[0].u[1] + dir[1].u[1]], bl = Math.hypot(...bi), H = r / Math.sin(ang / 2), c = [o[0] + bi[0] / bl * H, o[1] + bi[1] / bl * H];
    ls.forEach((l, i) => { l.p = l.p.map(x => x === pid ? t[i] : x); }); const A = P[t[0]], B = P[t[1]], ccw = (A[0] - c[0]) * (B[1] - c[1]) - (A[1] - c[1]) * (B[0] - c[0]) > 0, e = this.ent('arc', [this.pt(...c), ...(ccw ? t : [t[1], t[0]])]);
    // 尺寸參照改由剩餘約束決定：原長度尺寸不再成立
    this.sk.constraints = this.sk.constraints.filter(k => !(k.type === 'length' && ls.some(l => l.id === k.refs[0]))); this.con('radius', [e.id], r); ls.forEach(l => this.con('tangent', [l.id, e.id])); this.clean(); this.solve(true);
  }

  // --- 約束與尺寸 ---
  parts() { const p = this.sel.filter(s => s.t === 'p').map(s => s.id), e = this.sel.filter(s => s.t === 'e').map(s => this.E(s.id)).filter(Boolean); return { p, e, l: e.filter(x => x.type === 'line'), c: e.filter(x => x.type !== 'line') }; }
  can(t) {
    const { p, e, l, c } = this.parts(), n = p.length + e.length;
    return { horizontal: (l.length && l.length === n) || (n === 2 && p.length === 2), vertical: (l.length && l.length === n) || (n === 2 && p.length === 2), coincident: p.length === 2 && n === 2, parallel: l.length >= 2 && l.length === n, perpendicular: l.length === 2 && n === 2, equal: n >= 2 && (l.length === n || c.length === n), tangent: n === 2 && c.length >= 1 && e.length === 2, concentric: c.length === 2 && n === 2, midpoint: p.length === 1 && l.length === 1 && n === 2, point_on: p.length === 1 && e.length === 1 && n === 2, fix: p.length >= 1 && n === p.length }[t];
  }
  constrain(t) {
    if (!this.can(t)) return; const { p, e, l, c } = this.parts(); this.mark();
    if (t === 'horizontal' || t === 'vertical') { if (l.length) l.forEach(x => { if (!this.sk.constraints.some(k => k.type === t && k.refs[0] === x.id)) this.con(t, [x.id]); }); else this.con(t === 'horizontal' ? 'dy' : 'dx', p, 0); }
    else if (t === 'coincident') this.merge(p[0], p[1]); else if (t === 'fix') p.forEach(i => { this.con('fix', [i]).at = [...this.sk.points[i]]; });
    else if (t === 'parallel' || t === 'equal') e.slice(1).forEach(x => this.con(t, [e[0].id, x.id])); else if (t === 'midpoint' || t === 'point_on') this.con(t, [p[0], e[0].id]); else this.con(t, e.map(x => x.id));
    this.sel = []; this.solve(true);
  }
  dimFromSel() {
    const { p, e, l, c } = this.parts(), n = p.length + e.length, P = this.sk.points; let t, r, v;
    const line = x => [P[x.p[0]], P[x.p[1]]], pl = (q, x) => { const [a, b] = line(x); return Math.abs((q[0] - a[0]) * (b[1] - a[1]) - (q[1] - a[1]) * (b[0] - a[0])) / D(a, b); };
    if (n === 1 && l.length) [t, r, v] = ['length', [l[0].id], D(...line(l[0]))];
    else if (n === 1 && c.length) [t, r, v] = c[0].type === 'circle' ? ['diameter', [c[0].id], 2 * c[0].r] : ['radius', [c[0].id], this.radius(c[0])];
    else if (n === 2 && p.length === 2) { const a = P[p[0]], b = P[p[1]], [x, y] = [b[0] - a[0], b[1] - a[1]]; [t, r, v] = Math.abs(y) < 1e-6 ? ['dx', x < 0 ? [p[1], p[0]] : p, Math.abs(x)] : Math.abs(x) < 1e-6 ? ['dy', y < 0 ? [p[1], p[0]] : p, Math.abs(y)] : ['distance', p, Math.hypot(x, y)]; }
    else if (n === 2 && p.length === 1 && l.length) [t, r, v] = ['pldist', [p[0], l[0].id], pl(P[p[0]], l[0])];
    else if (n === 2 && c.length === 2) [t, r, v] = ['distance', c.map(x => x.p[0]), D(...c.map(x => P[x.p[0]]))];
    else if (n === 2 && c.length === 1 && l.length === 1) [t, r, v] = ['pldist', [c[0].p[0], l[0].id], pl(P[c[0].p[0]], l[0])];
    else if (n === 2 && c.length === 1 && p.length === 1) [t, r, v] = ['distance', [p[0], c[0].p[0]], D(P[p[0]], P[c[0].p[0]])];
    else if (n === 2 && l.length === 2) { const [a, b] = l.map(line), u = [a[1][0] - a[0][0], a[1][1] - a[0][1]], w = [b[1][0] - b[0][0], b[1][1] - b[0][1]], g = Math.atan2(Math.abs(u[0] * w[1] - u[1] * w[0]), Math.abs(u[0] * w[0] + u[1] * w[1])) * 180 / Math.PI; [t, r, v] = g < 0.5 ? ['lldist', l.map(x => x.id), pl(a[0], l[1])] : ['angle', l.map(x => x.id), g]; }
    if (!t) return false; this.sel = [];
    const old = this.sk.constraints.find(k => k.type === t && k.refs.join() === r.join()); if (old) { this.edit(old.id); return true; }
    this.mark(); const k = this.con(t, r, +v.toFixed(3)); this.solve(true).then(ok => { this.draw(); if (ok && this.sk.constraints.some(q => q.id === k.id)) this.edit(k.id); }); return true;
  }
  edit(id) {
    const c = this.sk.constraints.find(k => k.id === id), g = this.gl?.find(q => q.id === id); if (!c || !g || c.value === undefined) return; $('#sk-edit')?.remove();
    let live = true; const stop = ok => { if (!live) return; live = false; const v = inp.value.trim(); inp.remove(); this.cv.focus(); if (ok && v && v !== String(c.value)) { this.mark(); this.sk.constraints.find(k => k.id === id).value = isNaN(+v) ? v : +v; this.solve(true); } };
    const inp = h('input', { type: 'text', id: 'sk-edit', value: c.value, title: '可輸入數字、變數或算式', style: { left: g.x + 'px', top: g.y + 'px' }, onkeydown: e => { e.stopPropagation(); if (e.key === 'Enter') stop(true); if (e.key === 'Escape') stop(false); }, onblur: () => stop(true) }); this.wrap.append(inp); inp.focus(); inp.select();
  }
  dbl(e) { if (this.tool === 'line') { this.tmp = []; this.chain = null; this.draw(); return; } const q = this.pick(this.w(e)); if (q?.t === 'c') this.edit(q.id); }
  aux() { const { e } = this.parts(); if (!e.length) return; this.mark(); const v = !e.every(x => x.aux); e.forEach(x => { if (v) x.aux = true; else delete x.aux; }); this.sel = []; this.solve(); }
  remove() {
    if (!this.sel.length) return; this.mark(); const ids = new Set(this.sel.map(s => s.id)); this.sk.entities = this.sk.entities.filter(e => !ids.has(e.id) && !e.p.some(p => ids.has(p))); this.sk.constraints = this.sk.constraints.filter(c => !ids.has(c.id)); this.clean(); this.sel = []; this.solve();
  }
  open_() { const n = {}; for (const e of this.sk.entities) if (!e.aux && e.type !== 'circle') for (const p of e.type === 'arc' ? e.p.slice(1) : e.p) n[p] = (n[p] || 0) + 1; return Object.keys(n).filter(k => n[k] === 1); }
  finish() { this.tmp = []; const sk = this.sk, f = this.onDone; if (!this.info.ok && sk.entities.length) { toast('草圖約束衝突（紅色標示），請先刪除其中一個', 'err'); return; } this.close(); f(sk, JSON.stringify(sk) !== this.start); }
  cancel() { const f = this.onCancel; this.close(); f?.(); }

  // --- 繪圖 ---
  refresh() { for (const [t] of CONS) this.cb[t].disabled = !this.can(t); this.auxB.disabled = !this.parts().e.length; this.stat(); this.draw(); }
  stat() {
    const o = this.open_().length, i = this.info, n = this.sk.entities.length, H = { select: '點選多個圖元後套用約束；拖曳可調整形狀；雙擊尺寸可修改', line: '點擊放置端點（可直接敲數字定長度），Esc 或雙擊結束', rect: '點擊兩個對角（點第 1 點後可直接打寬 Tab 高）', crect: '點擊中心再點角點（可直接打寬 Tab 高）', circle: '點擊圓心再決定半徑（可直接打直徑）', arc: '點擊起點、終點、弧上一點', slot: '點擊兩端圓心，再決定寬度', polygon: '點擊中心再點頂點（可直接打半徑）', corner: '點選兩直線的交點', dim: '點選線、圓，或依序點選兩個點' }[this.tool];
    this.infoEl.innerHTML = n ? `${i.ok === false ? '<b class="bad">約束衝突</b>' : i.dof === 0 ? '<b class="ok">完全約束</b>' : `自由度 ${i.dof ?? '–'}`}　${o ? `<b class="bad">${o} 個開放端點</b>` : '<b class="ok">輪廓封閉</b>'}　${H}` : H;
    if (this.guideEl) {
      this.guideEl.replaceChildren(...[
        h('span', {}, sketchLiveGuide(this.tool, this.sel, this.sk.entities)),
        o >= 2 && h('button', { class: 'btn sm pri', onclick: () => this.autoCloseContour() }, `🔗 自動封閉缺口（${o} 點）`),
      ].filter(Boolean));
    }
  }
  path(e) {
    const g = this.g, P = this.sk.points; g.beginPath();
    if (e.type === 'line') { g.moveTo(...this.s(P[e.p[0]])); g.lineTo(...this.s(P[e.p[1]])); } else { const c = P[e.p[0]], r = this.radius(e) * this.v.s, [x, y] = this.s(c); if (e.type === 'circle') g.arc(x, y, r, 0, 7); else { const a = P[e.p[1]], b = P[e.p[2]]; g.arc(x, y, r, -Math.atan2(a[1] - c[1], a[0] - c[0]), -Math.atan2(b[1] - c[1], b[0] - c[0]), true); } }
  }
  draw() { if (!this.rq) this.rq = requestAnimationFrame(() => { this.rq = 0; if (this.active) this.paint(); }); }
  paint() {
    const g = this.g = this.cv.getContext('2d'), cs = getComputedStyle(document.documentElement), C = n => cs.getPropertyValue(n).trim(), W = this.W, H = this.H, P = this.sk.points; g.setTransform(this.dpr, 0, 0, this.dpr, 0, 0); g.clearRect(0, 0, W, H);
    const st = this.step(), a = this.w0(0, H), b = this.w0(W, 0), [ox, oy] = this.s([0, 0]);
    for (const [k, al] of [[st, 0.35], [st * 5, 0.8]]) { g.strokeStyle = C('--line'); g.globalAlpha = al; g.lineWidth = 1; g.beginPath(); for (let x = Math.ceil(a[0] / k) * k; x < b[0]; x += k) { const X = Math.round(this.s([x, 0])[0]) + 0.5; g.moveTo(X, 0); g.lineTo(X, H); } for (let y = Math.ceil(a[1] / k) * k; y < b[1]; y += k) { const Y = Math.round(this.s([0, y])[1]) + 0.5; g.moveTo(0, Y); g.lineTo(W, Y); } g.stroke(); }
    g.globalAlpha = 0.8; g.lineWidth = 1.2; g.strokeStyle = '#d9605c'; g.beginPath(); g.moveTo(0, oy); g.lineTo(W, oy); g.stroke(); g.strokeStyle = '#58a868'; g.beginPath(); g.moveTo(ox, 0); g.lineTo(ox, H); g.stroke(); g.globalAlpha = 1;
    g.strokeStyle = C('--faint'); g.lineWidth = 1; g.globalAlpha = 0.75; g.beginPath(); for (const r of this.refs) r.forEach((p, i) => i ? g.lineTo(...this.s(p)) : g.moveTo(...this.s(p))); g.stroke(); g.globalAlpha = 1;
    const isS = (t, id) => this.sel.some(s => s.t === t && s.id === id), full = this.info.dof === 0 && this.info.ok, acc = C('--accent'), main = full ? C('--ok') : C('--text');
    for (const e of this.sk.entities) { const sl = isS('e', e.id), hv = this.hov?.t === 'e' && this.hov.id === e.id; g.setLineDash(e.aux ? [7, 5] : []); g.strokeStyle = sl ? acc : hv ? '#6fb6ff' : e.aux ? C('--mute') : main; g.lineWidth = sl || hv ? 3 : e.aux ? 1.3 : 2; this.path(e); g.stroke(); } g.setLineDash([]);
    const op = new Set(this.open_()); for (const [id, p] of Object.entries(P)) { const [x, y] = this.s(p), sl = isS('p', id), hv = this.hov?.id === id; g.beginPath(); g.arc(x, y, sl || hv ? 5 : 3.2, 0, 7); g.fillStyle = sl ? acc : hv ? '#6fb6ff' : main; g.fill(); if (op.has(id)) { g.strokeStyle = C('--err'); g.lineWidth = 1.5; g.beginPath(); g.arc(x, y, 7, 0, 7); g.stroke(); } }
    this.glyphs(g, C, acc); this.preview(g, acc, C);
    if (this.band) { const p = this.s(this.band.a), q = this.s(this.band.b); g.strokeStyle = acc; g.lineWidth = 1; g.setLineDash([4, 3]); g.strokeRect(p[0], p[1], q[0] - p[0], q[1] - p[1]); g.setLineDash([]); }
    if (this.sn && (this.tool !== 'select' || this.drag)) { const [x, y] = this.s(this.sn.p); g.strokeStyle = acc; g.lineWidth = 1.5; g.strokeRect(x - 5, y - 5, 10, 10); g.font = '12px "Segoe UI","Microsoft JhengHei"'; g.fillStyle = C('--mute'); g.textAlign = 'left'; g.fillText(`${this.sn.k ? this.sn.k + '  ' : ''}${fmt(this.sn.p[0])}, ${fmt(this.sn.p[1])}`, x + 12, y + 20); }
  }
  w0(x, y) { return [(x - this.W / 2) / this.v.s + this.v.x, -(y - this.H / 2) / this.v.s + this.v.y]; }
  glyphs(g, C, acc) {
    const P = this.sk.points, used = {}; this.gl = []; g.font = '12px "Segoe UI","Microsoft JhengHei"'; g.textAlign = 'center'; g.textBaseline = 'middle';
    const anchor = r => { if (P[r]) return { p: this.s(P[r]), n: [0.7, 0.7] }; const e = this.E(r); if (!e) return null; if (e.type === 'line') { const a = this.s(P[e.p[0]]), b = this.s(P[e.p[1]]), L = D(a, b) || 1; return { p: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], n: [(b[1] - a[1]) / L, -(b[0] - a[0]) / L] }; } let t = -0.8; if (e.type === 'arc') { const [c, a, b] = e.p.map(i => P[i]); let x = Math.atan2(a[1] - c[1], a[0] - c[0]), y = Math.atan2(b[1] - c[1], b[0] - c[0]); if (y < x) y += 2 * Math.PI; t = -(x + y) / 2; } const c = this.s(P[e.p[0]]), R = this.radius(e) * this.v.s, n = [Math.cos(t), Math.sin(t)]; return { p: [c[0] + n[0] * R, c[1] + n[1] * R], n }; };
    for (const c of this.sk.constraints) {
      const as = c.refs.map(anchor); if (as.some(x => !x)) continue; const dim = DIMS.includes(c.type); if (dim && c.value === 0) continue; let { p, n } = as[0];
      const col = this.conf.has(c.id) ? C('--err') : this.sel.some(s => s.id === c.id) ? acc : dim ? '#6fb6ff' : C('--faint'); let x, y, txt;
      if (dim) {
        const line = c.type === 'length' ? this.E(c.refs[0]).p.map(i => this.s(P[i])) : ['distance', 'dx', 'dy'].includes(c.type) ? c.refs.map(i => this.s(P[i])) : null; let off = 24;
        if (line) { let [a, b] = line; if (c.type === 'dx') b = [b[0], a[1]]; if (c.type === 'dy') b = [a[0], b[1]]; const L = D(a, b) || 1; n = [(b[1] - a[1]) / L, -(b[0] - a[0]) / L]; const cx = this.s([this.v.x, this.v.y]); p = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; g.strokeStyle = col; g.globalAlpha = 0.6; g.lineWidth = 1; g.beginPath(); for (const q of [a, b]) { g.moveTo(...q); g.lineTo(q[0] + n[0] * off, q[1] + n[1] * off); } g.moveTo(a[0] + n[0] * (off - 4), a[1] + n[1] * (off - 4)); g.lineTo(b[0] + n[0] * (off - 4), b[1] + n[1] * (off - 4)); g.stroke(); g.globalAlpha = 1; }
        else if (['pldist', 'lldist', 'angle'].includes(c.type)) { p = [(as[0].p[0] + as[1].p[0]) / 2, (as[0].p[1] + as[1].p[1]) / 2]; off = 0; } else { g.strokeStyle = col; g.globalAlpha = 0.6; g.beginPath(); g.moveTo(...p); g.lineTo(p[0] + n[0] * 20, p[1] + n[1] * 20); g.stroke(); g.globalAlpha = 1; off = 30; }
        x = p[0] + n[0] * off; y = p[1] + n[1] * off; txt = { radius: 'R', diameter: 'ø' }[c.type] || ''; txt += typeof c.value === 'number' ? fmt(c.value, 3) : c.value; if (c.type === 'angle') txt += '°';
        const w = g.measureText(txt).width + 10; g.fillStyle = C('--bg'); g.fillRect(x - w / 2, y - 9, w, 18); g.fillStyle = col; g.fillText(txt, x, y + 1); this.gl.push({ id: c.id, x, y, w });
      } else for (const q of c.type === 'midpoint' || c.type === 'point_on' ? as.slice(0, 1) : as) { const k = q.p.map(Math.round).join(), i = used[k] = (used[k] || 0) + 1; x = q.p[0] - q.n[0] * 13 + (i - 1) * 14; y = q.p[1] - q.n[1] * 13; g.fillStyle = col; g.fillText(GLYPH[c.type], x, y); this.gl.push({ id: c.id, x, y, w: 12 }); }
    }
    g.textBaseline = 'alphabetic';
  }
  preview(g, acc, C) {
    if (!this.tmp.length || !this.sn) return; const [a, b] = this.tmp.map(t => this.s(t.p)), m = this.s(this.sn.p), t = this.tool, r = D(a, m); g.strokeStyle = acc; g.lineWidth = 1.6; g.setLineDash([5, 4]); g.beginPath(); let txt = '';
    const L = D(this.tmp[0].p, this.sn.p);
    if (t === 'line' || (t === 'arc' && !b) || (t === 'slot' && !b)) { g.moveTo(...a); g.lineTo(...m); txt = `${fmt(L)} mm`; }
    else if (t === 'rect') { g.rect(a[0], a[1], m[0] - a[0], m[1] - a[1]); txt = `${fmt(Math.abs(this.sn.p[0] - this.tmp[0].p[0]))} × ${fmt(Math.abs(this.sn.p[1] - this.tmp[0].p[1]))}`; }
    else if (t === 'crect') { const x = Math.abs(m[0] - a[0]), y = Math.abs(m[1] - a[1]); g.rect(a[0] - x, a[1] - y, 2 * x, 2 * y); txt = `${fmt(2 * x / this.v.s)} × ${fmt(2 * y / this.v.s)}`; }
    else if (t === 'circle') { g.arc(...a, r, 0, 7); txt = `ø ${fmt(2 * L)}`; }
    else if (t === 'polygon') { const n = Math.max(3, Math.round(this.sides)), t0 = Math.atan2(m[1] - a[1], m[0] - a[0]); for (let i = 0; i <= n; i++) g.lineTo(a[0] + r * Math.cos(t0 + 2 * Math.PI * i / n), a[1] + r * Math.sin(t0 + 2 * Math.PI * i / n)); txt = `R ${fmt(L)}`; }
    else if (t === 'arc') { g.moveTo(...a); g.quadraticCurveTo(2 * m[0] - (a[0] + b[0]) / 2, 2 * m[1] - (a[1] + b[1]) / 2, ...b); }
    else if (t === 'slot') { const q = Math.atan2(b[1] - a[1], b[0] - a[0]), w = Math.abs((m[0] - a[0]) * -Math.sin(q) + (m[1] - a[1]) * Math.cos(q)); g.arc(...a, w, q + Math.PI / 2, q - Math.PI / 2); g.arc(...b, w, q - Math.PI / 2, q + Math.PI / 2); g.closePath(); txt = `寬 ${fmt(2 * w / this.v.s)}`; }
    g.stroke(); g.setLineDash([]); if (txt) { g.font = '600 13px "Segoe UI","Microsoft JhengHei"'; g.textAlign = 'left'; g.fillStyle = C('--text'); g.fillText(txt, m[0] + 14, m[1] - 10); }
  }
}
