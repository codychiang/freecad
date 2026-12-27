// 自動組裝視窗、拖曳吸附、黏合與手動微調
import { h, ic, toast, modal } from './ui.js';
import { S, api, apiJson, node, roots, rootOf, consumed, commit, building, select } from './store.js';
import { T } from './viewport.js';
import { withProgress } from './progress.js';
import { clash } from './collide.js';

const r4 = v => { const r = Math.round(v * 1e4) / 1e4; return Object.is(r, -0) ? 0 : r; };
const isNum = v => v !== '' && !isNaN(+(v ?? 0));
const add = (v, d) => Math.abs(d) < 1e-6 ? v ?? 0 : isNum(v) ? r4(+(v ?? 0) + d) : `${v} ${d < 0 ? '-' : '+'} ${r4(Math.abs(d))}`;
const mat4 = a => new T.Matrix4().fromArray(a);
const GEARS = new Set(['spur', 'helical', 'herring', 'ringgear', 'double_gear']);
const wait = ms => new Promise(r => setTimeout(r, ms));
const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } };
const keep = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* 僅本次有效 */ } };

// ---------- 黏合：glue 相同的頂層物件一起移動 ----------
export const mates = id => { const g = node(id)?.glue; return g ? roots().filter(n => n.glue === g && n.type !== 'sketch').map(n => n.id) : [id]; };
export const withMates = ids => [...new Set(ids.flatMap(mates))];
/** tight(a, b)：兩件沒有碰到時，通知上提供「貼緊」；tune(id)：打開微調面板 */
export async function glue(ids, tight, tune) {
  const first = ids[0];
  ids = withMates(ids.filter(i => node(i) && node(i).type !== 'sketch' && !consumed().has(i)));
  if (ids.length < 2) { toast('請先按住 Ctrl 選取兩個以上的零件，再按「黏合」'); return; }
  const g = 'g' + Math.random().toString(36).slice(2, 8); commit(() => ids.forEach(i => { node(i).glue = g; }));
  const doc = S.doc, far = tight && ids.length === 2 && await apiJson('joints/apart', { doc: { params: doc.params, nodes: doc.nodes }, ids }).then(r => r.apart, () => false);
  toast(`已把 ${ids.length} 件黏在一起。移動時可在微調面板選「只動選到的」或「整組一起動」${far ? '。這兩件目前沒有碰到' : ''}`, 'ok', far ? { label: '貼緊', run: () => S.doc === doc && ids.every(node) && tight(...ids) } : tune && { label: '微調位置', run: () => S.doc === doc && node(first) && tune(first) });
}
export function unglue(ids) {
  const all = withMates(ids).filter(i => node(i).glue); if (!all.length) return;
  commit(() => { all.forEach(i => { delete node(i).glue; }); }); toast(`已解除 ${all.length} 件的黏合`, 'ok');
}
export const glueToggle = (ids, tight, tune) => { ids = ids.filter(i => !consumed().has(i)); const g = new Set(ids.map(i => node(i)?.glue)); if (ids.length && g.size === 1 && [...g][0]) unglue(ids); else glue(ids, tight, tune); };

/** 運動軸心跟著零件移動；轉到其他主軸時一併換軸 */
function moveMotion(m, D) {
  if (!m) return;
  const K = 'xyz', ax = m.axis || 'z', d = new T.Vector3(+(ax === 'x'), +(ax === 'y'), +(ax === 'z')).transformDirection(D), a = d.toArray(), i = a.findIndex(v => Math.abs(v) > 0.9999); if (i < 0) return;
  if (K[i] !== ax || a[i] < 0) {
    if (m.kind === 'path' || ['cx', 'cy', 'cz'].some(k => !isNum(m[k]))) return;
    m.axis = K[i]; if (a[i] < 0) for (const k of ['ratio', 'spin', 'stroke', 'angle']) if (m[k] !== undefined && !(k === 'ratio' && ['slide', 'swing'].includes(m.kind))) m[k] = isNum(m[k]) ? r4(-m[k]) : `-(${m[k]})`;
  }
  if (m.kind === 'slide') return;
  const c = ['cx', 'cy', 'cz'].map(k => isNum(m[k]) ? +(m[k] ?? 0) : null);
  if (c.every(v => v !== null)) { const q = new T.Vector3(...c).applyMatrix4(D).toArray(); ['cx', 'cy', 'cz'].forEach((k, j) => { m[k] = r4(q[j]); }); }
  else { const t = new T.Vector3().setFromMatrixPosition(D).toArray(); ['cx', 'cy', 'cz'].forEach((k, j) => { m[k] = add(m[k], t[j]); }); }
}
/** 平移頂層物件（含黏合的），不必等重建完成 */
export function translate(ids, v, key, run = commit) {
  const D = new T.Matrix4().makeTranslation(...v);
  run(() => { for (const i of ids) { const n = node(i); n.pos = [0, 1, 2].map(k => add(n.pos?.[k], v[k])); moveMotion(n.motion, D); } }, key);
}

/** 新零件的空位：從上方看不和 others 重疊、離原位最近的平移量 [x, y]；本來就沒重疊時為 null */
export function freeSpot(me, others, gap = 10) {
  others = others.filter(b => !b.isEmpty()); const hit = (x, y, g) => others.some(b => me.min.x + x < b.max.x + g && me.max.x + x > b.min.x - g && me.min.y + y < b.max.y + g && me.max.y + y > b.min.y - g);
  if (!hit(0, 0, -0.05)) return null;
  const xs = [0], ys = [0]; // 只需試每個零件的四邊外側
  for (const b of others) { xs.push(Math.ceil(b.max.x + gap - me.min.x), Math.floor(b.min.x - gap - me.max.x)); ys.push(Math.floor(b.min.y - gap - me.max.y), Math.ceil(b.max.y + gap - me.min.y)); }
  let best = null; for (const x of new Set(xs)) for (const y of new Set(ys)) { const c = Math.hypot(x, y) * (x < 0 || y > 0 ? 1.25 : 1); if ((!best || c < best[0]) && !hit(x, y, gap - 0.01)) best = [c, x, y]; } // 距離相近時優先放右側或前側
  return best.slice(1);
}

