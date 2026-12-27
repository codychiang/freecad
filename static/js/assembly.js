// 組裝／分解／列印 三種檢視
import { T } from './viewport.js';
import { h, ic, toast } from './ui.js';
import { apiJson } from './store.js';

const BEDS = [[180, 180], [220, 220], [235, 235], [256, 256, 'P3C'], [300, 300], [350, 350], [400, 400]];
const AXV = { x: new T.Vector3(1, 0, 0), y: new T.Vector3(0, 1, 0), z: new T.Vector3(0, 0, 1) };
const ease = k => k < 0.5 ? 2 * k * k : 1 - (2 - 2 * k) ** 2 / 2;

/** 沿主軸看過去，每格記錄零件的最低與最高點 */
function depthMap(meshes, axis, all, n = 96) {
  const w = 'xyz'.indexOf(axis), u = (w + 1) % 3, v = (w + 2) % 3, lo = all.min.toArray(), sz = all.getSize(new T.Vector3()).toArray(), ku = n / (sz[u] || 1), kv = n / (sz[v] || 1), mn = new Float32Array(n * n).fill(Infinity), mx = new Float32Array(n * n).fill(-Infinity), q = new T.Vector3();
  for (const { g, m } of meshes) {
    const P = g.attributes.position, I = g.index.array, X = new Float32Array(P.count * 3);
    for (let i = 0; i < P.count; i++) { q.fromBufferAttribute(P, i).applyMatrix4(m); const a = [q.x, q.y, q.z]; X[i * 3] = (a[u] - lo[u]) * ku; X[i * 3 + 1] = (a[v] - lo[v]) * kv; X[i * 3 + 2] = a[w]; }
    for (let i = 0; i < I.length; i += 3) {
      const [a, b, c] = [I[i] * 3, I[i + 1] * 3, I[i + 2] * 3], x0 = X[a], y0 = X[a + 1], x1 = X[b] - x0, y1 = X[b + 1] - y0, x2 = X[c] - x0, y2 = X[c + 1] - y0, D = x1 * y2 - x2 * y1; if (Math.abs(D) < 1e-9) continue;
      const i0 = Math.max(0, Math.ceil(x0 + Math.min(0, x1, x2) - 0.5)), i1 = Math.min(n - 1, Math.floor(x0 + Math.max(0, x1, x2) - 0.5)), j0 = Math.max(0, Math.ceil(y0 + Math.min(0, y1, y2) - 0.5)), j1 = Math.min(n - 1, Math.floor(y0 + Math.max(0, y1, y2) - 0.5));
      for (let j = j0; j <= j1; j++) for (let k = i0; k <= i1; k++) { const px = k + 0.5 - x0, py = j + 0.5 - y0, s = (px * y2 - x2 * py) / D, t = (x1 * py - px * y1) / D; if (s < -1e-6 || t < -1e-6 || s + t > 1 + 1e-6) continue; const z = X[a + 2] + s * (X[b + 2] - X[a + 2]) + t * (X[c + 2] - X[a + 2]), o = j * n + k; if (z < mn[o]) mn[o] = z; if (z > mx[o]) mx[o] = z; }
    }
  }
  return { mn, mx };
}
/** 依「誰擋在誰前面」由低到高排序；彼此不相擋的才比中心位置 */
function stackOrder(L, axis, all) {
  const D = L.map(q => depthMap(q.meshes, axis, all)), under = L.map(() => new Set());
  for (let i = 0; i < L.length; i++) for (let j = 0; j < i; j++) { let a = 0, b = 0; for (let o = 0; o < D[i].mn.length; o++) { if (D[i].mn[o] >= D[j].mx[o] - 0.05 && D[j].mx[o] > -Infinity && D[i].mx[o] > -Infinity) a++; else if (D[j].mn[o] >= D[i].mx[o] - 0.05 && D[i].mx[o] > -Infinity && D[j].mx[o] > -Infinity) b++; } if (a > 2 && a > 2 * b) under[i].add(j); else if (b > 2 && b > 2 * a) under[j].add(i); }
  const left = new Set(L.keys()), out = [], less = (p, q) => Math.abs(L[p].c[axis] - L[q].c[axis]) > 0.5 ? L[p].c[axis] - L[q].c[axis] : L[q].s.lengthSq() - L[p].s.lengthSq();
  while (left.size) { const free = [...left].filter(i => ![...under[i]].some(j => left.has(j))), k = (free.length ? free : [...left]).sort(less)[0]; left.delete(k); out.push(L[k]); }
  return out;
}
/** 計算各單元完全分開時的位移。units: Map(u → {box, dir, meshes})；沿主軸依序疊開，螺絲沿自身方向抽出 */
export function explode(units, axis) {
  const L = [...units.entries()].map(([u, q]) => ({ u, ...q, c: q.box.getCenter(new T.Vector3()), s: q.box.getSize(new T.Vector3()) })), a = AXV[axis], out = new Map(), all = new T.Box3();
  L.forEach(q => all.union(q.box)); if (L.length < 2) { L.forEach(q => out.set(q.u, new T.Vector3())); return out; }
  const gap = Math.max(4, all.getSize(new T.Vector3()).length() * 0.07), body = stackOrder(L.filter(q => !q.dir), axis, all);
  const pins = L.filter(q => q.dir), along = pins.filter(q => Math.abs(q.dir.dot(a)) > 0.9), side = pins.filter(q => !along.includes(q));
  const seq = [...along.filter(q => q.dir.dot(a) < 0), ...body, ...along.filter(q => q.dir.dot(a) > 0)];
  const base = body.length ? body.reduce((p, q) => q.s.lengthSq() > p.s.lengthSq() ? q : p) : seq[0], i0 = seq.indexOf(base); let hi = base?.box.max[axis], lo = base?.box.min[axis];
  if (base) out.set(base.u, new T.Vector3());
  for (let i = i0 + 1; i < seq.length; i++) { const q = seq[i], d = Math.max(0, hi + gap - q.box.min[axis]); hi = q.box.max[axis] + d; out.set(q.u, a.clone().multiplyScalar(d)); }
  for (let i = i0 - 1; i >= 0; i--) { const q = seq[i], d = Math.max(0, q.box.max[axis] - lo + gap); lo = q.box.min[axis] - d; out.set(q.u, a.clone().multiplyScalar(-d)); }
  for (const q of side) { // 側向螺絲：跟著所在零件移動，再沿自身方向抽出
    const host = body.reduce((p, b) => { const d = b.box.distanceToPoint(q.c); return !p || d < p.d - 1e-6 ? { b, d } : p; }, null)?.b, len = Math.abs(q.s.dot(q.dir.clone().set(Math.abs(q.dir.x), Math.abs(q.dir.y), Math.abs(q.dir.z))));
    out.set(q.u, (host ? out.get(host.u).clone() : new T.Vector3()).add(q.dir.clone().multiplyScalar(len + gap)));
  }
  return out;
}
/** 自動主軸：運動軸 → 多數螺絲方向 → 零件中心分佈最廣的軸 */
export function mainAxis(units, motions) {
  const m = Object.values(motions)[0]; if (m) return m.axis;
  const w = { x: 0, y: 0, z: 0 }, L = [...units.values()]; for (const q of L) if (q.dir) for (const k in w) if (Math.abs(q.dir[k]) > 0.9) w[k]++;
  let best = Object.keys(w).sort((a, b) => w[b] - w[a])[0]; if (w[best]) return best;
  const b = new T.Box3().setFromPoints(L.map(q => q.box.getCenter(new T.Vector3()))), s = b.getSize(new T.Vector3()); return ['z', 'y', 'x'].reduce((p, k) => s[k] > s[p] * 1.2 ? k : p);
}

