// 接合標記、組裝檢查清單、一鍵修正、點兩下接合、接合後跟著動
import { h, ic, toast, modal, menu } from './ui.js';
import { S, api, apiJson, node, roots, rootOf, commit, amend, building, select, on } from './store.js';
import { T } from './viewport.js';
import { withProgress } from './progress.js';

const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } };
const keep = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* 僅本次有效 */ } };
const mat = a => new T.Matrix4().fromArray(a);
const ICON = { ok: '✓', near: '!', hit: '✕', over: '↔' }, WORD = { ok: '已接合', near: '差一點', hit: '互相穿入', over: '超出列印床' };
const plus = (v, d) => Math.abs(d) < 1e-6 ? v ?? 0 : v !== '' && !isNaN(+(v ?? 0)) ? Math.round((+(v ?? 0) + d) * 1e4) / 1e4 : `${v} ${d < 0 ? '-' : '+'} ${Math.round(Math.abs(d) * 1e4) / 1e4}`;
const sendDoc = () => ({ params: S.doc.params, nodes: S.doc.nodes, layers: S.doc.layers, joints: S.doc.joints, ignore: S.doc.ignore, ...(S.doc.whole ? { whole: true } : {}) });

/** 和 ids 連在一起的其他頂層零件：黏合或記住接合的（齒輪咬合不算，因為不會一起移動） */
export function relatedOf(ids) {
  const seen = new Set(ids), todo = [...ids], rs = roots(), J = (S.doc.joints || []).filter(j => j.kind !== 'mesh' && j.kind !== 'hole' && node(j.a) && node(j.b)).map(j => [rootOf(j.a), rootOf(j.b)]);
  while (todo.length) {
    const i = todo.pop(), g = node(i)?.glue;
    for (const k of [...(g ? rs.filter(n => n.glue === g).map(n => n.id) : []), ...J.flatMap(([a, b]) => a === i ? [b] : b === i ? [a] : [])]) if (!seen.has(k)) { seen.add(k); todo.push(k); }
  }
  return [...seen].filter(i => !ids.includes(i));
}
const pruned = d => (d.joints || []).filter(j => d.nodes.some(n => n.id === j.a) && d.nodes.some(n => n.id === j.b));
export const jointsOf = id => (S.doc.joints || []).filter(j => node(j.a) && node(j.b) && (rootOf(j.a) === id || rootOf(j.b) === id));
export function unjoin(id) { const own = new Set(jointsOf(id).map(j => j.id)); if (!own.size) return; commit(d => { d.joints = pruned(d).filter(j => !own.has(j.id)); }); toast(`已解除「${node(id).name}」的 ${own.size} 個接合`, 'ok'); }
/** 複製時一併複製兩端都在內的接合。map：舊 id → 新 id */
export const copyJoints = (js, map) => (js || []).filter(j => map[j.a] && map[j.b]).map(j => ({ ...JSON.parse(JSON.stringify(j)), id: 'j' + Math.random().toString(36).slice(2, 9), a: map[j.a], b: map[j.b] }));

/** 接合提示列的方向按鈕：用零件移動前的擺法拍正對該面的縮圖 */
const faceImg = (vp, id, f) => { const item = vp.items.find(q => q.id === id && q.k === f.k && q.mesh), d = item?.d.faces[f.i]; if (!d) return null; return { item, kind: 'face', i: f.i, n: new T.Vector3(...d.d).transformDirection(item.m), point: new T.Vector3(...d.c).applyMatrix4(item.m) }; };

export class Joints {
  /** ctx: {vp, adjust, bed(), hidden(), start(session), stop(), hint, sync()} */
  constructor(ctx) {
    Object.assign(this, ctx, { show: load('marks', true), res: null, sig: '', seq: 0, busy: false, rev: 0, prev: null, skip: false, expect: null });
    this.layer = h('div', { id: 'marks', 'aria-label': '接合標記' }); this.panel = h('div', { id: 'check-box', hidden: true });
    on('change', () => { this.rev++; this.layer.classList.add('old'); if (this.res && this.res.doc !== S.doc) { this.res = null; this.draw(); } });
    on('result', r => { this.follow(r); this.later(); });
  }
  get open() { return !this.panel.hidden; }
  toggle() { this.panel.hidden = !this.panel.hidden; if (this.open) { this.sig = ''; this.later(0); } this.draw(); this.sync(); }
  later(ms = 500) { clearTimeout(this.timer); this.timer = setTimeout(() => this.run(), ms); }