export class Adjust {
  /** ctx: {vp, placeOf, renderProps, gizmo():目前模式, picked():選取的頂層零件 id, sync(), box} */
  constructor(ctx) {
    Object.assign(this, ctx, { step: load('nudge', 1), ang: load('nudgeA', 15), magnet: load('magnet', true), solo: load('soloMove', true), apart: load('apart', true), held: new Set(), st: null });
    this.box.id = 'adjust-box'; this.box.hidden = true; addEventListener('blur', () => this.halt?.()); this.initTips();
  }
  /** 整組黏合件；接合、貼附與修正用 */
  ids(id) { return mates(id); }
  /** 手動移動時實際要動的零件：只動選到的，或黏合的整組 */
  own(ids) { return this.solo ? [...ids] : withMates(ids); }
  range() { return Math.min(12, Math.max(0.6, this.vp.pxSize() * 16)); }
  loc(id) { const l = S.res.nodes[id]?.loc; return l && mat4(l); }
  near(id, M, extra = {}) { return apiJson('snap', { doc: { params: S.doc.params, nodes: S.doc.nodes, layers: S.doc.layers }, id, m: M.elements, r: this.range(), skip: this.own([id]), ...extra }); }
  /** 只動選到的零件時，和其他零件記住的接合要改記新位置，而不是把對方拉過來 */
  hold(ids) { if (this.solo) ids.forEach(i => this.held.add(i)); }
  /** 以世界變換 D 移動一組物件；main 為主要物件，motion 為吸附時算出的連動 */
  moveBy(D, ids, main, motion, key) { this.hold(ids); commit(() => { this.shift(ids.map(i => [i, D])); if (motion && main) this.setMotion(main, motion); }, key); this.renderProps(); }
  /** 目前所有頂層零件的世界變換 */
  locs() { return Object.fromEntries(roots().map(n => [n.id, this.loc(n.id)]).filter(q => q[1])); }
  setMotion(id, m) { const n = node(id); if (!n.motion?.kind || n.motion.kind === 'rotate') n.motion = m; }
  /** 在 commit／amend 內呼叫：[[id, 世界變換]]；沒動到的欄位保留原本的算式 */
  shift(list, locs) {
    for (const [i, D] of list) {
      const n = node(i), l = locs ? locs[i] : this.loc(i); if (!n || !l) continue; const a = this.placeOf(D.clone().multiply(l)), o = this.placeOf(l);
      for (const k of ['pos', 'rot']) n[k] = a[k].map((v, j) => { const e = Math.abs(v - o[k][j]); return Math.min(e, k === 'rot' ? Math.abs(e - 360) : e); }).map((e, j) => e < 2e-4 ? n[k]?.[j] ?? a[k][j] : r4(a[k][j]));
      moveMotion(n.motion, D);
    }
  }
  /** 貼附：整組黏合件一起放到指定位置 */
  drop(id, M) { const l = this.loc(id); if (!l) return; commit(() => this.shift(this.ids(id).map(i => [i, M.clone().multiply(l.clone().invert())]))); this.renderProps(); }