export class Assembly {
  constructor(vp, tabs, box, cb) {
    Object.assign(this, { vp, tabs, box, cb, mode: 'asm', amt: 0, axis: 'auto', off: null, res: null, bed: [256, 256] });
    try { const b = JSON.parse(localStorage.getItem('bed')); if (BEDS.some(q => q[0] === b?.[0])) this.bed = b; } catch { /* 使用預設列印床 */ }
    this.btn = Object.fromEntries([['asm', '組裝', '組裝狀態，可播放運動'], ['explode', '分解', '把零件依組裝順序拉開'], ['print', '列印', '只留要列印的零件並排到列印床']].map(([k, l, t]) => [k, h('button', { title: t, 'aria-pressed': 'false', onclick: () => this.set(k) }, l)]));
    tabs.append(...Object.values(this.btn)); this.paint();
  }
  paint() { for (const k in this.btn) { this.btn[k].classList.toggle('on', k === this.mode); this.btn[k].setAttribute('aria-pressed', String(k === this.mode)); } this.box.hidden = this.mode === 'asm'; }
  /** 切換模式；quick 不播放過場（進入編輯工具時使用） */
  async set(mode, quick) {
    if (mode === this.mode) return; const from = this.mode; this.mode = mode; cancelAnimationFrame(this.raf); this.cb.leave(mode); this.paint(); this.panel();
    if (from === 'print' || mode === 'print') { this.amt = 0; this.fit = !quick; await this.cb.refresh(); if (mode !== 'explode' || this.mode !== mode) return; }
    if (mode === 'explode') { this.compute(); this.apply(1); this.vp.fit(); this.run(0, 1); }
    else if (quick) { this.amt = 0; this.apply(0); } else { this.apply(0); this.vp.fit(); this.run(this.amt, 0); }
  }
  run(a, b) {
    const t0 = performance.now(), dur = matchMedia('(prefers-reduced-motion:reduce)').matches ? 1 : 650;
    const step = n => { const k = Math.min(1, Math.max(0, n - t0) / dur); this.amt = a + (b - a) * ease(k); this.apply(this.amt); if (this.slider) this.slider.value = this.amt; if (k < 1) this.raf = requestAnimationFrame(step); }; step(t0);
  }
  compute() {
    const u = new Map(), info = this.cb.res().asm || {};
    for (const x of this.vp.items) { if (x.ghost || x.kind === 'sketch' || !x.d.bbox) continue; const b = new T.Box3(new T.Vector3(...x.d.bbox[0]), new T.Vector3(...x.d.bbox[1])).applyMatrix4(x.m), q = u.get(x.u); if (q) { q.box.union(b); q.meshes.push({ g: x.d.g, m: x.m }); } else u.set(x.u, { box: b, meshes: [{ g: x.d.g, m: x.m }], dir: info[x.u]?.dir ? new T.Vector3(...info[x.u].dir) : null }); }
    this.off = u.size ? explode(u, this.axis === 'auto' ? mainAxis(u, this.cb.res().motion || {}) : this.axis) : new Map();
  }
  apply(k) { this.vp.pose(x => { const o = this.off?.get(x.u); return o && k ? new T.Matrix4().makeTranslation(o.x * k, o.y * k, o.z * k) : null; }); }
  /** 模型重建後 */
  refreshed() { if (this.mode === 'explode') { this.compute(); this.apply(this.amt); } }
  /** 列印模式的顯示項目；資料過期時回傳 null */
  async items(doc) {
    const my = this.seq = (this.seq || 0) + 1; let r; try { r = await apiJson('print', { doc, bed: this.bed, tower: this.cb.tower() }); } catch (e) { if (my !== this.seq) return null; this.res = { error: e.message }; this.panel(); return []; }
    if (my !== this.seq) return null; this.res = r; this.panel();
    return r.items.map(i => ({ id: i.id, u: i.id, k: 0, h: i.h, m: this.shift(i.plate).multiply(new T.Matrix4().fromArray(i.m)), color: i.c, mat: i.mat, kind: 'solid', print: true }));
  }
  shift(p) { return new T.Matrix4().makeTranslation(p * (this.bed[0] + 30), 0, 0); }
  beds() {
    const [w, d] = this.bed; return Array.from({ length: this.res?.plates || 0 }, (_, p) => {
      const g = new T.Group(), f = new T.Mesh(new T.PlaneGeometry(w, d), new T.MeshBasicMaterial({ color: 0x7f8a99, transparent: true, opacity: 0.16, side: T.DoubleSide, depthWrite: false })), c = [[-w / 2, -d / 2], [w / 2, -d / 2], [w / 2, d / 2], [-w / 2, d / 2]]; f.position.z = -0.05; g.add(f);
      c.forEach((a, i) => { const l = this.vp.line([...a, 0], [...c[(i + 1) % 4], 0]); l.material.depthTest = true; g.add(l); }); g.position.x = p * (w + 30); return g;
    });
  }
  /** 視角涵蓋所有列印床 */
  view() { const [w, d] = this.bed, n = Math.max(1, this.res?.plates || 1), W = n * w + (n - 1) * 30; this.vp.look(new T.Vector3((n - 1) * (w + 30) / 2, 0, 0), Math.hypot(W, d) * 0.42, new T.Vector3(0, -0.9, 1.3)); }
  panel() {
    const b = this.box; this.slider = null; if (this.mode === 'asm') { b.replaceChildren(); return; }
    const sel = (label, opts, val, fn) => h('label', { class: 'ln' }, h('span', {}, label), h('select', { 'aria-label': label, onchange: e => fn(e.target.value) }, opts.map(([v, l]) => h('option', { value: v, selected: v === val }, l))));
    if (this.mode === 'explode') {
      this.slider = h('input', { type: 'range', min: 0, max: 1, step: 0.005, value: String(this.amt), 'aria-label': '分開程度', oninput: e => { cancelAnimationFrame(this.raf); this.amt = +e.target.value; this.apply(this.amt); } });
      b.replaceChildren(h('label', { class: 'ln' }, h('span', {}, '分開程度'), this.slider), sel('方向', [['auto', '自動'], ['x', 'X 軸'], ['y', 'Y 軸'], ['z', 'Z 軸']], this.axis, v => { this.axis = v; cancelAnimationFrame(this.raf); this.compute(); this.amt = 1; this.apply(1); this.slider.value = 1; this.vp.fit(); }), h('p', { class: 'note', style: { margin: '4px 0 0' } }, '💡 依組裝遮擋順序拉開，螺絲自動沿軸向抽出。')); return;
    }
    const r = this.res, bed = sel('列印床', BEDS.map(q => [String(q[0]), `${q[0]} × ${q[1]}${q[2] ? `（${q[2]}）` : ''}`]), String(this.bed[0]), v => { this.bed = BEDS.find(q => String(q[0]) === v).slice(0, 2); try { localStorage.setItem('bed', JSON.stringify(this.bed)); } catch { /* 僅本次有效 */ } this.fit = true; this.cb.refresh(); });
    if (!r || r.error) { b.replaceChildren(bed, h('p', { class: 'note' }, r?.error || '排版中…')); return; }
    const names = (t, L) => L.length > 0 && h('p', { class: 'warnt' }, `${t}：${[...new Set(L.map(q => q.name))].slice(0, 4).join('、')}`);
    b.replaceChildren(...[bed, h('p', {}, h('b', {}, r.whole ? '一體原位列印（1 組）' : `列印 ${r.units.length} 件`), r.plates > 1 && `，分 ${r.plates} 盤`), names('建議加支撐', r.units.filter(q => q.support && !q.over)), names('太大，放不下多色換料塔', r.units.filter(q => q.tight && !q.over)), names('超出列印床', r.units.filter(q => q.over)),
      h('div', {}, h('b', {}, '勾選要列印的零件'), h('ul', { class: 'pk' }, r.list.map(q => h('li', {}, h('label', { title: q.print ? '取消勾選即改為外購，不列印' : '勾選後加入列印床；螺絲螺帽會使用真實螺紋' }, h('input', { type: 'checkbox', checked: q.print, onchange: e => this.cb.make(q, e.target.checked) }), h('span', {}, q.name), (q.std || !q.print) && h('em', { class: q.print ? 'on' : '' }, !q.print ? (q.std ? '外購件' : '不列印') : '外購件改印')), h('span', {}, `×${q.count}`))))),
      r.units.length > 0 && h('button', { class: 'btn sm pri', onclick: () => this.cb.export() }, ic('export'), '輸出列印檔')].filter(Boolean));
  }
}