  // ---------- 背景檢查 ----------
  async run() {
    if (!this.show && !this.open) { this.res = null; this.draw(); return; }
    if (building() || this.vp.gizmo.dragging) return this.later();
    const sig = JSON.stringify([sendDoc(), this.bed()]); if (sig === this.sig) { this.layer.classList.remove('old'); return; }
    if (roots().filter(n => n.type !== 'sketch').length < 1) { this.res = null; this.sig = sig; this.draw(); return; }
    const my = ++this.seq, doc = S.doc; this.busy = true; this.drawPanel();
    try {
      const r = await apiJson('joints/check', { doc: sendDoc(), bed: this.bed() }); if (my !== this.seq) return; this.busy = false;
      if (S.doc !== doc) return this.later(); if (!r.done && JSON.stringify([sendDoc(), this.bed()]) !== sig) return this.later();
      this.sig = sig; this.res = r; r.doc = doc; this.layer.classList.remove('old');
      if (this.expect) { const q = r.items.find(i => i.key === this.expect && i.st !== 'ok'); this.expect = null; if (q) toast(`還沒完全解決：「${q.an}」${q.bn ? `與「${q.bn}」` : ''}${q.text}`, 'err'); }
      this.draw();
    } catch (e) { if (my !== this.seq) return; this.busy = false; this.sig = ''; this.err = e.message; this.drawPanel(); this.err = null; }
  }

  // ---------- 標記 ----------
  draw() {
    const L = this.show && this.res ? this.res.items.filter(q => !q.skip).slice(0, 40) : [];
    this.marks = L.map(q => { const e = h('button', { class: 'mk ' + q.st, title: `${q.an}${q.bn ? ` 與 ${q.bn}` : ''}：${q.text}`, 'aria-label': `${WORD[q.st]}，${q.an}${q.bn ? ` 與 ${q.bn}` : ''}，${q.text}`, onclick: ev => q.st === 'ok' ? this.pick(q) : this.act(q, ev.currentTarget) }, h('i', {}, ICON[q.st]), q.st !== 'ok' && h('span', {}, q.text)); return [new T.Vector3(...q.p), e]; });
    this.layer.replaceChildren(...this.marks.map(q => q[1])); this.place(); this.drawPanel();
  }
  place() {
    const hide = this.hidden(); this.layer.hidden = hide; if (hide || !this.marks?.length) return;
    const w = this.vp.el.clientWidth, H = this.vp.el.clientHeight, v = new T.Vector3();
    for (const [p, e] of this.marks) { v.copy(p).project(this.vp.cam); const out = v.z > 1 || Math.abs(v.x) > 1 || Math.abs(v.y) > 1; e.style.display = out ? 'none' : ''; if (!out) e.style.transform = `translate(${((v.x + 1) / 2 * w).toFixed(1)}px,${((1 - v.y) / 2 * H).toFixed(1)}px)`; }
  }
  pick(q, fly) { const ids = [...new Set([q.a, q.b])].filter(i => i && node(i)); select(ids.map(id => ({ id }))); if (fly) this.vp.fit(ids); }
  act(q, at) {
    menu(at, [...(q.fixes || []).map(f => ({ label: f.label, icon: f.how === 'unjoin' ? 'x' : 'spark', run: () => this.fix(q, f.how) })), (q.fixes || []).length && null, { label: q.b && q.b !== q.a ? '選取這兩件' : '選取零件', icon: 'select', run: () => this.pick(q, true) }, q.st !== 'ok' && { label: '忽略這一項', icon: 'eyeoff', run: () => this.ignore(q.key) }].filter(x => x !== false && x !== 0));
  }
  ignore(key, back) { commit(d => { const s = new Set(d.ignore || []); back ? s.delete(key) : s.add(key); d.ignore = [...s]; }); }

