// 選面板：貼附與接合時，把零件的每個平面與孔口畫成正對著看的縮圖，不必轉視角去找
import { h, fmt } from './ui.js';
import { S, node, roots, rootOf, isVisible } from './store.js';
import { T } from './viewport.js';

const infoOf = q => q.kind === 'face' ? q.item.d.faces[q.i] : q.item.d.edges[q.i];
const axisOf = q => { const f = infoOf(q); return new T.Vector3(...f.d).transformDirection(q.item.m); };
const sideOf = d => { const v = d.toArray(), i = v.findIndex(c => Math.abs(c) > 0.99); return i < 0 ? '斜面' : [['左面', '右面'], ['前面', '後面'], ['下面', '上面']][i][+(v[i] > 0)]; };
/** 面的白話名稱 */
export function faceName(q) {
  const f = infoOf(q); if (q.kind !== 'face') return f.t === 'CIRCLE' ? `${q.hole ? '孔口' : '圓邊'} Ø${fmt(f.r * 2, 2)}` : `邊線 ${fmt(f.s)} mm`;
  if (f.t === 'CYLINDER') return `${q.hole ? '孔' : '圓柱面'} Ø${fmt(f.r * 2, 2)}`; if (f.t !== 'PLANE') return { CONE: '圓錐面', SPHERE: '球面', TORUS: '環面' }[f.t] || '曲面'; return sideOf(axisOf(q));
}
const keyOf = q => [q.item.id, q.item.k, q.kind, q.i].join('/');

/** 零件可以用來貼合的位置：平面由大到小，再來是整圈的圓邊（rims 為真時） */
export function facesOf(vp, id, rims) {
  const its = vp.items.filter(x => x.id === id && x.mesh), P = [], C = [], seen = new Set(), mid = vp.box([id]).getCenter(new T.Vector3());
  for (const item of its) {
    item.d.faces.forEach((f, i) => { if (f.t === 'PLANE') P.push({ item, kind: 'face', i, s: f.s, point: new T.Vector3(...f.c).applyMatrix4(item.m) }); });
    if (rims) item.d.edges.forEach((f, i) => {
      if (f.t !== 'CIRCLE' || f.s < 2 * Math.PI * f.r * 0.99) return; const c = new T.Vector3(...f.c).applyMatrix4(item.m), k = [...c.toArray(), f.r].map(v => v.toFixed(2)).join(); if (seen.has(k)) return; seen.add(k);
      C.push({ item, kind: 'edge', i, s: f.r, hole: hollow(item, f), point: c });
    });
  }
  const big = Math.max(0, ...P.map(q => q.s)); C.sort((a, b) => b.hole - a.hole || b.s - a.s);
  return [...P.filter(q => q.s > big * 0.004).sort((a, b) => b.s - a.s), ...C].map(q => ({ ...q, n: outward(q, mid) }));
}
/** 圓邊屬於內孔（圓柱面的法向朝向軸心） */
function hollow(item, e) {
  const c = new T.Vector3(...e.c), d = new T.Vector3(...e.d), p = item.d.g.attributes.position, n = item.d.g.attributes.normal, I = item.d.g.index;
  return item.d.faces.some(f => { if (f.t !== 'CYLINDER' || Math.abs(f.r - e.r) > 0.01 || !n) return false; const j = I ? I.getX(f.o) : f.o, v = new T.Vector3().fromBufferAttribute(p, j).sub(c); v.addScaledVector(d, -v.dot(d)); return Math.abs(v.length() - e.r) < 0.05 * e.r + 0.02 && v.dot(new T.Vector3().fromBufferAttribute(n, j)) < 0; });
}
function outward(q, mid) { const n = axisOf(q); if (q.kind === 'edge' && n.dot(q.point.clone().sub(mid)) < 0) n.negate(); return n; }