  // ---------- 磁鐵：移動途中就吸住 ----------
  setApart(v) { this.apart = v; keep('apart', v); this.key = null; this.sync(); }
  setMagnet(v) { this.magnet = v; keep('magnet', v); this.sync(); }
  /** 開始移動：ids 為選取的零件，all 為實際會動的，at 為游標位置，redo 在吸附結果晚到時重畫 */
  begin(ids, all, at, redo) {
    const s = this.body(all, { main: ids.length === 1 ? ids[0] : null, redo, lock: null, face: null, busy: false }); s.l = s.main && this.loc(s.main); const z = this.vp.box(all).getSize(new T.Vector3()); s.foot = n => Math.abs(n.x) * z.y * z.z + Math.abs(n.y) * z.x * z.z + Math.abs(n.z) * z.x * z.y;
    const f = this.flat(this.vp.under(at, all)); if (f && Math.abs(this.low(f.n) - f.w) < 0.05) s.rest = f; // 本來就貼在這個面上：沿面滑動，不跳到游標中央
  }
  /** 移動中的零件；start 為畫面位置之外已經移動的量 */
  body(all, more, start = new T.Vector3()) {
    const s = this.st = { all, its: this.vp.items.filter(x => x.mesh && all.includes(x.id)), b0: this.vp.box(all), low: new Map(), sides: new Map(), good: start.clone(), ...more }; s.c = s.b0.getCenter(new T.Vector3());
    s.others = this.vp.items.filter(x => x.mesh && !x.ghost && x.kind !== 'sketch' && !all.includes(x.id)).map(x => ({ x, b: this.vp.box([x.id]) })); s.own = s.its.map(x => ({ x, b: new T.Box3(new T.Vector3(...x.d.bbox[0]), new T.Vector3(...x.d.bbox[1])).applyMatrix4(x.m) }));
    s.free = new Set(); if (this.apart) for (let q; (q = this.bump(start));) s.free.add(q); return s; // 一開始就重疊的（咬合、緊配合、要挖洞的）不擋，分開後才算
  }
  /** 平移 v 時會穿進哪個零件；沒有就回傳 undefined。but 為正在對準的零件，可容許緊配合 */
  bump(v, but) {
    const s = this.st, ok = q => q.x.id !== but && !s.free.has(q);
    if (s.near && ok(s.near) && this.into(s.near, v)) return s.near; // 上一次擋住的先查，通常還是它
    return s.others.find(q => q !== s.near && ok(q) && this.into(q, v) && (s.near = q));
  }
  /** 平移 v 時兩件的外框是否交疊；交疊但沒穿入，就是套著、裝在裡面 */
  meet(q, v) { return this.st.own.some(({ b: a }) => !['x', 'y', 'z'].some(k => Math.min(a.max[k] + v[k], q.b.max[k]) - Math.max(a.min[k] + v[k], q.b.min[k]) < 0.05)); }
  /** 從 o 平移到 to 的途中會撞到誰（list 為要檢查的零件）。每一小步都查，滑鼠移得再快也不會穿過去。回傳 {q, a, b}：a 還可以、b 已經撞到（路徑比例） */
  wall(o, to, list) {
    const s = this.st, z = s.b0.getSize(new T.Vector3()), all = s.b0.clone().translate(o).union(s.b0.clone().translate(to)), l = list.filter(q => all.intersectsBox(q.b)); if (!l.length) return null;
    const n = Math.min(400, Math.ceil(o.distanceTo(to) / Math.min(1, Math.max(0.3, Math.min(z.x, z.y, z.z) / 4)))), p = new T.Vector3(); if (l.includes(s.near)) l.unshift(...l.splice(l.indexOf(s.near), 1));
    for (let i = 1; i <= n; i++) { p.copy(o).lerp(to, i / n); const q = l.find(q => this.into(q, p)); if (q) return { q: s.near = q, a: (i - 1) / n, b: i / n }; }
    return null;
  }
  /** 套住的零件可以從哪個軸向拉出來 */
  way(q) {
    const s = this.st; if (q.way !== undefined) return q.way; const L = q.b.getSize(new T.Vector3()).add(s.b0.getSize(new T.Vector3()));
    for (const k of [2, 0, 1]) for (const g of [1, -1]) if (!this.wall(s.good, s.good.clone().setComponent(k, s.good.getComponent(k) + g * L.getComponent(k)), [q])) return q.way = k; return q.way = null;
  }
  into(q, v) {
    const D = new T.Matrix4().makeTranslation(v), b = q.b;
    return this.st.own.some(({ x, b: a }) => !['x', 'y', 'z'].some(k => Math.min(a.max[k] + v[k], b.max[k]) - Math.max(a.min[k] + v[k], b.min[k]) < 0.05) && clash(x.d.g, q.x.d.g, q.x.m.clone().invert().multiply(D).multiply(x.m)));
  }
  /** 對齊等一次移到定位的操作：moves 為 [[id...], 平移] 清單，axis 為要保持對齊的軸。
   *  會疊到別的零件時，往另一個水平方向移開到剛好貼著；回傳每組另外要移的 [軸, 距離] 或 null */
  arrange(moves, axis) {
    if (!this.apart || this.st) return moves.map(() => null); const wait = new Set(moves.flatMap(m => m[0])), put = new Map(), out = moves.map(() => null);
    for (const [ids, d, n] of moves.map(([a, b], i) => [a, b, i]).sort((p, q) => (p[1].lengthSq() > 1e-10) - (q[1].lengthSq() > 1e-10))) { // 沒有要動的先定位
      const s = this.body(ids, {}), v = d.clone(), stuck = new Set([...s.free].map(q => q.x)); ids.forEach(i => wait.delete(i)); s.free = new Set();
      s.others = s.others.filter(q => !wait.has(q.x.id) && !stuck.has(q.x)).map(q => { const w = put.get(q.x.id); return w ? { x: { ...q.x, m: new T.Matrix4().makeTranslation(w).multiply(q.x.m) }, b: q.b.clone().translate(w) } : q; });
      if (this.bump(v)) {
        let best = null; for (const k of [0, 1].filter(k => k !== axis)) for (const g of [1, -1]) { const w = v.clone(); let q, c = 0; while ((q = this.bump(w)) && c++ < 200) w.setComponent(k, g > 0 ? q.b.max.getComponent(k) - s.b0.min.getComponent(k) : q.b.min.getComponent(k) - s.b0.max.getComponent(k)); const e = w.getComponent(k) - v.getComponent(k); if (!q && (!best || Math.abs(e) < Math.abs(best[1]) - 1e-6)) best = [k, r4(e)]; }
        if (best) { v.setComponent(best[0], v.getComponent(best[0]) + best[1]); out[n] = best; }
      }
      ids.forEach(i => put.set(i, v)); this.st = null;
    }
    return out;
  }
  /** 不穿進其他零件的平移：從上一個可行位置朝 v 走到碰到為止，再沿著表面滑 */
  clear(v, mask, but, tele) {
    const s = this.st; s.block = s.caught = null; if (!this.apart) { s.good.copy(v); return v; }
    for (const q of s.free) if (!this.into(q, v)) s.free.delete(q);
    const all = s.others.filter(q => !s.free.has(q) && q.x.id !== (tele || s.used?.kind === 'mesh' || !mask.every(Boolean) ? but : null)), nest = all.filter(q => this.meet(q, s.good));
    // tele：游標已移到對方的面上，可以直接放上去；但套在孔裡的還是要沿路拉出來
    const in0 = this.wall(s.good, v, tele ? nest : all), hit = in0?.q || this.bump(v, but); if (!hit) { if (!(tele && s.others.some(q => !nest.includes(q) && this.meet(q, v)))) s.good.copy(v); return v; } // 吸進孔裡只是預覽，沒放開前可以直接離開
    s.block = hit.x.id; if (nest.includes(in0?.q)) s.caught = in0.q;
    const p = s.good.clone(); for (let k = 0; k < 3; k++) if (!mask[k]) p.setComponent(k, v.getComponent(k)); if (!mask.every(Boolean) && this.bump(p, but)) p.copy(s.good);
    const go = to => { if (p.distanceTo(to) < 0.01) return; const w = to === v && p.equals(s.good) ? in0 : this.wall(p, to, all); if (!w && !this.bump(to, but)) { p.copy(to); return; } let a = w ? w.a : 0, b = w ? w.b : 1; const o = p.clone(), n = Math.min(12, Math.ceil(Math.log2(o.distanceTo(to) * (b - a) / 0.05))); for (let i = 0; i < n; i++) { const m = (a + b) / 2; if (this.bump(o.clone().lerp(to, m), but)) b = m; else a = m; } p.copy(o.lerp(to, a)); };
    go(v); for (const k of [0, 1, 2].filter(k => mask[k]).sort((a, b) => Math.abs(v.getComponent(b) - p.getComponent(b)) - Math.abs(v.getComponent(a) - p.getComponent(a)))) go(p.clone().setComponent(k, v.getComponent(k)));
    const done = [], w = p.clone(); for (let f; done.length < 3 && (f = this.close(w, mask, 0.2, done));) done.push(f); if (!this.bump(w, but)) p.copy(w); // 剛好貼齊平面
    s.good.copy(p); return p;
  }
  /** 平面的世界法向與位置；不是平面時為 null */
  flat(h) {
    const f = h?.item.d.faces[h.i]; if (f?.t !== 'PLANE') return null; const n = new T.Vector3(...f.d).transformDirection(h.item.m); if (n.dot(h.point.clone().sub(this.vp.cam.position)) > 0 && this.vp.cam === this.vp.persp) n.negate();
    return { n, w: n.dot(h.point), p: h.point.clone(), h };
  }
  /** 游標下的平面。滑到孔上時游標會穿過去，這時沿用原本那個面，才能對準孔 */
  over(at) {
    const s = this.st, h = this.vp.under(at, s.all), f = this.flat(h), o = s.on; if (f && !(o && f.h.item.id === o.h.item.id && f.n.dot(o.n) > 0.99999 && f.w < o.w - 0.05 && f.h.item.d.faces[f.h.i].s < s.foot(f.n))) return s.on = f; // 盲孔底太小放不下，留在外面
    if (o && (!h || o.n.dot(h.point) < o.w + 0.05)) { const p = this.vp.ray(at).ray.intersectPlane(new T.Plane(o.n, -o.w), new T.Vector3()); if (p && this.vp.box([o.h.item.id]).expandByScalar(0.01).containsPoint(p)) return { ...o, p }; }
    return s.on = f;
  }
  /** 移動中的零件沿 n 方向的最低點 */
  low(n) {
    const s = this.st, k = n.toArray().map(v => v.toFixed(6)).join(); if (s.low.has(k)) return s.low.get(k); let m = Infinity;
    for (const x of s.its) { const e = x.m.elements, a = x.d.g.attributes.position.array, u = [0, 4, 8, 12].map(j => n.x * e[j] + n.y * e[j + 1] + n.z * e[j + 2]); for (let i = 0; i < a.length; i += 3) { const v = u[0] * a[i] + u[1] * a[i + 1] + u[2] * a[i + 2]; if (v + u[3] < m) m = v + u[3]; } }
    s.low.set(k, m); return m;
  }
  /** 零件外側可以貼的面：平面，以及圓柱、球等在最外緣的切面（curved） */
  sides(x) {
    const s = this.st; if (s.sides.has(x)) return s.sides.get(x);
    const box = new T.Box3(), all = [], I = x.d.g.index.array, a = x.d.g.attributes.position.array, p = new T.Vector3(), q = { x, box, all }; s.sides.set(x, q);
    for (const f of x.d.faces) {
      const b = new T.Box3(); for (let i = f.o; i < f.o + f.n; i++) b.expandByPoint(p.fromArray(a, I[i] * 3).applyMatrix4(x.m)); box.union(b);
      if (f.t === 'PLANE' && f.n) { const n = new T.Vector3(...f.d).transformDirection(x.m); all.push({ n, w: n.dot(p), b, h: { item: x, kind: 'face', i: x.d.faces.indexOf(f) } }); }
    }
    for (let k = 0; k < 3; k++) for (const g of [1, -1]) { const n = new T.Vector3().setComponent(k, g), w = g > 0 ? box.max.getComponent(k) : -box.min.getComponent(k); if (!all.some(f => f.n.dot(n) > 0.9999 && Math.abs(f.w - w) < 0.05)) all.push({ n, w, b: box, k, curved: true, h: { item: x } }); }
    const round = [0, 1, 2].filter(k => all.some(f => f.curved && f.k === k)); for (const f of all) if (f.curved) f.mid = round.filter(k => k !== f.k);
    return q;
  }
  /** 沒有把游標移到對方的面上，只是把零件拖近：找最近、可以貼上去的面。v 為目前平移，done 為已經貼住的面 */
  close(v, mask, R, done = []) {
    const s = this.st, me = s.b0.clone().translate(v), wide = me.clone().expandByScalar(R), eps = 0.2; let best = null;
    for (const x of this.vp.items) {
      if (!x.mesh || x.ghost || x.kind === 'sketch' || s.all.includes(x.id) || !this.vp.box([x.id]).intersectsBox(wide)) continue; const { box, all } = this.sides(x);
      for (const f of all) {
        const u = f.n.toArray(); if (u.some((c, k) => !mask[k] && Math.abs(c) > 1e-4) || done.some(g => Math.abs(g.n.dot(f.n)) > 1e-3)) continue;
        const d = f.w - this.low(f.n) - v.dot(f.n); f.rest ??= Math.abs(d + v.dot(f.n)) < 0.05; // d 小於 0 是還沒碰到，大於 0 是已經穿入
        if (f.rest && d < 0.005) { if (d < -R) f.rest = false; continue; } // 原本就貼著：可以直接拉開
        if (d < -R || d > R * 1.5 || best && Math.abs(d) >= Math.abs(best.d)) continue;
        const k = u.findIndex(c => Math.abs(c) > 0.9999), ax = [0, 1, 2].filter(j => j !== k), at = (b, j) => [b.min.getComponent(j), b.max.getComponent(j)];
        if (ax.some(j => { const [a, b] = at(me, j), [l, h] = at(f.b, j), g = k < 0 ? Math.abs(d) : -eps; return Math.min(b, h) - Math.max(a, l) < -g; })) continue;
        if (f.mid?.some(j => { const [a, b] = at(me, j), [l, h] = at(box, j); return (l + h) / 2 < a || (l + h) / 2 > b; })) continue;
        f.top ??= f.curved || (k < 0 ? !x.d.g.attributes.position.array.some((_, i, a) => i % 3 === 0 && f.n.dot(new T.Vector3(a[i], a[i + 1], a[i + 2]).applyMatrix4(x.m)) > f.w + 0.05) : f.w > (u[k] > 0 ? box.max.getComponent(k) : -box.min.getComponent(k)) - 0.05);
        if (!f.top && ax.some(j => { const [a, b] = at(me, j), [l, h] = at(f.b, j); return a < l - eps || b > h + eps; })) continue; // 凹進去的面：放得下才貼
        best = { ...f, d, k, box };
      }
    }
    if (best) v.addScaledVector(best.n, best.d); return best;
  }
  /** 貼上後，邊緣或中心差一點點就順便對齊 */
  edge(v, f, mask, r) {
    const s = this.st; if (f.k < 0) return;
    for (let j = 0; j < 3; j++) if (j !== f.k && mask[j] && !f.also?.some(g => Math.abs(g.n.getComponent(j)) > 1e-3)) {
      const a = s.b0.min.getComponent(j) + v.getComponent(j), b = s.b0.max.getComponent(j) + v.getComponent(j), l = f.box.min.getComponent(j), h = f.box.max.getComponent(j), e = [(l + h - a - b) / 2, l - a, h - b].sort((p, q) => Math.abs(p) - Math.abs(q))[0];
      if (Math.abs(e) < r) v.setComponent(j, v.getComponent(j) + e);
    }
  }
  /** 平移 v 後的範圍，以及附近零件的範圍（最多 12 件），用來找對齊 */
  around(v) {
    const s = this.st, ax = [0, 1, 2], e = (k, g) => new T.Vector3().setComponent(k, g); s.me ??= new T.Box3(new T.Vector3(...ax.map(k => this.low(e(k, 1)))), new T.Vector3(...ax.map(k => -this.low(e(k, -1)))));
    s.byId ??= [...new Map(s.others.map(q => [q.x.id, q.b]))].map(([id, b]) => ({ id, b, its: s.others.filter(q => q.x.id === id).map(q => q.x) })); const me = s.me.clone().translate(v), gap = b => Math.hypot(...ax.map(k => Math.max(0, b.min.getComponent(k) - me.max.getComponent(k), me.min.getComponent(k) - b.max.getComponent(k))));
    const near = s.byId.map(q => ({ q, d: gap(q.b) })).sort((a, b) => a.d - b.d).slice(0, 12); for (const { q } of near) q.box ??= q.its.reduce((b, x) => b.union(this.sides(x).box), new T.Box3()); return { me, near };
  }
  /** 可以對齊的軸：能動、沒被貼住的面固定；沿水平面移動時不看高度 */
  loose(mask) { const s = this.st, z = Math.abs(s.D.elements[14]) > 1e-6, f = s.face ? [s.face, ...(s.face.also || [])] : []; return [0, 1, 2].filter(k => mask[k] && (k < 2 || z) && !f.some(g => Math.abs(g.n.getComponent(k)) > 1e-3)); }
  /** 邊緣對邊緣、中心對中心，差幾個像素就吸過去 */
  line(v, mask) {
    const s = this.st, { me, near } = this.around(v), r = this.vp.pxSize(s.c.clone().add(v)) * 7;
    for (const k of this.loose(mask)) {
      const a = me.min.getComponent(k), b = me.max.getComponent(k); let best = null;
      for (const { q } of near) { const l = q.box.min.getComponent(k), h = q.box.max.getComponent(k); for (const e of [(l + h - a - b) / 2, l - a, h - b, h - a, l - b]) if (Math.abs(e) < r && (best === null || Math.abs(e) < Math.abs(best) - 1e-4)) best = e; }
      if (best !== null) v.setComponent(k, v.getComponent(k) + best);
    }
    return v;
  }
  /** 畫出目前對齊的線：每條穿過兩件零件，同一條線只畫最近的一件。不吸附時（磁鐵關閉、按著 Alt）靠近幾個像素就先畫，並寫出還差多少。回傳說明文字 */
  aligned(v, mask) {
    const s = this.st, { me, near } = this.around(v), px = this.vp.pxSize(s.c.clone().add(v)), tol = s.off || !this.magnet ? Math.max(0.02, px * 6) : 0.02, segs = [], text = [], C = (b, k, i) => i === 1 ? (b.min.getComponent(k) + b.max.getComponent(k)) / 2 : (i ? b.max : b.min).getComponent(k);
    for (const k of this.loose(mask)) for (const i of [1, 0, 2]) {
      const at = C(me, k, i), t = near.flatMap(({ q }) => (i === 1 ? [1] : [0, 2]).map(j => ({ q, j, e: Math.abs(C(q.box, k, j) - at) }))).filter(t => t.e < tol).sort((a, b) => Math.abs(a.e - b.e) < 0.02 ? 0 : a.e - b.e)[0]; if (!t) continue; const w = C(t.q.box, k, t.j);
      const o = [0, 1, 2].filter(j => j !== k), gap = j => Math.max(C(t.q.box, j, 0) - C(me, j, 2), C(me, j, 0) - C(t.q.box, j, 2)), m = gap(o[0]) >= gap(o[1]) ? o[0] : o[1], n = o.find(j => j !== m), p = new T.Vector3().setComponent(k, w).setComponent(n, n === 2 ? C(me, n, 0) : C(me, n, 1)), z = p.clone();
      p.setComponent(m, Math.min(C(me, m, 0), C(t.q.box, m, 0)) - px * 14); z.setComponent(m, Math.max(C(me, m, 2), C(t.q.box, m, 2)) + px * 14); segs.push([p.toArray(), z.toArray()]);
      const side = i === 1 ? '中心' : [['左', '右'], ['前', '後'], ['下', '上']][k][t.j ? 1 : 0] + '緣', l = `「${node(rootOf(t.q.id))?.name ?? ''}」${side}` + (t.e < 0.02 ? '' : `（差 ${r4(Math.round(t.e * 100) / 100)} mm）`); if (!text.includes(l)) text.push(l);
    }
    const key = JSON.stringify(segs); if (key !== s.seg) { s.seg = key; this.vp.guides(segs); } return text.length ? '對齊 ' + text.slice(0, 2).join('、') : '';
  }
  /** 吸附、對齊、避開其他零件，並畫出對齊線 */
  stick(D, at, mask = [1, 1, 1], off = false, pass = false) {
    const s = this.st; if (!s) return D; const E = this.settle(D, at, mask, off, pass), t = this.aligned(new T.Vector3().setFromMatrixPosition(E), mask); if (t && !s.block && !s.used && !s.warn) this.say([this.stuck() && `已吸附：${this.stuck()}`, t].filter(Boolean).join('；')); return E;
  }
  /** D 為滑鼠算出的平移；回傳吸附並避開其他零件後的變換。mask 為可動的軸，off 時不吸附，pass 時可以穿過 */
  settle(D, at, mask, off, pass) {
    const s = this.st; s.pass = pass; let E = this.pull(D, at, mask, off); s.block = null; if (!off && this.magnet && !s.used) E = new T.Matrix4().makeTranslation(this.line(new T.Vector3().setFromMatrixPosition(E), mask)); if (pass) { const v = new T.Vector3().setFromMatrixPosition(E); if (!this.apart || !this.bump(v)) s.good.copy(v); return E; } // 記住穿過去之後的位置，先放開 Alt 也不會彈回
    const but = s.used?.with, v = new T.Vector3().setFromMatrixPosition(E), snapped = s.face || s.used; let p = this.clear(v.clone(), mask, but, snapped && s.over), id = s.block;
    if (id && snapped) { const w = new T.Vector3().setFromMatrixPosition(D); p = this.clear(w, mask); id = s.block; s.face = s.used = null; this.vp.hover(null); } if (!id) { if (snapped && !s.face && !s.used) this.say(''); return p.equals(v) ? E : new T.Matrix4().makeTranslation(p); }
    const nm = node(rootOf(id))?.name ?? '', k = s.caught && this.way(s.caught); this.say(k != null ? `套在「${nm}」裡，往這邊拉不出來；按 ${'XYZ'[k]} 沿孔的方向拉，或按住 Alt 直接穿過` : `被「${nm}」擋住，不能重疊；按住 Alt 可穿過`, true); return new T.Matrix4().makeTranslation(p);
  }
  pull(D, at, mask, off) {
    const s = this.st; Object.assign(s, { D, at, mask, off }); const full = mask.every(Boolean), v = new T.Vector3().setFromMatrixPosition(D); s.face = s.used = null;
    if (off || !this.magnet) { s.lock = s.want = s.warn = null; s.over = false; this.vp.hover(null); this.say(''); return D; }
    let f = this.over(at); s.over = !!f && full; const R = Math.min(25, Math.max(1, this.vp.pxSize(s.c.clone().add(v)) * 32));
    if (f && full && Math.abs(f.n.z) < 0.7) { const g = this.close(v.clone(), mask, R); if (g && g.n.dot(f.n) > 0.9999 && g.h.item === f.h.item) f = null; } // 從旁邊靠過去：保留原本的高度與前後位置
    if (f && full) {
      const same = s.rest && s.rest.n.dot(f.n) > 0.99999 && Math.abs(s.rest.w - f.w) < 0.05; v.copy(same ? f.p.clone().sub(s.rest.p) : f.p.clone().sub(s.c));
      for (let k = 0; k < 3; k++) v.setComponent(k, Math.round(v.getComponent(k) * 100) / 100);
      v.addScaledVector(f.n, f.w - this.low(f.n) - v.dot(f.n));
    } else if (f) { const d = f.w - this.low(f.n) - v.dot(f.n); if (f.n.toArray().some((c, k) => !mask[k] && Math.abs(c) > 1e-4) || Math.abs(d) > this.range()) f = null; else v.addScaledVector(f.n, d); }
    if (f) { if (full) this.close(v, mask, R, [f]); } else if ((f = this.close(v, mask, R))) { f.also = []; for (let g; f.also.length < 2 && (g = this.close(v, mask, R, [f, ...f.also]));) f.also.push(g); this.edge(v, f, mask, R * 0.4); }
    let E = new T.Matrix4().makeTranslation(v); s.face = f; const q = s.lock;
    if (s.main && s.l) {
      const key = v.toArray().map(c => c.toFixed(3)).join(); if (key !== s.key && !s.end) { s.key = key; s.want = { E, S: null }; // 有頭的零件（螺絲、銷）：原點貼在面上再查一次，靠近孔時直接坐進孔口
        if (f && full) { const e = s.l.elements, o = f.n.x * e[12] + f.n.y * e[13] + f.n.z * e[14]; if (Math.abs(f.n.x * e[8] + f.n.y * e[9] + f.n.z * e[10]) > 0.9999 && this.low(f.n) < o - 0.05) s.want.S = new T.Matrix4().makeTranslation(v.clone().addScaledVector(f.n, f.w - o - v.dot(f.n))); }
        this.ask(s);
      }
      if (q && q.at.distanceTo(v) <= q.r * 0.6 && !(q.kind === 'face' && (!f || f.also))) { // 太遠就脫離；晚到的結果只用在附近
        const w = new T.Vector3().setFromMatrixPosition(q.D); if (full) { E = q.D.clone(); s.used = q; } else if (q.kind !== 'mesh') { const d = w.sub(q.at); if (mask.some((m, k) => m && Math.abs(d.getComponent(k)) > 1e-4)) { mask.forEach((m, k) => { if (m) v.setComponent(k, q.at.getComponent(k) + d.getComponent(k)); }); E = new T.Matrix4().makeTranslation(v); s.used = q; } }
      }
    }
    this.vp.hover(f?.h.kind ? f.h : null); const t = this.stuck(); this.say(t ? `已吸附：${t}` : s.warn || '', !t); return E;
  }
  stuck() { const s = this.st, side = f => { const k = f.n.toArray().findIndex(c => Math.abs(c) > 0.9999); return k < 0 ? '表面' : [['右', '左'], ['後', '前'], ['上', '下']][k][f.n.getComponent(k) > 0 ? 0 : 1] + '面'; }; return s.used ? s.used.text : s.face ? `「${node(s.face.h.item.id)?.name ?? ''}」${side(s.face)}` : ''; }
  /** 向後端查附近的孔、軸、齒輪與可對齊的面；一次只查一個，永遠查最新的位置 */
  async ask(s) {
    if (s.busy) return; s.busy = true;
    while (s.want && this.st === s) {
      const { E, S: seat } = s.want, r0 = this.range(), ask = M => this.near(s.main, M.clone().multiply(s.l), { skip: s.all }); s.want = null; let r; try { r = seat && await ask(seat); if (r?.kind !== 'coax') r = await ask(E); } catch { break; }
      if (this.st !== s || s.off || !this.magnet) break;
      s.lock = r.m ? { D: mat4(r.m).multiply(s.l.clone().invert()), at: new T.Vector3().setFromMatrixPosition(E), r: r0, text: r.text, with: r.with, kind: r.kind, motion: r.motion } : null; s.warn = r.warn; if (!s.end) s.redo?.(); await wait(20);
    }
    s.busy = false;
  }
  /** 放開：等還沒算完的結果，再以最後的位置套用 */
  async finish() {
    const s = this.st; if (!s) return; s.end = true; const doc = S.doc; for (let i = 0; s.busy && i < 150; i++) await wait(10);
    if (this.st !== s) return; const D = s.D && this.stick(s.D, s.at, s.mask, s.off, s.pass), q = s.used, f = s.face, t = D && this.stuck(), warn = !t && s.warn; this.stop(); if (!D || S.doc !== doc || s.all.some(i => !node(i))) return;
    this.moveBy(D, s.all, s.main, q?.motion); const to = q?.with || (f && rootOf(f.h.item.id));
    if (t) toast(`已吸附：${t}`, 'ok', s.main && to && node(to) && !(node(s.main).glue && node(s.main).glue === node(to).glue) ? { label: '黏在一起', run: () => glue([s.main, to]) } : undefined); else if (warn) toast(warn, 'err');
  }
  stop() { this.st = null; this.vp.guides([]); this.vp.hover(null); this.say(''); }
  say(t, bad) { for (const e of document.querySelectorAll('#adjust-box .say,#hint .say')) { e.textContent = t; e.classList.toggle('bad', !!bad); } }