  // ---------- 清單 ----------
  drawPanel() {
    if (this.panel.hidden) return; const r = this.res, bad = r?.items.filter(q => q.st !== 'ok' && !q.skip) || [], good = r?.items.filter(q => q.st === 'ok') || [], skip = r?.items.filter(q => q.skip) || [], auto = bad.filter(q => ['flush', 'seat'].includes(q.fixes?.[0]?.how));
    const row = q => h('div', { class: 'ck ' + q.st }, h('button', { class: 'go', title: '移到該處並選取', onclick: () => this.pick(q, true) }, h('i', {}, ICON[q.st]), h('span', {}, h('b', {}, q.an + (q.bn ? ` 與 ${q.bn}` : '')), h('small', {}, q.text))), q.skip ? h('button', { class: 'btn sm', onclick: () => this.ignore(q.key, true) }, '恢復') : q.st !== 'ok' && h('button', { class: 'btn sm', onclick: e => this.act(q, e.currentTarget) }, q.fixes?.length ? '修正' : '更多'));
    const err = r?.errors?.length, clear = r?.done && !bad.length && !err;
    this.panel.replaceChildren(...[h('div', { class: 'nl' }, h('b', {}, '組裝檢查'), h('button', { class: 'ib', title: '關閉', 'aria-label': '關閉', onclick: () => this.toggle() }, ic('x'))),
      this.err ? h('p', { class: 'bad' }, this.err) : !r ? h('p', { class: 'note' }, this.busy ? '檢查中…' : '還沒有零件可以檢查。')
        : h('p', { class: 'sum ' + (clear ? 'good' : 'bad'), role: 'status' }, this.busy ? '重新檢查中…' : !r.done ? `零件太多，沒有全部檢查完。目前 ${good.length} 處已接合、${bad.length} 處要處理` : err ? `有 ${r.errors.length} 個特徵無法產生：${r.errors.slice(0, 3).join('、')}` : clear ? (good.length ? `${good.length} 處已接合，沒有發現問題，可以列印` : '沒有發現問題，可以列印') : `${good.length} 處已接合、${bad.length} 處要處理`),
      auto.length > 1 && h('button', { class: 'btn sm', onclick: () => this.fixAll(auto) }, ic('spark'), `全部貼平與插到底（${auto.length}）`),
      h('div', { class: 'cks' }, bad.map(row), r?.loose.length ? h('details', { open: r.loose.length < 5 }, h('summary', {}, `沒接上任何零件（${r.loose.length}）`), r.loose.map(q => h('div', { class: 'ck loose' }, h('button', { class: 'go', onclick: () => { select([{ id: q.id }]); this.vp.fit([q.id]); } }, h('i', {}, '○'), h('span', {}, h('b', {}, q.name)))))) : null,
        good.length ? h('details', {}, h('summary', {}, `已接合（${good.length}）`), good.slice(0, 200).map(row)) : null, skip.length ? h('details', {}, h('summary', {}, `已忽略（${skip.length}）`), skip.map(row)) : null),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: this.show, onchange: e => this.setShow(e.target.checked) }), '在畫面上顯示標記')].filter(Boolean));
  }
  setShow(v) { this.show = v; keep('marks', v); if (!v && !this.open) api('joints/stop', {}).catch(() => {}); this.sig = ''; this.draw(); this.later(0); this.sync(); }

  // ---------- 修正 ----------
  async fix(q, how) {
    if (how === 'unjoin') { commit(d => { d.joints = pruned(d).filter(j => j.id !== q.joint); }); return; }
    const my = this.rev;
    try {
      const r = await withProgress('正在修正', () => apiJson('joints/fix', { doc: sendDoc(), item: q, how, bed: this.bed() })); if (my !== this.rev) { toast('修正期間模型已變更，請再按一次'); return; }
      this.expect = q.key;
      if (r.nodes) commit(d => { d.nodes = r.nodes; }); else commit(() => this.put(r, q));
      toast(r.text, 'ok');
    } catch (e) { toast(e.message, 'err'); }
  }
  /** 套用後端算好的移動與增量；q 為修正的項目，黏合件會一起動 */
  put(r, q) {
    const L = []; for (const m of r.moves || []) { let ids = [m.id]; if (q) { const all = this.adjust.ids(m.id); if (!all.includes(q.a === m.id ? q.b : q.a)) ids = all; } for (const i of ids) if (!L.some(p => p[0] === i)) L.push([i, mat(m.m)]); }
    this.adjust.shift(L); for (const m of r.moves || []) if (m.motion) this.adjust.setMotion(m.id, m.motion);
    for (const e of r.edits || []) { const n = node(e.id); if (!n) continue; if (e.pos) n.pos = [0, 1, 2].map(k => plus(n.pos?.[k], e.pos[k])); for (const [k, v] of Object.entries(e.p || {})) n.p[k] = plus(n.p[k], v); if (e.ratio !== undefined && n.motion) n.motion.ratio = e.ratio; }
  }
  fixAll(list) {
    const off = new Set(), m = modal({ title: '全部貼平與插到底', body: h('div', { class: 'body' }, h('p', { class: 'note', style: { marginTop: 0 } }, '會依序移動下列零件，可以一次復原。不需要的請取消勾選。'), list.map(q => h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: true, onchange: e => e.target.checked ? off.delete(q) : off.add(q) }), `${q.an} 與 ${q.bn}：${q.text} → ${q.fixes[0].label}`))),
      foot: [h('button', { class: 'btn', onclick: () => m.close() }, '取消'), h('button', { class: 'btn pri', onclick: async () => {
        const todo = list.filter(q => !off.has(q)), my = this.rev; m.close(); if (!todo.length) return;
        try { const r = await withProgress('正在修正', () => apiJson('joints/fix', { doc: sendDoc(), items: todo, bed: this.bed() })); if (my !== this.rev) { toast('修正期間模型已變更，請再按一次'); return; } commit(d => { d.nodes = r.nodes; }); toast(r.failed.length ? `完成 ${r.done.length} 項；${r.failed.length} 項沒有成功：${r.failed[0]}` : `已完成 ${r.done.length} 項`, r.failed.length ? 'err' : 'ok'); } catch (e) { toast(e.message, 'err'); }
      } }, '套用')] });
  }

  // ---------- 接合後跟著動 ----------
  async follow(r) {
    const now = {}; for (const n of roots()) { const q = r.nodes[n.id]; if (q?.loc) now[n.id] = [q.loc.map(v => v.toFixed(4)).join(), (q.parts || []).map(p => p.h).join()]; }
    const was = this.prev; if (!was || was.doc !== S.doc || this.skip || !S.doc.joints?.length) { this.prev = { doc: S.doc, now }; this.skip = false; this.adjust.held.clear(); return; }
    let moved = Object.keys(now).filter(i => was.now[i] && was.now[i][0] !== now[i][0]); if (!moved.length) moved = Object.keys(now).filter(i => was.now[i] && was.now[i][1] && now[i][1] && was.now[i][1] !== now[i][1]);
    if (!moved.length) { this.prev = { doc: S.doc, now }; return; }
    const my = this.rev, doc = S.doc, hold = [...this.adjust.held].filter(i => moved.includes(i));
    try {
      const q = await apiJson('joints/solve', { doc: sendDoc(), moved, hold }); if (my !== this.rev || S.doc !== doc) return; // 期間又改了，下次重建再一起算
      this.adjust.held.clear(); this.prev = { doc, now }; if (q.moves.length || q.edits.length) { this.skip = true; amend(d => { this.put(q); d.joints = q.joints; }); } else doc.joints = q.joints;
      if (q.conflicts.length) toast(`接合互相矛盾：${q.conflicts[0][0]}，和 ${q.conflicts[0][1]} 不能同時成立。請解除其中一個`, 'err');
    } catch (e) { this.adjust.held.clear(); this.prev = { doc, now }; toast(e.message, 'err'); }
  }

  // ---------- 點兩下接合 ----------
  /** 剛好選了兩件就直接接合；click 為真時一律改用點選 */
  join(click) {
    const two = [...new Set(S.sel.map(s => rootOf(s.id)))].filter(i => node(i) && node(i).type !== 'sketch'); if (!click && two.length === 2) { this.mate({ id: two[0] }, { id: two[1] }); return; }
    let a = null, auto = load('autoFace', true); const T1 = () => auto ? '【接合 1/2】點選要移動的零件，點哪裡都可以' : '【接合 1/2】點選要移動的零件上的平面、孔、軸或齒面', need = roots().filter(n => n.type !== 'sketch').length < 2; if (need) { toast('需要兩個以上的零件才能接合'); return; }
    const sw = h('label', { class: 'chk', title: '由程式決定要移動的零件用哪一面，不必轉視角去找' }, h('input', { type: 'checkbox', checked: auto, onchange: e => { auto = e.target.checked; keep('autoFace', auto); this.step(a && { ...a, whole: auto }, a ? T2() : T1()); } }), '自動選面'), T2 = () => `【接合 2/2】「${node(a.id).name}」會移過去。再點另一個零件上要貼合的位置`;
    this.start({ hint: T1(), extra: [sw], onPick: hit => {
      const q = { id: hit.item.id, k: hit.item.k, kind: hit.kind, i: hit.i, at: hit.point.toArray() }; if (hit.item.kind === 'sketch') return;
      if (!a) { a = q; this.step({ ...q, whole: auto }, T2()); return; }
      if (q.id === a.id) { a = q; this.step({ ...q, whole: auto }, `已改選。再點另一個零件上要貼合的位置`); return; }
      this.stop(); if (auto) this.mate({ id: a.id }, q, a); else this.mate(a, q, a);
    } });
  }
  /** a、b 只給 {id} 時由後端自動選面；picked 為使用者實際點到的面 */
  async mate(a, b, picked, again1 = true) {
    const auto = { id: a.id };
    const base = JSON.stringify(S.doc.nodes), js = JSON.stringify(pruned(S.doc)), locs = this.adjust.locs(), o = { flip: false, center: null, gap: 0 }; let first = true, remember = load('rememberJoint', true), my, last = null, busy = false, again = false, doc = S.doc;
    const go = async () => {
      if (busy) { again = true; return; } busy = true;
      try {
        const r = await apiJson('joints/mate', { doc: { ...sendDoc(), nodes: JSON.parse(base), joints: JSON.parse(js) }, a, b, opts: o }); if (S.doc !== doc || !first && my !== this.rev) { close(); return; }
        r.used = a; last = r; (first ? commit : amend)(d => {
          d.nodes = JSON.parse(base); this.adjust.shift(this.adjust.ids(a.id).filter(i => i === a.id || !this.adjust.ids(a.id).includes(b.id)).map(i => [i, mat(r.m)]), locs); if (r.motion) this.adjust.setMotion(a.id, r.motion);
          d.joints = JSON.parse(js).filter(j => !(r.replaces || []).includes(j.id)); if (remember) d.joints.push(r.joint); if (!d.joints.length) delete d.joints;
        });
        this.prev = null; first = false; my = this.rev; bar(r); select([{ id: a.id }]);
      } catch (e) { toast(e.message, 'err'); if (first) { if (again1) this.join(true); } else if (last) { a = last.used; bar(last); } }
      busy = false; if (again) { again = false; go(); }
    };
    const close = () => { if (this.bar?.isConnected) this.hint.replaceChildren(); this.bar = null; };
    const chk = (l, v, fn) => h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: v, onchange: e => { fn(e.target.checked); go(); } }), l);
    // 換貼合面：方向以零件移動前的擺法為準
    const show = f => { const x = f && this.vp.items.find(q => q.id === a.id && q.k === f.k); this.vp.hover(x ? { item: x, kind: 'face', i: f.i } : null, true); };
    let pics = {};
    const sides = r => {
      const need = r.kind === 'face' ? Object.entries(r.sides).filter(([t]) => !(t in pics)).map(([t, f]) => [t, faceImg(this.vp, a.id, f)]).filter(q => q[1]) : []; if (need.length) this.vp.faceShots(need.map(q => q[1]), 56, 42).forEach((c, i) => { pics[need[i][0]] = c; });
      const use = q => { a = q; go(); }, on = f => f && f.k === r.a.k && f.i === r.a.i, b1 = (t, q, f, cur, tip) => h('button', { class: 'btn sm' + (cur ? ' on' : ''), title: tip, 'aria-label': t, 'aria-pressed': String(!!cur), onclick: () => use(q), onpointerenter: () => show(f), onpointerleave: () => show(null) }, pics[t], t);
      const mine = picked?.kind === 'face' && this.vp.items.find(q => q.id === a.id && q.k === picked.k)?.d.faces[picked.i]?.t === 'PLANE';
      return r.kind === 'face' && h('span', { class: 'sides', role: 'group', 'aria-label': '貼合面' }, h('span', { class: 'nl' }, `「${node(a.id).name}」的貼合面`), b1('自動', auto, null, a.i === undefined && !a.side, '由程式選面向對方的那一面'), ['上', '下', '左', '右', '前', '後'].filter(t => r.sides[t]).map(t => b1(t, { id: a.id, side: t }, r.sides[t], on(r.sides[t]), `改用${t}面（以移動前的擺法為準）`)), mine && b1('點到的面', picked, picked, a === picked, '改用第一次點到的那一面'));
    };
    const bar = r => { show(null); this.bar = h('span', { class: 'mate' }, h('b', {}, r.text), r.kind !== 'mesh' && h('button', { class: 'btn sm', onclick: () => { o.flip = !o.flip; go(); } }, '翻面'), r.kind === 'face' && chk('置中', r.center, v => { o.center = v || null; if (!v) delete b.at; }), r.kind !== 'mesh' && h('label', { class: 'gap' }, '間距', h('input', { type: 'number', step: 0.1, value: String(o.gap), 'aria-label': '間距 mm', onchange: e => { o.gap = +e.target.value || 0; go(); } }), 'mm'), chk('記住接合', remember, v => { remember = v; keep('rememberJoint', v); }), sides(r)); this.hint.replaceChildren(this.bar, h('button', { class: 'btn sm', onclick: () => { close(); this.join(true); } }, '再接一組'), h('button', { class: 'btn sm pri', onclick: close }, '完成')); };
    this.closeBar = close; go();
  }
}