export class FaceCards {
  /** ctx: {vp, box, pick(hit)} */
  constructor(ctx) { Object.assign(this, ctx, { mine: null, src: null, to: null, more: false, own: true }); this.box.id = 'face-box'; this.box.hidden = true; }
  /** src 要移動的零件；own 為真時也可以挑它自己要用哪一面 */
  open(src, own = true) { Object.assign(this, { src, own, mine: null, to: null, more: false }); const L = this.others(); this.to = L.find(i => S.sel.some(s => rootOf(s.id) === i)) || L[0] || null; this.box.hidden = !this.to; if (this.to) this.draw(); }
  close() { clearTimeout(this.t); this.src = null; this.box.hidden = true; this.box.replaceChildren(); }
  others() { return roots().filter(n => n.type !== 'sketch' && n.id !== this.src && isVisible(n) && this.vp.items.some(x => x.id === n.id && x.mesh)).map(n => n.id); }
  /** 畫面重建後零件物件會換新，用之前重新對應 */
  live(q) { const item = this.vp.items.find(x => x.id === q.item.id && x.k === q.item.k && x.h === q.item.h); return item && { ...q, item }; }
  /** 3D 畫面滑到的面：標示對應的縮圖；停在另一個零件上就換成那一個 */
  over(hit) {
    if (this.box.hidden || this.self) return; clearTimeout(this.t); for (const e of this.box.querySelectorAll('.fc.on3d')) e.classList.remove('on3d'); if (!hit) return; const id = rootOf(hit.item.id);
    if (id !== this.src && id !== this.to && this.others().includes(id)) { this.t = setTimeout(() => { if (this.src) { this.to = id; this.more = false; this.draw(); this.over(hit); } }, 350); return; }
    const e = this.box.querySelector(`.fc[data-key="${CSS.escape(keyOf(hit))}"]`); if (e) { e.classList.add('on3d'); e.scrollIntoView({ block: 'nearest' }); }
  }
  card(q, img, on, run) {
    const show = v => { const l = v && this.live(q); this.self = true; this.vp.hover(l || null, true); this.self = false; }, t = faceName(q);
    return h('button', { class: 'fc' + (on ? ' on' : ''), 'data-key': keyOf(q), 'aria-pressed': String(!!on), title: `${t}${q.kind === 'face' ? `，面積 ${fmt(q.s)} mm²` : ''}`, onpointerenter: () => show(true), onpointerleave: () => show(false), onfocus: () => show(true), onblur: () => show(false), onclick: () => { const l = this.live(q); show(false); if (l) run(l); } }, img, h('span', {}, t));
  }
  draw() {
    const { vp } = this, y = this.box.scrollTop, A = this.own ? facesOf(vp, this.src, false).slice(0, 8) : [], all = facesOf(vp, this.to, true), max = this.more ? 60 : 8, B = all.slice(0, max);
    if (!this.more && all.length > max) { const c = all.filter(q => q.kind === 'edge').slice(0, 4); if (c.length) B.splice(max - c.length, c.length, ...c); } // 孔口至少露出幾個
    const img = vp.faceShots([...A, ...B]), key = this.mine && keyOf(this.mine), L = this.others(), nm = i => node(i)?.name ?? '';
    this.box.replaceChildren(...[
      h('b', {}, `貼到「${nm(this.to)}」的哪一面`), L.length > 1 && h('select', { 'aria-label': '要貼上的零件', onchange: e => { this.to = e.target.value; this.more = false; this.draw(); } }, L.map(i => h('option', { value: i, selected: i === this.to }, nm(i)))),
      h('div', { class: 'fcs', role: 'group', 'aria-label': '貼到哪一面' }, B.map((q, i) => this.card(q, img[A.length + i], false, l => this.pick(l)))),
      all.length > B.length && h('button', { class: 'btn sm', onclick: () => { this.more = true; this.draw(); } }, `顯示全部（${Math.min(60, all.length)}）`),
      A.length > 0 && h('b', {}, `用「${nm(this.src)}」的哪一面貼`),
      A.length > 0 && h('div', { class: 'fcs', role: 'group', 'aria-label': '用哪一面貼' }, h('button', { class: 'fc auto' + (key ? '' : ' on'), 'aria-pressed': String(!key), title: '保留目前方向，由程式選面', onclick: () => { this.mine = null; this.draw(); } }, h('i', {}, '自動'), h('span', {}, '保留方向')), A.map((q, i) => this.card(q, img[i], key === keyOf(q), l => { this.mine = l; this.draw(); }))),
      h('p', { class: 'note' }, '縮圖是正對著那一面看的樣子，橘色是會貼合的位置。滑過會在模型上標示，點一下就貼上。')].filter(Boolean)); this.box.scrollTop = y;
  }
}