  // ---------- 微調 ----------
  nudge(k, s) { const ids = this.picked(); if (!ids.length) return; const v = [0, 0, 0], all = this.own(ids); v[k] = this.room(all, k, s); this.hold(all); if (v[k]) translate(all, v, 'nudge' + ids); this.renderProps(); if (v[k] !== s) this.say(this.stop1 || ''); }
  /** 沿 k 軸走 s 會碰到別的零件時，只走到剛好貼著 */
  room(all, k, s) {
    if (!this.apart || this.st || all.some(i => !this.loc(i))) return s; const n = node(all[0]), l = this.loc(all[0]), at = this.placeOf(l).pos, o = new T.Vector3(...[0, 1, 2].map(j => isNum(n.pos?.[j]) ? +(n.pos?.[j] ?? 0) - at[j] : 0)); // 上一格還沒重建完時，畫面位置會落後
    this.body(all, {}, o); const t = o.clone().setComponent(k, o.getComponent(k) + s), p = this.clear(t, [0, 1, 2].map(j => +(j === k))), id = this.st.block; this.st = null; if (!id) return s;
    this.stop1 = `碰到「${node(rootOf(id))?.name ?? ''}」，不能重疊`; const d = r4(p.getComponent(k) - o.getComponent(k)); return Math.abs(d) < 0.02 || d * s < 0 ? 0 : d;
  }
  /** 方向鍵：依目前視角決定左右與前後 */
  arrow(key, e) {
    const s = r4(this.step * (e.shiftKey ? 5 : e.altKey ? 0.1 : 1)); if (key === 'pageup' || key === 'pagedown') return this.nudge(2, key === 'pageup' ? s : -s);
    const R = new T.Vector3().setFromMatrixColumn(this.vp.cam.matrixWorld, 0), i = Math.abs(R.x) >= Math.abs(R.y) ? 0 : 1, sg = Math.sign(R.getComponent(i)) || 1;
    if (key === 'arrowright' || key === 'arrowleft') return this.nudge(i, s * sg * (key === 'arrowright' ? 1 : -1));
    this.nudge(1 - i, s * (i ? -sg : sg) * (key === 'arrowup' ? 1 : -1));
  }
  /** 旋轉中心：單件用它的原點；多件用各零件中心的平均，連續旋轉時不會飄移 */
  pivot(ids) {
    if (ids.length === 1) return new T.Vector3().setFromMatrixPosition(this.loc(ids[0])); const c = new T.Vector3(); let n = 0;
    for (const i of ids) for (const p of S.res.nodes[i]?.parts || []) { const b = this.vp.items.find(x => x.h === p.h)?.d.bbox; c.add(new T.Vector3(...(b ? [0, 1, 2].map(k => (b[0][k] + b[1][k]) / 2) : [0, 0, 0])).applyMatrix4(mat4(p.m))); n++; }
    return n ? c.divideScalar(n) : c;
  }
  turn(k, deg) {
    const ids = this.picked(); if (!ids.length || building() || ids.some(i => !this.loc(i))) return;
    const c = this.pivot(ids), ax = new T.Vector3(+(k === 0), +(k === 1), +(k === 2)), D = new T.Matrix4().makeTranslation(...c).multiply(new T.Matrix4().makeRotationAxis(ax, deg * Math.PI / 180)).multiply(new T.Matrix4().makeTranslation(...c.clone().negate()));
    this.moveBy(D, this.own(ids), ids[0], null, 'turn' + ids);
  }
  /** 3D 座標軸外側的雙箭頭：五格，外觀比照座標軸本身的實心箭頭。一格直接點座標軸本身的箭頭（viewport.js tipInit） */
  initTips() {
    this.tips = h('div', { id: 'axis-tips', hidden: true, onpointerleave: () => { this.still = false; this.placeTips(); } }); this.tip = [];
    for (let k = 0; k < 3; k++) for (const s of [5, -5]) {
      const n = Math.abs(s), l = `${'XYZ'[k]} 軸${s < 0 ? '減' : '加'} ${n} 格`, b = h('button', { class: 'at x' + k, title: `${l}，按住連續移動`, 'aria-label': l, html: '<svg viewBox="0 0 54 24"><circle cx="4" cy="12" r="1.800"/><circle cx="12" cy="12" r="1.800"/><circle cx="20" cy="12" r="1.800"/><path d="M27 6.500L39 12L27 17.500zM40 6.500L52 12L40 17.500z"/></svg>' });
      b.addEventListener('pointerenter', () => { this.still = true; }); b.addEventListener('pointerleave', () => { this.still = false; this.placeTips(); }); // 游標停在按鈕上時不移走，才能連續點
      this.repeat(b, () => this.nudge(k, r4(s * this.step)), true); this.tips.append(b); this.tip.push([k, s, b]);
    }
  }
  placeTips() {
    const { vp } = this, on = vp.gz && vp.gizmo.enabled && vp.gizmo.mode === 'translate' && !vp.gizmo.dragging && !this.box.hidden && this.picked().length > 0; this.tips.hidden = !on; if (!on) { this.still = false; return; } if (this.still) return;
    const c = vp.proxy.position, w = vp.el.clientWidth, H = vp.el.clientHeight, L = vp.pxSize(c) * 100, at = p => { const q = p.clone().project(vp.cam); return [(q.x + 1) / 2 * w, (1 - q.y) / 2 * H]; }, o = at(c);
    for (const [k, s, b] of this.tip) {
      const e = at(c.clone().setComponent(k, c.getComponent(k) + Math.sign(s) * L)), d = Math.hypot(e[0] - o[0], e[1] - o[1]); b.hidden = d < 28; if (b.hidden) continue; // 軸幾乎正對鏡頭時看不出方向，不顯示
      const u = [(e[0] - o[0]) / d, (e[1] - o[1]) / d], r = d + 27; b.style.transform = `translate(${o[0] + u[0] * r}px,${o[1] + u[1] * r}px) translate(-50%,-50%) rotate(${Math.atan2(u[1], u[0])}rad)`;
    }
  }
  /** 按下先走一次，按住就連續走；鍵盤操作只走一次 */
  repeat(btn, fn, loose) {
    let t = 0, sig = ''; const stop = () => { clearTimeout(t); t = 0; }, tick = () => { if (!btn.isConnected || this.box.hidden || this.picked().join() !== sig) return stop(); if (!building()) fn(); t = setTimeout(tick, 120); };
    btn.addEventListener('pointerdown', e => { if (e.button) return; btn.setPointerCapture(e.pointerId); stop(); this.halt = stop; sig = this.picked().join(); fn(); t = setTimeout(tick, 350); });
    for (const k of ['pointerup', 'pointercancel', 'lostpointercapture', 'blur']) btn.addEventListener(k, stop);
    btn.addEventListener('pointermove', e => { if (!t || loose) return; const r = btn.getBoundingClientRect(); if (e.clientX < r.left - 12 || e.clientX > r.right + 12 || e.clientY < r.top - 12 || e.clientY > r.bottom + 12) stop(); });
    btn.addEventListener('click', e => { if (!e.detail) fn(); }); return btn;
  }
  /** 選取或模式改變時重畫；咬合中的齒輪另外顯示繞轉滑桿 */
  update() {
    const ids = this.gizmo() ? this.picked() : [], on = ids.length && ids.every(i => S.res.nodes[i]?.loc); this.box.hidden = !on; if (!on) { this.key = null; return; }
    const g = withMates(ids).length - ids.length, j = (S.doc.joints || []).some(q => node(q.a) && node(q.b) && ids.includes(rootOf(q.a)) !== ids.includes(rootOf(q.b))), key = [ids, node(ids[0]).name, g, j, this.solo].join('/'); if (key !== this.key) { this.key = key; this.draw(ids, g, j); }
    if (ids.length === 1) this.findMesh(node(ids[0]));
  }
  draw(ids, g, j) {
    const n = node(ids[0]), sel = (v, list, u, put) => h('select', { onchange: e => put(+e.target.value) }, list.map(x => h('option', { value: x, selected: x === v }, `${x} ${u}`)));
    const row = (l, k, u, fn) => h('div', { class: 'nr' }, h('span', { class: 'x' + k }, l), [[-5, '«'], [-1, '‹'], [1, '›'], [5, '»']].map(([s, t]) => this.repeat(h('button', { class: 'btn sm', title: `${l} ${u}${s < 0 ? '減' : '加'} ${Math.abs(s)} 格，按住可連續`, 'aria-label': `${l} ${u}${s < 0 ? '減' : '加'} ${Math.abs(s)} 格` }, t), () => fn(k, s))));
    const who = (v, t) => h('button', { class: this.solo === v ? 'on' : '', 'aria-pressed': this.solo === v, onclick: () => { this.solo = v; keep('soloMove', v); this.key = null; this.sync(); } }, t);
    this.box.replaceChildren(...[h('b', {}, ids.length > 1 ? `微調 ${ids.length} 個零件` : `微調「${n.name}」`),
      (g > 0 || j || n.glue) && h('div', { class: 'seg who' }, who(true, '只動選到的'), who(false, '整組一起動')),
      h('div', { class: 'nl' }, '移動，每格', sel(this.step, [0.05, 0.1, 0.5, 1, 5, 10], 'mm', v => { this.step = v; keep('nudge', v); })), h('div', { class: 'ng' }, ['X', 'Y', 'Z'].map((l, k) => row(l, k, '移動', (i, s) => this.nudge(i, r4(s * this.step))))),
      h('div', { class: 'nl' }, '旋轉，每格', sel(this.ang, [0.5, 1, 5, 15, 45, 90], '°', v => { this.ang = v; keep('nudgeA', v); })), h('div', { class: 'ng' }, ['X', 'Y', 'Z'].map((l, k) => row(l, k, '旋轉', (i, s) => this.turn(i, s * this.ang)))),
      h('div', { class: 'orbit', hidden: true }),
      ids.length === 1 && g > 0 && h('div', { class: 'nl' }, `和 ${g} 件黏在一起`, h('button', { class: 'btn sm', onclick: () => { unglue([n.id]); this.update(); } }, '解除')),
      h('label', { class: 'nl solid', title: '移動時碰到其他零件就停住；要挖洞或刻意重疊時取消勾選' }, '不可重疊其他零件', h('input', { type: 'checkbox', checked: this.apart, onchange: e => this.setApart(e.target.checked) })),
      h('p', { class: 'say', role: 'status' }), h('p', { class: 'note' }, '‹ › 一格，« » 五格，按住連續。方向鍵也可移動，PageUp／PageDown 升降，Shift 五格、Alt 0.1 格。')].filter(Boolean));
  }
  async findMesh(n) {
    const o = this.box.querySelector('.orbit'), l = this.loc(n.id); if (!o || !l) return;
    const tag = n.id + l.elements.map(r4).join(); if (this.tag === tag && o.childElementCount) return; this.tag = tag;
    const has = i => { const q = node(i); return q && (q.type === 'part' ? GEARS.has(q.p.part) : (q.in || []).some(has)); }; if (!has(n.id) || this.own([n.id]).length > 1) { o.hidden = true; return; }
    let r; try { r = await this.near(n.id, l, { r: 0.3, skip: [n.id] }); } catch { return; } if (this.tag !== tag || !o.isConnected) return;
    o.hidden = r.kind !== 'mesh'; if (o.hidden) { o.replaceChildren(); return; }
    const c = new T.Vector3(...r.center), ax = new T.Vector3(+(r.axis === 0), +(r.axis === 1), +(r.axis === 2)), out = h('output', {}, '0°'), ids = [n.id];
    const at = a => new T.Matrix4().makeTranslation(...c).multiply(new T.Matrix4().makeRotationAxis(ax, a * Math.PI / 180)).multiply(new T.Matrix4().makeTranslation(...c.clone().negate()));
    o.replaceChildren(h('span', {}, `繞著「${node(r.with)?.name}」移動，保持咬合`), h('div', { class: 'nl' }, h('input', { type: 'range', min: -180, max: 180, step: 1, value: '0', 'aria-label': '繞咬合齒輪移動',
      oninput: e => { const D = at(+e.target.value); out.textContent = `${e.target.value}°`; this.vp.pose(x => ids.includes(x.id) ? D : null); },
      onchange: async e => { const a = +e.target.value, my = S.doc; if (!a) return; try { const q = await this.near(n.id, at(a).multiply(l), { only: r.with, skip: [n.id] }); if (S.doc !== my) return; this.tag = null; if (q.m) this.moveBy(mat4(q.m).multiply(l.clone().invert()), ids, n.id, q.motion); } catch (x) { toast(x.message, 'err'); } } }), out));
  }
}

