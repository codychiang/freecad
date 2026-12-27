// 自動組裝視窗、拖曳吸附、黏合與手動微調
import { h, ic, toast, modal } from './ui.js';
import { S, api, apiJson, node, roots, consumed, commit, building, select } from './store.js';
import { T } from './viewport.js';
import { withProgress } from './progress.js';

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
/** tight(a, b)：兩件沒有碰到時，通知上提供「貼緊」 */
export async function glue(ids, tight) {
  ids = withMates(ids.filter(i => node(i) && node(i).type !== 'sketch' && !consumed().has(i)));
  if (ids.length < 2) { toast('請先按住 Ctrl 選取兩個以上的零件，再按「黏合」'); return; }
  const g = 'g' + Math.random().toString(36).slice(2, 8); commit(() => ids.forEach(i => { node(i).glue = g; }));
  const doc = S.doc, far = tight && ids.length === 2 && await apiJson('joints/apart', { doc: { params: doc.params, nodes: doc.nodes }, ids }).then(r => r.apart, () => false);
  toast(`已把 ${ids.length} 件黏在一起，移動任一件會一起動${far ? '。這兩件目前沒有碰到' : ''}`, 'ok', far ? { label: '貼緊', run: () => S.doc === doc && ids.every(node) && tight(...ids) } : undefined);
}
export function unglue(ids) {
  const all = withMates(ids).filter(i => node(i).glue); if (!all.length) return;
  commit(() => { all.forEach(i => { delete node(i).glue; }); }); toast(`已解除 ${all.length} 件的黏合`, 'ok');
}
export const glueToggle = (ids, tight) => { ids = ids.filter(i => !consumed().has(i)); const g = new Set(ids.map(i => node(i)?.glue)); if (ids.length && g.size === 1 && [...g][0]) unglue(ids); else glue(ids, tight); };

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
  /** ctx: {vp, placeOf, renderProps, gizmo():目前模式, one(), box} */
  constructor(ctx) {
    Object.assign(this, ctx, { step: load('nudge', 1), ang: load('nudgeA', 15), magnet: load('magnet', true), solo: false, busy: false, live: null });
    this.box.id = 'adjust-box'; this.box.hidden = true;
  }
  ids(id) { return this.solo ? [id] : mates(id); }
  range() { return Math.min(12, Math.max(0.6, this.vp.pxSize() * 16)); }
  loc(id) { const l = S.res.nodes[id]?.loc; return l && mat4(l); }
  near(id, M, extra = {}) { return apiJson('snap', { doc: { params: S.doc.params, nodes: S.doc.nodes, layers: S.doc.layers }, id, m: M.elements, r: this.range(), skip: this.ids(id), ...extra }); }
  /** 以世界變換 D 移動一組物件；main 為主要物件，motion 為吸附時算出的連動 */
  moveBy(D, ids, main, motion) { commit(() => { this.shift(ids.map(i => [i, D])); if (motion && main) this.setMotion(main, motion); }); this.renderProps(); }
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
  /** 放到指定位置；附近有可吸附的目標就貼上去 */
  async drop(id, M, snap = true) {
    const my = S.doc, l = this.loc(id); if (!l) return; let r = {};
    this.say('');
    if (snap && this.magnet) { try { r = await this.near(id, M); } catch { /* 吸附失敗就照原位置放 */ } if (S.doc !== my || !node(id)) return; }
    this.moveBy((r.m ? mat4(r.m) : M).clone().multiply(l.clone().invert()), this.ids(id), id, r.motion);
    if (r.m) toast(`已吸附：${r.text}`, 'ok', r.with && node(r.with) && !(node(id).glue && node(id).glue === node(r.with).glue) ? { label: '黏在一起', run: () => glue([id, r.with]) } : undefined);
    else if (r.warn) toast(r.warn, 'err');
  }
  /** 拖曳途中的提示 */
  async dragging(id, M, always) {
    this.last = [id, M.clone()]; if (this.busy || !this.magnet) return; this.busy = true;
    try { while (this.last) { const [i, m] = this.last; this.last = null; const r = await this.near(i, m); if (always ? document.querySelector('#hint .say') : this.vp.gizmo.dragging) this.say(r.m ? `放開會吸附：${r.text}` : r.warn || '', !r.m); await wait(60); } } catch { /* 下次再試 */ }
    this.busy = false;
  }
  say(t, bad) { for (const e of document.querySelectorAll('#adjust-box .say,#hint .say')) { e.textContent = t; e.classList.toggle('bad', !!bad); } }
  nudge(k, s) { const n = this.one(); if (!n) return; const v = [0, 0, 0]; v[k] = s; translate(this.ids(n.id), v, 'nudge' + n.id); this.renderProps(); }
  /** 方向鍵：依目前視角決定左右與前後 */
  arrow(key, e) {
    const s = this.step * (e.shiftKey ? 10 : e.altKey ? 0.1 : 1); if (key === 'pageup' || key === 'pagedown') return this.nudge(2, key === 'pageup' ? s : -s);
    const R = new T.Vector3().setFromMatrixColumn(this.vp.cam.matrixWorld, 0), i = Math.abs(R.x) >= Math.abs(R.y) ? 0 : 1, sg = Math.sign(R.getComponent(i)) || 1;
    if (key === 'arrowright' || key === 'arrowleft') return this.nudge(i, s * sg * (key === 'arrowright' ? 1 : -1));
    this.nudge(1 - i, s * (i ? -sg : sg) * (key === 'arrowup' ? 1 : -1));
  }
  async turn(k, deg) {
    const n = this.one(); if (!n || building()) return; const l = this.loc(n.id); if (!l) return;
    const c = new T.Vector3().setFromMatrixPosition(l), ax = new T.Vector3(+(k === 0), +(k === 1), +(k === 2)), D = new T.Matrix4().makeTranslation(...c).multiply(new T.Matrix4().makeRotationAxis(ax, deg * Math.PI / 180)).multiply(new T.Matrix4().makeTranslation(...c.clone().negate()));
    this.moveBy(D, this.ids(n.id), n.id);
  }
  /** 選取或模式改變時重畫；咬合中的齒輪另外顯示繞轉滑桿 */
  update() {
    const n = this.one(), on = !!this.gizmo() && n && n.type !== 'sketch' && !consumed().has(n.id) && S.res.nodes[n.id]?.loc; this.box.hidden = !on; if (!on) { this.key = null; return; }
    const g = mates(n.id).length, key = [n.id, n.name, g, this.solo, this.magnet].join('/'); if (key !== this.key) { this.key = key; this.draw(n, g); }
    this.findMesh(n);
  }
  draw(n, g) {
    const sel = (v, list, u, put) => h('select', { onchange: e => put(+e.target.value) }, list.map(x => h('option', { value: x, selected: x === v }, `${x} ${u}`)));
    const row = (l, k, fn) => h('div', { class: 'nr' }, h('span', {}, l), h('button', { class: 'btn sm', 'aria-label': `${l} 減`, onclick: () => fn(k, -1) }, '−'), h('button', { class: 'btn sm', 'aria-label': `${l} 加`, onclick: () => fn(k, 1) }, '＋'));
    this.box.replaceChildren(...[h('b', {}, `微調「${n.name}」`),
      h('div', { class: 'nl' }, '移動', sel(this.step, [0.05, 0.1, 0.5, 1, 5, 10], 'mm', v => { this.step = v; keep('nudge', v); })), h('div', { class: 'ng' }, ['X', 'Y', 'Z'].map((l, k) => row(l, k, (i, s) => this.nudge(i, s * this.step)))),
      h('div', { class: 'nl' }, '旋轉', sel(this.ang, [0.5, 1, 5, 15, 45, 90], '°', v => { this.ang = v; keep('nudgeA', v); })), h('div', { class: 'ng' }, ['X', 'Y', 'Z'].map((l, k) => row(l, k, (i, s) => this.turn(i, s * this.ang)))),
      h('div', { class: 'orbit', hidden: true }),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: this.magnet, onchange: e => { this.magnet = e.target.checked; keep('magnet', this.magnet); } }), '拖近時自動吸附'),
      g > 1 && h('div', { class: 'nl' }, `和 ${g - 1} 件黏在一起`, h('button', { class: 'btn sm', onclick: () => { unglue([n.id]); this.update(); } }, '解除')),
      g > 1 && h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: this.solo, onchange: e => { this.solo = e.target.checked; this.key = null; this.gizmoRefresh(); } }), S.doc.joints?.length ? '只動這一件（接合的會跟著）' : '只動這一件'),
      h('p', { class: 'say', role: 'status' }), h('p', { class: 'note' }, '也可用方向鍵移動，PageUp／PageDown 升降；Shift 加快、Alt 放慢。')].filter(Boolean));
  }
  async findMesh(n) {
    const o = this.box.querySelector('.orbit'), l = this.loc(n.id); if (!o || !l) return;
    const tag = n.id + l.elements.map(r4).join(); if (this.tag === tag && o.childElementCount) return; this.tag = tag;
    const has = i => { const q = node(i); return q && (q.type === 'part' ? GEARS.has(q.p.part) : (q.in || []).some(has)); }; if (!has(n.id) || this.ids(n.id).length > 1) { o.hidden = true; return; }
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