// ---------- 自動組裝視窗 ----------
export function autoDialog(ids, ctx) {
  const st = { driver: null, ratio: 2, off: new Set(), on: new Set(), glue: load('autoglue', true) }; let seq = 0, res = null, chk = null, open = true;
  const body = h('div', { class: 'body auto' }), ok = h('button', { class: 'btn pri', disabled: true, onclick: () => apply() }, '套用');
  const ask = check => apiJson('automate', { doc: { params: S.doc.params, nodes: S.doc.nodes, layers: S.doc.layers }, ids, opts: { driver: st.driver, ratio: st.ratio, off: [...st.off], on: [...st.on], check } });
  const calc = async () => {
    const my = ++seq; ok.disabled = true; chk = null; body.classList.add('wait'); if (!res) body.replaceChildren(h('p', { class: 'note' }, '正在分析零件…'));
    try {
      const r = await ask(false); if (my !== seq || !open) return; res = r; body.classList.remove('wait'); draw(); ok.disabled = !r.steps.some(s => s.on);
      if (!ok.disabled) { chk = 'run'; draw(); const c = await ask(true); if (my !== seq || !open) return; chk = c.check; draw(); }
    } catch (e) { if (my !== seq || !open) return; body.classList.remove('wait'); if (res) { chk = null; toast(e.message, 'err'); draw(); } else body.replaceChildren(h('p', { class: 'bad' }, e.message)); }
  };
  const draw = () => {
    const by = k => res.steps.filter(s => s.group === k), y = body.scrollTop;
    const row = s => h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: s.on, onchange: e => { const v = e.target.checked; st.off.delete(s.id); st.on.delete(s.id); (v ? st.on : st.off).add(s.id); calc(); } }), h('span', {}, s.text));
    const state = chk === 'run' ? h('p', { class: 'chkmsg' }, h('i', { class: 'spin' }), '正在模擬運轉，檢查會不會卡住…（可以先套用）')
      : !chk ? null : chk.hits.length ? h('div', { class: 'chkmsg bad' }, h('b', {}, '模擬發現問題，建議先不要列印：'), h('ul', {}, chk.hits.slice(0, 6).map(q => h('li', {}, `「${q.a}」與「${q.b}」${q.v}`))))
        : !chk.ok ? h('p', { class: 'chkmsg bad' }, '有零件無法產生，請看上方的問題。') : h('p', { class: 'chkmsg good' }, !chk.done ? '已檢查的部分沒有問題，但零件較多，未能全部檢查完。' : chk.moving ? '模擬運轉通過：轉動時沒有零件互相卡住。' : '檢查通過：零件沒有互相重疊。');
    body.replaceChildren(...[
      (res.drivers.length > 1 || res.single) && h('div', { class: 'fld' }, ...(res.single ? [h('label', { for: 'au-ratio' }, '減速比（配對齒數倍率）'), h('input', { type: 'number', id: 'au-ratio', value: String(st.ratio), min: 0.1, max: 12, step: 0.5, onchange: e => { st.ratio = +e.target.value || 2; calc(); } })]
        : [h('label', { for: 'au-drv' }, '主動齒輪'), h('select', { id: 'au-drv', onchange: e => { st.driver = e.target.value; calc(); } }, res.drivers.map(d => h('option', { value: d.id, selected: d.id === res.driver }, d.name)))])),
      res.problems.length && h('div', { class: 'chkmsg bad' }, h('b', {}, '需要你處理：'), h('ul', {}, res.problems.map(t => h('li', {}, t)))),
      ...['修正', '位置', '運動', '補件'].flatMap(k => by(k).length ? [h('div', { class: 'sec' }, k), ...by(k).map(row)] : []),
      !res.steps.length && !res.problems.length && h('p', { class: 'chkmsg good' }, '這些零件已經組好，不需要調整。'), state,
      res.notes.length && h('details', {}, h('summary', {}, `組裝提醒（${res.notes.length}）`), h('ul', {}, res.notes.map(t => h('li', {}, t)))),
      res.steps.length && h('label', { class: 'chk', style: { marginTop: '10px' } }, h('input', { type: 'checkbox', checked: st.glue, onchange: e => { st.glue = e.target.checked; keep('autoglue', st.glue); } }), '完成後黏在一起，移動時整組一起動'),
    ].filter(Boolean)); body.scrollTop = y;
  };
  const apply = async () => {
    const r = res, bad = chk && chk !== 'run' && chk.hits.length, g = 'g' + Math.random().toString(36).slice(2, 8); open = false; m.close();
    if (st.glue) for (const n of r.doc.nodes) if (r.group.includes(n.id)) n.glue = g;
    commit(d => { d.params = r.doc.params; d.nodes = r.doc.nodes; const own = new Set(r.group), rest = (d.joints || []).filter(j => !(j.auto && (own.has(j.a) || own.has(j.b))) && d.nodes.some(n => n.id === j.a) && d.nodes.some(n => n.id === j.b)); d.joints = [...rest, ...(r.joints || [])]; if (!d.joints.length) delete d.joints; }); select([]);
    toast(bad ? '已套用，但仍有零件重疊，請依提示調整' : '已組裝完成', bad ? 'err' : 'ok'); const my = S.doc;
    for (let i = 0; i < 400 && (building() || i < 2); i++) await wait(100); if (S.doc !== my) return;
    ctx.vp.fit(); if (!bad && Object.keys(S.res.motion || {}).length > 1) ctx.play();
  };
  const m = modal({ title: '自動組裝', cls: 'autodlg', body, foot: [h('button', { class: 'btn', onclick: () => m.close() }, '取消'), ok], onclose: () => { open = false; if (chk === 'run') api('automate/stop', {}).catch(() => {}); } }); calc();
}

const told = new WeakSet();
/** 加入第二顆齒輪時提示一次 */
export function suggest(run) {
  if (told.has(S.doc)) return; const g = roots().filter(n => n.type === 'part' && GEARS.has(n.p.part)); if (g.length < 2) return;
  told.add(S.doc); toast('有兩顆以上的齒輪，要自動對齒並補上軸和軸承嗎？', '', { label: '自動組裝', run });
}
