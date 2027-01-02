import { $, h, ic, ibtn, toast, modal, ask, menu, fmt } from './ui.js';
import { TYPES, MATERIALS, SWATCHES, defaults } from './schema.js';
import { S, on, api, apiJson, node, layers, layerOf, isVisible, isLocked, roots, consumed, parentsOf, rootOf, newId, uniqueName, commit, amend, load, rebuild, building, doUndo, doRedo, canUndo, canRedo, isSolid, select } from './store.js';
import { Viewport, T, getMesh } from './viewport.js';
import { Sketcher } from './sketcher.js';
import { Motion } from './motion.js';
import { withProgress, setLabel } from './progress.js';
import * as adv from './advanced.js';
import { Adjust, freeSpot, translate, autoDialog, glueToggle, mates, suggest } from './automate.js';
import { Joints, relatedOf, jointsOf, unjoin, copyJoints } from './joints.js';
import { Grab } from './grab.js';
import { Assembly } from './assembly.js';
import { FaceCards, faceName } from './faces.js';
import { openLibrary, catalog, partSpec, partDefaults, partFields } from './library.js';
import * as wiz from './wizards.js';
import * as gd from './guides.js';
import { Direct3D } from './direct3d.js';

let session = null, gz = null, treeOpen = new Set(), dead = new Set(), measuring = null, activeLayer = '';
const sk = new Sketcher($('#sketch'));
const doc4 = () => ({ params: S.doc.params, nodes: S.doc.nodes, ...(S.doc.whole ? { whole: true } : {}), ...(S.doc.layers?.length ? { layers: S.doc.layers } : {}) });
const one = () => S.sel.length === 1 ? node(S.sel[0].id) : null;
const selIds = () => [...new Set(S.sel.map(s => s.id))];
/** 目前可以移動的頂層零件：選幾個就是幾個；選到特徵內部的子件時另外處理 */
const dragSet = q => { const l = movable(), r = rootOf(q.item.id); return l.includes(r) ? l : [r]; }; // 拖已選的零件：整批一起；拖別的零件：只有那一件
const movable = () => { const n = one(); return n && consumed().has(n.id) ? [] : [...new Set(selIds().map(rootOf))].filter(i => node(i) && node(i).type !== 'sketch'); };
/** 圈到的零件；按住 Ctrl 時加到原本的選取 */
const boxed = (ids, e) => [...new Set([...(e?.ctrlKey ? selIds() : []), ...ids.map(rootOf).filter(i => node(i) && !isLocked(node(i)))])];
const mat4 = a => new T.Matrix4().fromArray(a);

const makeHitSel = hit => ({ id: hit.item.id, sub: hit.item.kind === 'sketch' || hit.item.print ? null : { kind: hit.kind, i: hit.i, h: hit.item.h, k: hit.item.k, info: infoOf(hit), own: hit.item.own, m: hit.item.m } });

// ================= 3D 視圖 =================
const vp = new Viewport($('#view'), {
  click: (hit, e) => onClick(hit, e),
  dbl: hit => {
    if (!hit || session) return;
    const n = node(hit.item.id);
    if (!n) return;
    if (n.type === 'sketch') editSketch(n.id);
    else if (n.type === 'group') selectChild(n, hit);
    else if (['extrude', 'revolve'].includes(n.type) && node(n.in?.[0])?.type === 'sketch') {
      toast(`已開啟「${n.name}」的 2D 草圖（修改完按完成自動更新 3D）`);
      editSketch(n.in[0]);
    } else if (['cut', 'fuse', 'common'].includes(n.type)) {
      treeOpen.add(n.id); renderTree();
      toast(`已在左側模型樹展開「${n.name}」的內部步驟`);
    } else if (d3?.openFirstInlineEdit()) { /* 原地開啟 3D 尺寸輸入框 */ }
  },
  context: (hit, e) => {
    if (session || measuring) { throughMenu(e); return; }
    if (hit && !isLocked(node(hit.item.id))) {
      if (!selIds().includes(hit.item.id) || S.sel.length === 1) select([makeHitSel(hit)]);
    }
    nodeMenu({ x: e.clientX, y: e.clientY });
  },
  hover: hit => { faces?.over(hit); $('#st-main').textContent = hit ? describe(hit) : idle(); },
  gizmoEnd: p => gizmoEnd(p),
  canStep: () => movable().length > 0, gizmoStep: (k, s, again) => { if (!(again && building())) adjust.nudge(k, s * adjust.step); },
  gizmoStart: () => { const ids = movable(); if (gz === 'translate' && ids.length) adjust.begin(ids, adjust.own(ids), vp.last || { clientX: 0, clientY: 0 }, () => vp.gizmo.dragging && gizmoMove(vp.proxy)); },
  gizmoMove: p => gizmoMove(p),
  canBox: () => !session && !measuring && !sk.active && !grab?.on,
  // 按住任何零件都能直接拖，還沒選的會先選起來
  canDrag: q => !!grab && !grab.on && !session && !measuring && !sk.active && asm.mode === 'asm' && !(!$('#motion-box').hidden && (mo.playing || mo.t > 0)) && q.item.kind !== 'sketch' && !q.item.ghost && !!node(q.item.id) && !dragSet(q).some(i => isLocked(node(i))),
  dragPart: (p, e) => { const l = dragSet(p.q); if (!movable().includes(l[0])) select(l.map(id => ({ id }))); grab.part(p, e); }, dragCancel: () => grab.end(false),
  boxMove: (ids, e) => { const L = boxed(ids, e); vp.related = []; vp.highlight(L.map(id => ({ id }))); $('#st-main').textContent = `圈到 ${L.length} 個零件`; },
  boxDone: (ids, e) => { if (ids) select(boxed(ids, e).map(id => ({ id }))); else mark(); $('#st-main').textContent = ids && S.sel.length ? `已選取 ${S.sel.length} 個零件` : idle(); },
  camera: cam => { showRoll(); checks?.place(); checks?.adjust.placeTips(); d3?.place(); const m = new T.Matrix4().makeRotationFromQuaternion(cam.quaternion.clone().invert()).elements; $('#cube').style.transform = `matrix3d(${m[0]},${-m[1]},${m[2]},0,${m[4]},${-m[5]},${m[6]},0,${m[8]},${-m[9]},${m[10]},0,0,0,0,1)`; },
});
let faces = null, checks = null, grab = null, d3 = null, coachEl = null;
const mo = new Motion(vp, $('#motion-box'), { rootOf, before: () => { asm.set('asm', true); if (session) endSession(); stopMeasure(); setGz(null); }, changed: () => { syncTools(); d3?.refresh(); refreshCoach(); } });
const asm = new Assembly(vp, $('#mode-tabs'), $('#mode-box'), { res: () => S.res, tower: () => p3cOn() && asm.bed[0] === 256, refresh: () => withProgress('正在排列列印零件', refreshView), export: () => exportDlg(), make: (q, on) => {
  const src = node(q.src), th = src.type === 'part' && partSpec(src.p.part)?.params.some(f => f.key === 'thread');
  setLabel(on && th ? `正在產生「${q.name}」的真實螺紋` : `正在更新「${q.name}」`); commit(() => { for (const i of q.ids) node(i).make = on ? 'print' : 'buy'; if (th) src.p.thread = on; }); renderProps();
}, leave: mode => { if (mode === 'asm') { vp.annotate([]); mo.show(); return; } endSession(); stopMeasure(); setGz(null); mo.close(); } });
const toAsm = () => { asm.set('asm', true); mo.close(); }; // 編輯工具一律在組裝狀態操作
const NAMES = { PLANE: '平面', CYLINDER: '圓柱面', CONE: '圓錐面', SPHERE: '球面', TORUS: '環面', LINE: '直線', CIRCLE: '圓弧' };
const infoOf = hit => hit.kind === 'face' ? hit.item.d.faces[hit.i] : hit.item.d.edges[hit.i];
function descInfo(kind, f) { return `${NAMES[f.t] || (kind === 'face' ? '曲面' : '曲線')}，${kind === 'face' ? `面積 ${fmt(f.s)} mm²` : `長 ${fmt(f.s)} mm`}${f.r ? `，直徑 ${fmt(f.r * 2, 3)} mm` : ''}`; }
const describe = hit => `${node(hit.item.id)?.name ?? ''}：${descInfo(hit.kind, infoOf(hit))}`;
const idle = () => session || measuring ? '' : S.doc.nodes.length ? '左鍵選取，拖曳空白處旋轉，拖曳零件可移動，右鍵平移，滾輪縮放' : '就緒';

/** 由上層各節點位置相乘，得到子節點在場景中的位置 */
function chain(id) { const m = new T.Matrix4(); for (let p = parentsOf(id)[0]; p; p = parentsOf(p.id)[0]) { const l = S.res.nodes[p.id]?.loc; if (l) m.premultiply(mat4(l)); } return m; }
function itemsFor(id, extra = {}) {
  const r = S.res.nodes[id], n = node(id); if (!r?.parts || !n) return [];
  const m = extra.chain || new T.Matrix4();
  return r.parts.map((p, k) => ({ id, k, h: p.h, u: p.u, m: m.clone().multiply(mat4(p.m)), own: mat4(p.m), color: p.c, mat: n.material, kind: r.kind, ...extra }));
}
S.extraShow = () => [...(session?.show || []), ...selIds().filter(i => consumed().has(i))];
/** 剛加入的零件若和現有零件重疊，就移到旁邊的空位；併入同一步復原。回傳 true 表示已移動，會再重建一次 */
let known = { doc: null, ids: new Set() }, placed = null;
async function placeNew() {
  const doc = S.doc, was = known, ids = new Set(doc.nodes.map(n => n.id)), solid = roots().filter(n => n.type !== 'sketch');
  if (S.aim) { // 剛貼到點選的面或圓邊：會穿進去才換擺法
    const { b, view } = S.aim, n = was.doc === doc && solid.find(q => !was.ids.has(q.id)); if (n && !S.res.nodes[n.id]) return false;
    S.aim = null;
    if (n) {
      known = { doc, ids }; const sig = JSON.stringify(doc.nodes); let r; try { r = await fitTo(n.id, b, view, true); } catch { return false; }
      if (r.same || S.doc !== doc || JSON.stringify(doc.nodes) !== sig) return false;
      amend(() => adjust.shift([[n.id, mat4(r.m)]])); renderProps(); stillIn(n, r); return true;
    }
  }
  if (was.doc !== doc || !(S.fit || S.fresh)) { known = { doc, ids }; S.fresh = null; return false; }
  const sets = (S.fresh || [solid.filter(n => [...subtree(n.id)].every(i => !was.ids.has(i))).map(n => n.id)]).map(g => solid.filter(n => g.includes(n.id))).filter(g => g.length), add = sets.flat(), rest = solid.filter(n => !add.includes(n) && isVisible(n));
  if (add.some(n => !S.res.nodes[n.id])) return false; // 還沒重建完
  known = { doc, ids }; S.fresh = null; if (!add.length || !rest.length && sets.length < 2) return false;
  const box = async n => { const b = new T.Box3(); for (const q of itemsFor(n.id)) { const m = await getMesh(q.h); if (m.bbox) b.union(new T.Box3(new T.Vector3(...m.bbox[0]), new T.Vector3(...m.bbox[1])).applyMatrix4(q.m)); } return b; };
  const all = new Map(await Promise.all([...add, ...rest].map(async n => [n, await box(n)]))); if (S.doc !== doc || add.some(n => !node(n.id))) return false;
  const busy = rest.map(n => all.get(n)), moved = []; // 每次加入或貼上的一批各自找空位，批內相對位置不變
  for (const g of sets) { const me = new T.Box3(); g.forEach(n => me.union(all.get(n))); if (me.isEmpty()) continue; const v = freeSpot(me, busy); if (v) { moved.push([g.map(n => n.id), v]); me.translate(new T.Vector3(...v, 0)); } busy.push(me); }
  if (!moved.length) return false;
  placed = moved.flatMap(m => m[0]); for (const [l, v] of moved) translate(l, [...v, 0], null, amend);
  document.querySelector('.toast.placed')?.remove(); toast(`已把${add.length === 1 ? `「${add[0].name}」` : '新零件'}放在旁邊，避免重疊`, 'ok placed', { label: '改放原位', run: () => { if (S.doc === doc && add.every(n => node(n.id))) { moved.forEach(([l, v], i) => translate(l, [-v[0], -v[1], 0], null, i ? amend : undefined)); renderProps(); } } });
  renderProps(); return true;
}
async function refreshView() {
  if (await placeNew()) return;
  $('#mode-tabs').hidden = !roots().some(n => n.type !== 'sketch');
  if (S.fit) { asm.set('asm', true); }
  if (asm.mode === 'print') {
    const its = await asm.items(doc4()); if (!its || asm.mode !== 'print' || !await vp.setItems(its)) return;
    vp.annotate(asm.beds()); if (asm.fit) { asm.fit = false; asm.view(); } mark(); updateGizmo(); stats(); applySection(); d3?.refresh(); refreshCoach(); return;
  }
  const items = [], used = consumed();
  const hide = session?.hide ? rootOf(session.hide) : null;
  for (const n of roots()) if (isVisible(n) && n.id !== hide) items.push(...itemsFor(n.id));
  if (session?.show) for (const id of session.show) if (!items.some(i => i.id === id)) items.push(...itemsFor(id, { chain: chain(id) }));
  if (!session) for (const id of selIds()) if (used.has(id)) items.push(...itemsFor(id, { ghost: S.res.nodes[id]?.kind !== 'sketch', chain: chain(id) }));
  try { if (!await vp.setItems(items)) return; } catch (e) { toast(e.message, 'err'); return; }
  mo.refresh(S.res, S.fit); asm.refreshed(); if (asm.fit) { asm.fit = false; vp.fit(null, new T.Vector3(1, -1.25, 0.85)); }
  if (S.fit) { S.fit = false; vp.setRoll(0, true); vp.fit(null, new T.Vector3(1, -1.25, 0.85), true); }
  if (placed) { const b = vp.box(placed), c = [b.min, b.max].map(p => p.clone().project(vp.cam)); placed = null; if (!b.isEmpty() && c.some(p => Math.abs(p.x) > 0.95 || Math.abs(p.y) > 0.95)) vp.fit(); }
  mark(); updateGizmo(); stats(); applySection(); d3?.refresh(); refreshCoach();
  $('#empty').hidden = !!session;
  $('#empty').replaceChildren(...(S.doc.nodes.length || session ? [] : [h('div', {}, h('h3', {}, '從哪裡開始？'), h('p', {}, '放一個基本體、開啟精靈一步步建立機構，或在平面上畫草圖再擠出。240 種標準零件與 54 項精靈工具隨時可用。'), h('div', { class: 'acts' }, h('button', { class: 'btn pri', onclick: () => wiz.openWizardHub(wizCtx) }, ic('spark'), '精靈工具'), h('button', { class: 'btn', onclick: () => gd.startTour(guideCtx) }, ic('help'), '互動導覽'), h('button', { class: 'btn', onclick: () => cmd.sketch() }, ic('sketch'), '畫草圖'), h('button', { class: 'btn', onclick: () => cmd.box() }, ic('box'), '方塊'), h('button', { class: 'btn', onclick: () => cmd.library() }, ic('part'), '零件庫')))]));
}
function mark() {
  if (session) { vp.highlight(session.marks.filter(Boolean).map(m => { const it = vp.items.find(x => x.id === m.id && x.k === m.k); return it && m.whole ? { id: m.id } : it && { id: m.id, only: true, sub: { kind: m.kind || session.kind, i: m.i, h: it.h } }; }).filter(Boolean)); return; }
  if (measuring) { vp.highlight(measuring.picks.map(p => ({ id: p.item.id, only: true, sub: { kind: p.kind, i: p.i, h: p.item.h } }))); return; }
  const top = [...new Set(selIds().map(rootOf))]; vp.related = asm.mode === 'asm' ? relatedOf(top) : []; vp.highlight(S.sel); selChip(top);
}

/** 依圓孔直徑自動推算適合配入的公制螺絲規格 */
function matchScrewForDia(diaMm) {
  if (!diaMm || diaMm < 1.7 || diaMm > 13.6) return null;
  const spec = partSpec('shcs');
  const allowed = new Set(spec?.params.find(p => p.key === 'size')?.options || ['M2', 'M2.5', 'M3', 'M4', 'M5', 'M6', 'M8', 'M10', 'M12']);
  const table = [[1.7, 2.35, 'M2', 8], [2.35, 2.85, 'M2.5', 8], [2.85, 3.65, 'M3', 10], [3.65, 4.65, 'M4', 12], [4.65, 5.7, 'M5', 14], [5.7, 6.9, 'M6', 16], [7.3, 9.2, 'M8', 20], [9.3, 11.2, 'M10', 25], [11.3, 13.6, 'M12', 30]];
  const row = table.find(([lo, hi, sz]) => diaMm >= lo && diaMm <= hi && allowed.has(sz));
  return row ? { size: row[2], L: row[3] } : null;
}
function insertMatchedScrew(sub, sc) {
  const spec = partSpec('shcs');
  const base = spec ? partDefaults(spec) : {};
  const lKey = spec?.params.find(p => p.key === 'l' || p.key === 'L')?.key || 'l';
  add('part', { name: `${sc.size} 內六角螺絲`, p: { part: 'shcs', ...base, size: sc.size, [lKey]: sc.L }, ...attachTo(sub) });
  toast(`已自動對齊孔心裝入 ${sc.size}×${sc.L} 螺絲！`, 'ok');
}
function extrudeCutSketch(sid) {
  const s = node(sid); if (!s) return;
  const ref = s.p?.plane === 'face' && s.p.ref?.node;
  const cands = roots().filter(r => r.type !== 'sketch' && r.visible !== false && !dependsOn(r.id, sid));
  const tgt = (ref && cands.find(r => r.id === rootOf(ref) || dependsOn(r.id, ref))) || cands.at(-1);
  if (!tgt) { fromSketch('extrude', sid); return; }
  add('extrude', { p: { op: 'cut', extent: 'through', reverse: s.p?.plane === 'face' }, ins: [sid, tgt.id] });
  toast(`已用「${s.name}」貫穿切除「${tgt.name}」！`, 'ok');
}
function swapCutOrder(id) {
  const q = node(id); if (!q || q.type !== 'cut' || (q.in?.length || 0) < 2) return;
  commit(() => { const a = node(id).in; [a[0], a[1]] = [a[1], a[0]]; });
  renderProps();
  toast('已對調主體與刀具！', 'ok');
}
/** 檢查單一頂層實體是否大幅埋在另一個頂層實體裡面（常見於原點連放兩個基本體） */
function overlappingHost(n) {
  if (!n || n.type === 'sketch' || consumed().has(n.id)) return null;
  const b1 = vp.box([n.id]); if (b1.isEmpty()) return null;
  const s1 = b1.getSize(new T.Vector3()), v1 = Math.max(1e-3, s1.x * s1.y * s1.z);
  let best = null, bestV = 0;
  for (const o of roots()) {
    if (o.id === n.id || o.type === 'sketch' || o.visible === false) continue;
    const b2 = vp.box([o.id]); if (b2.isEmpty()) continue;
    const ix = Math.max(0, Math.min(b1.max.x, b2.max.x) - Math.max(b1.min.x, b2.min.x));
    const iy = Math.max(0, Math.min(b1.max.y, b2.max.y) - Math.max(b1.min.y, b2.min.y));
    const iz = Math.max(0, Math.min(b1.max.z, b2.max.z) - Math.max(b1.min.z, b2.min.z));
    const iv = ix * iy * iz;
    if (iv / v1 > 0.42) {
      const s2 = b2.getSize(new T.Vector3()), v2 = s2.x * s2.y * s2.z;
      if (v2 >= bestV) { best = o; bestV = v2; }
    }
  }
  return best;
}
function moveBesideOthers(id) {
  const bMe = vp.box([id]); if (bMe.isEmpty()) return;
  const others = roots().filter(o => o.id !== id && o.type !== 'sketch' && o.visible !== false).map(o => o.id);
  const bAll = vp.box(others); if (bAll.isEmpty()) return;
  const dx = r3(bAll.max.x - bMe.min.x + 10);
  commit(() => { const q = node(id); q.pos ||= [0, 0, 0]; q.pos[0] = adv.shift(q.pos[0], dx); });
  vp.fit();
  toast(`已將「${node(id)?.name}」移到旁邊並排！`, 'ok');
}

/** 畫面上方說明目前選到的是整個零件／面／邊，並直接提供情境式「下一步動作按鈕」 */
function selChip(top) {
  const el = $('#sel-chip'), ids = selIds(), s = S.sel[0]; if (!ids.length || session || measuring || grab?.on || sk.active || asm.mode !== 'asm') { el.replaceChildren(); return; }
  const n = node(ids[0]), rel = vp.related.filter(i => node(i) && isVisible(node(i))), part = consumed().has(ids[0]);
  const many = roots().filter(r => r.type !== 'sketch' && r.visible !== false).length >= 2;
  const actBtn = (label, fn, cls = '') => h('button', { class: 'btn sm ' + cls, onclick: fn }, label);
  const hold2 = (b, m) => grab ? grab.holdable(b, m) : b;
  const acts = [];
  let ovWarn = null;

  if (ids.length > 1) {
    const solids = ids.filter(isSolid).map(i => consumed().has(i) ? rootOf(i) : i);
    const uniq = [...new Set(solids)];
    if (uniq.length >= 2) {
      acts.push(
        actBtn('➕ 聯集', () => cmd.fuse()),
        actBtn('➖ 差集', () => cmd.cut(), 'pri'),
        uniq.length === 2 && actBtn('⇄ 反轉差集', () => add('cut', { ins: [uniq[1], uniq[0]] })),
        actBtn('🧲 黏合', () => cmd.glue()),
      );
    }
  } else if (part) {
    if (n?.type === 'sketch') acts.push(actBtn('✏️ 編輯草圖', () => editSketch(n.id), 'pri'));
  } else if (n?.type === 'sketch') {
    const hasSolid = roots().some(r => r.type !== 'sketch' && r.visible !== false);
    acts.push(
      actBtn('⬆️ 擠出長厚', () => cmd.extrude(), 'pri'),
      hasSolid && actBtn('✂️ 擠出挖孔', () => extrudeCutSketch(n.id)),
      actBtn('🔄 繞軸旋轉', () => cmd.revolve()),
      actBtn('✏️ 編輯草圖', () => editSketch(n.id)),
    );
  } else if (s?.sub?.kind === 'face' && s.sub.info?.t === 'PLANE') {
    acts.push(
      actBtn('✏️ 在此面畫草圖', () => cmd.sketch(), 'pri'),
      actBtn('🕳️ 在此面鑽孔', () => cmd.hole()),
      actBtn('🔲 從此面挖空', () => cmd.shell()),
      actBtn('🔩 貼上標準件', () => cmd.library()),
      many && actBtn('🔗 接合到此面', () => cmd.join()),
    );
  } else if (s?.sub?.kind === 'edge' && s.sub.info?.t === 'CIRCLE') {
    const sc = matchScrewForDia((s.sub.info.r || 0) * 2);
    acts.push(
      sc && actBtn(`🔩 配入 ${sc.size} 螺絲`, () => insertMatchedScrew(s.sub, sc), 'pri'),
      actBtn('📐 孔口倒角', () => cmd.chamfer()),
      actBtn('✨ 圓角', () => cmd.fillet()),
      many && actBtn('🔗 同軸接合', () => cmd.join()),
    );
  } else if (s?.sub?.kind === 'edge') {
    acts.push(
      actBtn('✨ 圓角', () => cmd.fillet(), 'pri'),
      actBtn('📐 倒角', () => cmd.chamfer()),
      actBtn('📏 量測', () => cmd.measure()),
    );
  } else if (n) {
    const host = overlappingHost(n);
    if (host) {
      ovWarn = h('span', { class: 'ov-warn' }, `⚠️ 與「${host.name}」重疊`);
      acts.push(
        actBtn(`✂️ 用它挖「${host.name}」`, () => add('cut', { ins: [host.id, n.id] }), 'pri'),
        actBtn('➡️ 移到旁邊並排', () => moveBesideOthers(n.id)),
      );
    } else {
      acts.push(
        hold2(actBtn('✥ 移動 (G)', () => cmd.move()), 'move'),
        hold2(actBtn('↻ 旋轉 (R)', () => cmd.rotate()), 'rotate'),
        n.type === 'cut' && (n.in?.length || 0) >= 2 && actBtn('⇄ 對調主體與刀具', () => swapCutOrder(n.id)),
        many && actBtn('✂️ 差集挖洞', () => cmd.cut()),
        many && actBtn('🔗 接合 (J)', () => cmd.join()),
      );
    }
  }

  const cleanActs = acts.filter(Boolean);
  el.replaceChildren(...[
    h('i', { class: 'dot' }),
    h('span', {},
      ids.length > 1 ? h('b', {}, `已選取 ${ids.length} 個零件`) : [part ? '👻 歷史步驟 ' : '已選取整個零件 ', h('b', {}, n?.name || '')],
      ids.length === 1 && s.sub && h('small', {}, `點到的${s.sub.kind === 'face' ? '面' : '邊'}：${descInfo(s.sub.kind, s.sub.info)}`)),
    ovWarn,
    part && h('button', { class: 'btn sm pri', onclick: () => select([{ id: rootOf(ids[0]) }]) }, '選取最終成品'),
    cleanActs.length > 0 && h('span', { class: 'sacts' }, ...cleanActs),
    rel.length && h('span', { class: 'rel' }, h('i', { class: 'dot blue' }), `${rel.length} 件相關零件`),
    rel.length && h('button', { class: 'btn sm', title: '把黏合或接合在一起的零件一起選取', onclick: () => select([...top, ...rel].map(id => ({ id }))) }, '一起選取'),
  ].filter(Boolean));
}
/** 點到幾件重疊的地方：先選最上面那件（Ctrl 加選時先不動），再列出來讓人改選 */
function pickShared(list, e) {
  const add = e.ctrlKey || e.shiftKey, by = { ctrlKey: e.ctrlKey, shiftKey: e.shiftKey }; if (!add) onClick(list[0], by, true);
  const m = menu({ x: e.clientX + 6, y: e.clientY }, list.map((q, i) => ({ label: node(q.item.id).name, icon: node(q.item.id).type, key: i ? undefined : '最上面', over: () => { vp.related = []; vp.highlight([{ id: q.item.id }]); }, run: () => onClick(q, by, true) })));
  m.prepend(h('p', { class: 'mt' }, '這裡有元件重疊，要選哪一個？')); m.shutdown = mark;
}
function onClick(hit, e, sure) {
  if (session) { if (hit) session.onPick(hit); return; }
  if (measuring) { measurePick(hit); return; }
  if (!hit) { if (!e.ctrlKey) select([]); return; }
  if (isLocked(node(hit.item.id))) { toast(`「${node(hit.item.id).name}」所在的圖層已鎖定`); return; }
  if (!sure && asm.mode === 'asm' && hit.item.kind !== 'sketch') { const l = vp.shared(e, hit).filter(q => node(q.item.id) && !isLocked(node(q.item.id))); if (l.length > 1) { pickShared(l, e); return; } }
  const s = makeHitSel(hit);
  if (e.ctrlKey || e.shiftKey) { const same = S.sel.find(q => q.id === s.id && q.sub?.i === s.sub?.i && q.sub?.kind === s.sub?.kind); select(same ? S.sel.filter(q => q !== same) : [...S.sel, s]); }
  else select([s]);
}
function selectChild(g, hit) { // 依零件順序找出群組內的子節點
  let k = hit.item.k; const walk = id => { const n = node(id); if (n.type === 'group') { for (const c of n.in) { const r = walk(c); if (r) return r; } return null; } const c = n.type === 'part' && S.res.nodes[id] ? count(n) : 1; if (k < c) return id; k -= c; return null; };
  const cnt = {}; const count = n => cnt[n.id] ?? 1;
  apiJson('rebuild', { doc: doc4(), show: S.doc.nodes.filter(n => n.type === 'part').map(n => n.id) }).then(r => { for (const [i, v] of Object.entries(r.nodes)) cnt[i] = v.parts?.length || 1; const id = walk(g.id); if (id) { expandTo(id); select([{ id }]); } }).catch(() => {});
}
on('result', () => { refreshStates(); return refreshView(); });
on('busy', b => { $('#busy').hidden = !b; });

// ================= 點選工作階段 =================
function defaultRadar(o) {
  return hit => {
    if (hit?.originPlane) return { ok: true, text: `✓ 基準面「${hit.originPlane.name}」— 點擊開始畫草圖` };
    if (!hit) {
      if (o.planes) return { text: '點選原點藍/綠/紅基準面，或點模型上的平面' };
      if (o.kind === 'edge') return { text: '請將游標移到零件的「邊緣線條」上點擊' };
      return null; // 說明已在提示列，不重複顯示在游標旁
    }
    if (o.radar) return o.radar(hit);
    const inf = infoOf(hit);
    if (o.kind === 'face' && !o.multi) {
      return inf.t === 'PLANE'
        ? { ok: true, text: `✓ 可選平面（${describe(hit)}）— 點擊採用` }
        : { ok: false, text: `✕ 這是${NAMES[inf.t] || '曲面'}，此功能需要點選「平面」` };
    }
    if (o.kind === 'edge') {
      return hit.kind === 'edge'
        ? { ok: true, text: `✓ ${describe(hit)} — 點擊選取` }
        : { ok: false, text: '✕ 這是面，請移到零件的「邊緣線條」上點擊' };
    }
    return { ok: true, text: `✓ ${describe(hit)} — 點擊採用` };
  };
}
/** 進入點選模式：{kind, multi, show:[id], hide:id, only:id, hint, onPick, marks, done, extra, planes, radar} */
function startSession(o) {
  toAsm(); endSession(true); setGz(null); stopMeasure(); session = { marks: [], ...o }; vp.pick = { kind: o.kind, id: o.only };
  $('#empty').hidden = true;
  if (o.planes) d3?.showPlanes(o.planes); else d3?.clearPlanes();
  d3?.setRadar(defaultRadar(o));
  d3?.refresh(); refreshCoach();
  hint(); rebuild(0);
}
/** 列出游標下前後重疊的面，不必轉視角 */
function throughMenu(e) {
  const at = vp.pick, list = vp.through(e); if (!list.length) return;
  menu({ x: e.clientX, y: e.clientY }, list.map(q => ({ label: `${node(q.item.id)?.name ?? ''}：${faceName(q)}`, over: () => vp.hover(q, true), run: () => { vp.hover(null); if (vp.pick === at && (session || measuring)) onClick(q, e); } })));
}
function hint() {
  const el = $('#hint'); if (!session) { el.replaceChildren(); return; }
  el.replaceChildren(h('span', {}, session.hint + (session.multi ? `（已選 ${session.marks.filter(Boolean).length}）` : '')), h('span', { class: 'thru' }, 'Tab 或右鍵：選被擋住的面'), ...(session.extra || []), h('button', { class: 'btn sm' + (session.multi ? ' pri' : ''), onclick: () => endSession() }, session.multi ? '完成' : '取消'));
}
function endSession(silent) { if (!session) return; const d = session.done; session = null; vp.pick = null; faces.close(); $('#empty').hidden = false; d3?.clearPlanes(); d3?.setRadar(null); hint(); if (!silent) rebuild(0); d?.(); renderProps(); d3?.refresh(); refreshCoach(); }
const makeRef = hit => apiJson('ref', { doc: doc4(), id: hit.item.id, k: hit.item.k, kind: hit.kind, i: hit.i });

/** 為節點欄位點選面/邊 */
async function pickField(id, f) {
  const n = node(id), base = n.in[0], refs = f.multi ? n.p[f.k] || [] : n.p[f.k] ? [n.p[f.k]] : [];
  startSession({ kind: f.kind, multi: f.multi, show: [base], hide: id, only: base, field: f.k, hint: f.kind === 'edge' ? '點選邊線加入或移除' : f.multi ? '點選面加入或移除' : '點選一個平面',
    onPick: async hit => {
      const s = session, i = s.marks.findIndex(m => m && m.k === hit.item.k && m.i === hit.i);
      if (f.multi) {
        if (i >= 0) { s.marks.splice(i, 1); commit(() => { node(id).p[f.k].splice(i, 1); }); }
        else { try { const r = await makeRef(hit); if (session !== s) return; s.marks.push({ id: base, k: hit.item.k, i: hit.i }); commit(() => { (node(id).p[f.k] ||= []).push(r); }); } catch (e) { toast(e.message, 'err'); } }
        hint(); mark();
      } else { if (infoOf(hit).t !== 'PLANE') { toast('請選擇平面'); return; } const r = await makeRef(hit); const q = localPoint(hit, r); commit(() => { const p = node(id).p; p[f.k] = r; if (n.type === 'hole' && !(p.points?.length)) p.points = [q]; }); endSession(); }
    } });
  if (refs.length) { const s = session; try { const m = await apiJson('match', { doc: doc4(), id: base, kind: f.kind, refs }); if (session === s) { s.marks = m.map(x => x && { ...x, id: base }); hint(); mark(); } } catch { /* 標示失敗不影響編輯 */ } }
}
/** 點擊位置 → 面的區域座標（與後端 face_plane 相同定義） */
function localPoint(hit, r) {
  const n = new T.Vector3(...r.d), c = new T.Vector3(...r.c), x = Math.abs(n.z) > 0.999 ? new T.Vector3(1, 0, 0) : new T.Vector3(0, 0, 1).cross(n).normalize(), y = n.clone().cross(x);
  const p = hit.point.clone().applyMatrix4(hit.item.m.clone().invert()).applyMatrix4(hit.item.own).sub(c), k = v => Math.round(v * 2) / 2; return [k(p.dot(x)), k(p.dot(y))];
}

// ================= 建立特徵 =================
function add(type, { p = {}, ins = [], name, ...rest } = {}, noSel) {
  const id = newId(), n = { id, type, name: uniqueName(name || TYPES[type].n), visible: true, pos: [0, 0, 0], rot: [0, 0, 0], p: { ...defaults(type), ...p }, in: ins, ...rest };
  if (type === 'sketch') { delete n.pos; delete n.rot; }
  const first = ins.map(node).find(q => q && q.type !== 'sketch'); if (first) { n.color ??= first.color; n.material ??= first.material; for (const k of ['color', 'material']) if (n[k] === undefined) delete n[k]; }
  commit(d => {
    if (first?.motion && !consumed().has(first.id)) { n.motion = first.motion; delete first.motion; }
    if (first && !consumed().has(first.id)) for (const k of ['make', 'lay', 'layer', 'glue']) if (first[k]) { n[k] ??= first[k]; delete first[k]; } // 運動與圖層屬於頂層實體
    if (!n.layer && activeLayer && layerOf(activeLayer)) n.layer = activeLayer;
    const mod = TYPES[type].feat && ins.length ? ins.at(-1) : null; // 對子節點套用修改時，插入到原父節點之間
    const ps = mod && isSolid(mod) ? parentsOf(mod) : []; d.nodes.push(n); for (const q of ps) q.in = q.in.map(i => i === mod ? id : i);
    for (const s of d.nodes) if (s.type === 'sketch' && ins.length === 1 && false) s.p.ref.node = id;
  });
  if (!ins.length && type !== 'sketch' && !rest.pos) (S.fresh ||= []).push([id]);
  treeOpen.add(id); if (!noSel) select([{ id }]); return id;
}
function target(label) { // 目前要修改的實體
  const ids = selIds().filter(isSolid); if (ids.length === 1) return ids[0]; const r = roots().filter(n => n.type !== 'sketch' && n.visible !== false); if (!ids.length && r.length === 1) return r[0].id;
  toast(r.length ? `請先選取一個實體，再使用「${label}」` : '目前沒有實體，請先建立一個'); return null;
}
const subs = (id, kind) => S.sel.filter(s => s.id === id && s.sub?.kind === kind);
async function modifier(type) {
  const t = target(TYPES[type].n); if (!t) return; const f = TYPES[type].f.find(q => q.t === 'pick'); let p = {};
  if (f) {
    const ss = subs(t, f.kind).filter(s => type !== 'hole' || s.sub.info.t === 'PLANE'), refs = [];
    try { for (const s of f.multi ? ss : ss.slice(0, 1)) refs.push(await apiJson('ref', { doc: doc4(), id: t, k: s.sub.k, kind: f.kind, i: s.sub.i })); } catch (e) { toast(e.message, 'err'); return; }
    if (refs.length) p[f.k] = f.multi ? refs : refs[0]; if (type === 'hole') p.points = refs.length ? [[0, 0]] : [];
    const id = add(type, { p, ins: [t] }); if (!refs.length) pickField(id, f);
  } else add(type, { ins: [t] });
}
function boolean(type) {
  const ids = selIds().filter(isSolid), min = type === 'group' ? 1 : 2;
  const rs = [...new Set(ids.map(i => consumed().has(i) ? rootOf(i) : i))];
  if (rs.length >= min) { add(type, { ins: rs }); return; }
  // 兩段式互動布林點選：當只選了 1 件（或未選但畫面有 ≥2 件）時，直接進入點選另一件模式！
  const allTops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  if (type !== 'group' && allTops.length >= 2) {
    if (rs.length === 0) {
      startSession({
        kind: 'any',
        hint: `【${TYPES[type].n} 1/2】請點選第 1 個${type === 'cut' ? '要保留的主體零件' : '零件'}`,
        onPick: hit => {
          const a = rootOf(hit.item.id);
          if (!isSolid(a)) return;
          endSession(true);
          select([{ id: a }]);
          boolean(type);
        },
      });
      vp.pick = {};
      return;
    }
    const aId = rs[0], aName = node(aId)?.name || '零件';
    let asCutter = false;
    const mkHint = () => type === 'cut'
      ? (asCutter ? `【差集 2/2】把「${aName}」當刀具，請點選要被挖洞的主體零件` : `【差集 2/2】保留主體「${aName}」，請點選要用來挖掉它的刀具零件`)
      : `【${TYPES[type].n} 2/2】已選「${aName}」，請點選另一個要${type === 'fuse' ? '合併' : '取交集'}的零件`;
    const flipBtn = type === 'cut' ? [h('button', { class: 'btn sm', onclick: () => { asCutter = !asCutter; if (session) { session.hint = mkHint(); flipBtn[0].textContent = asCutter ? `⇄ 改為保留「${aName}」` : `⇄ 改把「${aName}」當刀具`; hint(); } } }, `⇄ 改把「${aName}」當刀具`)] : [];
    startSession({
      kind: 'any',
      hint: mkHint(),
      extra: flipBtn,
      radar: hit => {
        const bId = rootOf(hit.item.id);
        if (bId === aId) return { ok: false, text: `✕ 這是同一個零件「${aName}」，請點選另一個零件` };
        const bName = node(bId)?.name || '';
        return { ok: true, text: type === 'cut' ? (asCutter ? `✓ 點擊以「${aName}」挖掉「${bName}」` : `✓ 點擊用「${bName}」挖掉「${aName}」`) : `✓ 點擊與「${bName}」${TYPES[type].n}` };
      },
      onPick: hit => {
        const bId = rootOf(hit.item.id);
        if (!isSolid(bId) || bId === aId) { toast('請點選另一個不同的實體零件'); return; }
        endSession(true);
        add(type, { ins: type === 'cut' && asCutter ? [bId, aId] : [aId, bId] });
      },
    });
    vp.pick = {};
    return;
  }
  toast(`「${TYPES[type].n}」需要至少 ${min} 個實體：請先建立第 2 個零件`);
}
function freeSketches(min, label) {
  let ids = selIds().filter(i => node(i).type === 'sketch'); const used = consumed(), free = S.doc.nodes.filter(n => n.type === 'sketch' && !used.has(n.id)); if (ids.length < min && free.length === min) ids = free.map(n => n.id);
  if (ids.length < min) { if (min === 1) { toast('先畫一個草圖，完成後會自動接續'); cmd.sketch(label); } else gd.explainUnavailableTool(label, guideCtx); return null; } return ids;
}
function fromSketch(type, sid) {
  const s = node(sid), p = {}, ins = [sid]; const ref = s.p.plane === 'face' && s.p.ref?.node;
  if (ref && node(ref)) { ins.push(rootOf(ref) === rootOf(sid) ? ref : rootOf(ref)); p.op = 'join'; } add(type, { p, ins });
}
const primitives = ['box', 'cylinder', 'tube', 'cone', 'sphere', 'torus', 'prism', 'wedge'];
const cmd = {
  ...Object.fromEntries([...primitives, 'text'].map(t => [t, () => { const f = S.sel.find(s => s.sub?.kind === 'face' && s.sub.info.t === 'PLANE'), first = !S.doc.nodes.length; add(t, f ? attachTo(f.sub) : {}); if (first) S.fit = true; }])),
  sketch(then) {
    const next = typeof then === 'string' ? then : null, f = S.sel.find(s => s.sub?.kind === 'face' && s.sub.info.t === 'PLANE' && !consumed().has(s.id));
    const begin = p => { endSession(true); newSketch(p, next); }, face = async (id, k, i) => { try { begin({ plane: 'face', ref: await apiJson('ref', { doc: doc4(), id, k, kind: 'face', i }) }); } catch (e) { toast(e.message, 'err'); } };
    if (f) { face(f.id, f.sub.k, f.sub.i); return; }
    startSession({ kind: 'face', hint: '選擇草圖平面（可直接點 3D 原點藍/綠/紅基準面，或點選模型上的平面）', planes: p => begin({ plane: p }), extra: [['XY', '上視 XY'], ['XZ', '前視 XZ'], ['YZ', '側視 YZ']].map(([p, l]) => h('button', { class: 'btn sm', onclick: () => begin({ plane: p }) }, l)), onPick: hit => infoOf(hit).t === 'PLANE' ? face(hit.item.id, hit.item.k, hit.i) : toast('請選擇平面') });
  },
  extrude() { const s = freeSketches(1, 'extrude'); if (s) fromSketch('extrude', s[0]); }, revolve() { const s = freeSketches(1, 'revolve'); if (s) fromSketch('revolve', s[0]); },
  loft() { const s = freeSketches(2, 'loft'); if (s) add('loft', { ins: s }); }, sweep() { const s = freeSketches(2, 'sweep'); if (s) add('sweep', { ins: s.slice(0, 2) }); },
  ...Object.fromEntries(['fillet', 'chamfer', 'shell', 'hole', 'split', 'scale', 'mirror', 'linear', 'polar'].map(t => [t, () => modifier(t)])), ...Object.fromEntries(['fuse', 'cut', 'common', 'group'].map(t => [t, () => boolean(t)])),
  library() { openLibrary({ params: S.doc.params, onWizard: k => wiz.openWizardHub(wizCtx, k), onInsert: (spec, vals) => { const f = S.sel.find(s => s.sub && (s.sub.info.t === 'PLANE' || s.sub.info.t === 'CIRCLE')), a = f ? attachTo(f.sub) : {}, first = !S.doc.nodes.length; add('part', { name: spec.name, p: { part: spec.id, ...vals }, ...a }); if (first) S.fit = true; toast(f ? `已將「${spec.name}」貼附到選取位置` : `已加入「${spec.name}」。用「貼附」可快速對齊到面或孔`, 'ok'); suggest(autoAssemble); } }); },
  wizard() { wiz.openWizardHub(wizCtx); },
  measure() { if (measuring) { stopMeasure(); return; } toAsm(); endSession(); select([]); setGz(null); measuring = { picks: [] }; d3?.setRadar(hit => !hit ? { text: `【量測 ${(measuring?.picks.length || 0) + 1}/2】移到任意面、邊或圓孔上點擊` } : { ok: true, text: `✓ ${describe(hit)} — 點擊量測` }); d3?.refresh(); refreshCoach(); measureHint('【量測 1/2】點選第一個面、邊或圓孔查看尺寸，再點第二個目標計算最短距離、圓心距與夾角'); syncTools(); },
  section() { const b = $('#section-box'); b.hidden = !b.hidden; if (!b.hidden && !b.children.length) buildSection(); applySection(); syncTools(); },
  attach() { const n = one(); if (!n || n.type === 'sketch' || consumed().has(n.id)) { toast('請先選取要移動的頂層零件，再點「貼附」'); return; } startSession({ kind: 'any', hint: `將「${n.name}」貼附到：點「平面」可貼平對齊，點「圓孔邊緣」可自動同心對齊！`, radar: hit => hit.item.id === n.id ? { ok: false, text: `✕ 這是「${n.name}」自己，請點選其他零件上的平面或圓孔` } : ['PLANE', 'CIRCLE'].includes(infoOf(hit).t) ? { ok: true, text: `✓ 點擊貼附到 ${describe(hit)}` } : { ok: false, text: '✕ 貼附需要點選「平面」或「圓形孔邊」' }, onPick: hit => { const t = infoOf(hit).t; if (hit.item.id === n.id) return toast('請點選其他物件'); if (t !== 'PLANE' && t !== 'CIRCLE') return toast('請點選平面或圓形邊'); const own = faces.mine; endSession(true); attachPart(n, hit, own); } }); vp.pick = {}; faces.open(n.id); },
  join: () => { checks.join(); }, check: () => checks.toggle(),
  auto: () => autoAssemble(), glue: () => glueToggle(selIds(), (a, b) => checks.mate({ id: a }, { id: b }, null, false), id => { select([{ id }]); setGz('translate'); }),
  import: () => $('#file-import').click(), move: () => toggleGz('translate'), rotate: () => toggleGz('rotate'),
};
const r3 = v => { const r = Math.round(v * 1e4) / 1e4; return Object.is(r, -0) ? 0 : r; };
function placeOf(m) { const p = new T.Vector3(), q = new T.Quaternion(), s = new T.Vector3(); m.decompose(p, q, s); const e = new T.Euler().setFromQuaternion(q, 'XYZ'); return { pos: p.toArray().map(r3), rot: [e.x, e.y, e.z].map(v => r3(v * 180 / Math.PI)) }; }
/** 由伺服器算出貼附的擺法：保留目前方向，會穿進去才改。keep：目前位置沒問題就不動 */
const fitTo = (id, b, view, keep = false, face) => apiJson('joints/attach', { doc: { params: S.doc.params, nodes: S.doc.nodes, layers: S.doc.layers }, id, b, view, keep, face });
const stillIn = (n, r) => r.clash && toast(`「${n.name}」放在這裡仍會重疊 ${fmt(r.clash)} mm³，請換一個位置或調整尺寸`, 'err');
const eyeFrom = (info, m) => vp.cam.position.clone().sub(new T.Vector3(...info.c).applyMatrix4(m)).toArray();
async function attachPart(n, hit, own) {
  const doc = S.doc, sig = JSON.stringify(doc.nodes);
  try {
    const r = await fitTo(n.id, { id: hit.item.id, k: hit.item.k, kind: hit.kind, i: hit.i }, hit.n?.toArray() || eyeFrom(infoOf(hit), hit.item.m), false, own && { k: own.item.k, i: own.i }); if (S.doc !== doc || JSON.stringify(doc.nodes) !== sig) return;
    adjust.drop(n.id, mat4(r.m).multiply(adjust.loc(n.id))); select([{ id: n.id }]); setGz('translate'); stillIn(n, r);
  } catch (e) { toast(e.message, 'err'); }
}
function attachTo(sub) {
  const it = vp.items.find(x => x.h === sub.h && x.m.equals(sub.m)); S.aim = it ? { b: { id: it.id, k: it.k, kind: sub.kind, i: sub.i }, view: eyeFrom(sub.info, sub.m) } : null;
  const c = new T.Vector3(...sub.info.c).applyMatrix4(sub.m), n = new T.Vector3(...sub.info.d).transformDirection(sub.m); if (sub.kind === 'edge' && n.dot(vp.cam.position.clone().sub(c)) < 0) n.negate();
  return placeOf(new T.Matrix4().compose(c, new T.Quaternion().setFromUnitVectors(new T.Vector3(0, 0, 1), n), new T.Vector3(1, 1, 1)));
}

// ================= 草圖 =================
const dependsOn = (id, on, seen = new Set()) => { if (id === on) return true; if (seen.has(id)) return false; seen.add(id); const n = node(id); return !!n && ([...(n.in || []), n.p?.plane === 'face' && n.p.ref?.node].filter(Boolean).some(i => dependsOn(i, on, seen))); };
async function sketchContext(n, nodes) {
  const ids = n.p.plane === 'face' ? [n.p.ref?.node] : roots().filter(r => r.type !== 'sketch' && r.visible !== false && !dependsOn(r.id, n.id)).map(r => r.id);
  const r = await apiJson('rebuild', { doc: { params: S.doc.params, nodes }, show: ids.filter(Boolean) }); if (r.nodes[n.id].error && !r.nodes[n.id].plane && !n.sk?.entities.length) throw new Error(r.nodes[n.id].error);
  const pl = r.nodes[n.id].plane; if (!pl) return []; const inv = new T.Matrix4().makeBasis(new T.Vector3(...pl.x), new T.Vector3(...pl.y), new T.Vector3(...pl.z)).setPosition(...pl.o).invert(), flat = [], all = []; const v = new T.Vector3();
  for (const id of ids) for (const p of r.nodes[id]?.parts || []) { const d = await getMesh(p.h), M = inv.clone().multiply(mat4(p.m)), a = d.eg.attributes.position.array; for (const e of d.edges) { if (!e.segs) continue; const pts = []; let co = true; for (let s = 0; s <= e.segs; s++) { const o = s < e.segs ? (e.o + s) * 6 : (e.o + s - 1) * 6 + 3; v.set(a[o], a[o + 1], a[o + 2]).applyMatrix4(M); pts.push([v.x, v.y]); if (Math.abs(v.z) > 0.01) co = false; } if (co) flat.push(pts); all.push(pts); } }
  return flat.length || all.length > 250 ? flat : all;
}
async function newSketch(p, next) {
  toAsm(); const n = { id: newId(), type: 'sketch', name: uniqueName('草圖'), visible: true, ...(activeLayer && layerOf(activeLayer) ? { layer: activeLayer } : {}), p: { ...defaults('sketch'), ...p }, in: [], sk: { points: {}, entities: [], constraints: [] } };
  try { const refs = await sketchContext(n, [...S.doc.nodes, n]); sk.open({ name: n.name, sk: n.sk, refs, onDone: k => { if (!k.entities.length) { toast('草圖是空的，未建立'); return; } n.sk = k; commit(d => d.nodes.push(n)); select([{ id: n.id }]); if (S.doc.nodes.length === 1) S.fit = true; if (next) { fromSketch(next, n.id); } else toast(`已建立「${n.name}」`, 'ok', { label: '擠出', run: () => node(n.id) && fromSketch('extrude', n.id) }); } }); } catch (e) { toast(e.message, 'err'); }
}
async function editSketch(id) {
  toAsm();  endSession(true); const n = node(id); let refs = []; try { refs = await sketchContext(n, S.doc.nodes); } catch (e) { toast(e.message, 'err'); }
  sk.open({ name: n.name, sk: n.sk, refs, onDone: (k, dirty) => { if (dirty) commit(() => { node(id).sk = k; }); } });
}

// ================= 移動／旋轉、量測、剖面 =================
/** 沒有選取時，移動與旋轉要用的零件：上一次選的（還在而且看得到），否則最後一個顯示的 */
let lastSel = [];
function fallback() { const ok = roots().filter(n => n.type !== 'sketch' && isVisible(n) && !isLocked(n)), l = ok.filter(n => lastSel.includes(n.id)); return (l.length ? l : ok.slice(-1)).map(n => n.id); }
function toggleGz(m) {
  if (S.sel.length || session) return setGz(gz === m ? null : m); const ids = fallback(); if (!ids.length) { toast('還沒有零件可以移動或旋轉'); return; }
  toAsm(); select(ids.map(id => ({ id }))); setGz(m);
}
function setGz(m) { if (m) toAsm(); gz = m; updateGizmo(); syncTools(); d3?.refresh(); }
function updateGizmo() {
  adjust.update(); const ids = movable(), n = one();
  if (asm.mode === 'asm' && gz && ids.length && !session && ids.every(i => S.res.nodes[i]?.loc)) { vp.setGizmo(gz, ids.length === 1 ? mat4(S.res.nodes[ids[0]].loc) : new T.Matrix4().makeTranslation(adjust.pivot(ids)), adjust.own(ids)); return; } if (asm.mode !== 'asm' || !gz || !n || n.type === 'sketch' || !S.res.nodes[n.id]?.loc || session) { vp.setGizmo(null); return; } vp.setGizmo(gz, chain(n.id).multiply(mat4(S.res.nodes[n.id].loc)), [n.id]);
}
function gizmoMove(p) {
  if (!adjust.st || !vp.gz0) return; const e = vp.last || {}, all = adjust.st.all, D = adjust.stick(p.matrixWorld.clone().multiply(vp.gz0.clone().invert()), e, ['X', 'Y', 'Z'].map(k => +(vp.gizmo.axis || 'XYZ').includes(k)), !!(e.altKey || e.shiftKey), !!e.altKey); vp.pose(x => all.includes(x.id) ? D : null);
}
function gizmoEnd(p) { const n = one(), ids = movable(); if (adjust.st) { adjust.finish(); return; } if (ids.length) { adjust.moveBy(p.matrixWorld.clone().multiply(vp.gz0.clone().invert()), adjust.own(ids), ids[0]); return; } if (!n) return; const a = placeOf(chain(n.id).invert().multiply(p.matrixWorld)), old = placeOf(mat4(S.res.nodes[n.id].loc)); commit(() => { for (const k of ['pos', 'rot']) node(n.id)[k] = a[k].map((v, i) => Math.abs(v - old[k][i]) < 1e-3 ? n[k]?.[i] ?? v : Math.round(v * 100) / 100); }); renderProps(); }
function stopMeasure() { if (!measuring) return; measuring = null; vp.annotate([]); $('#hint').replaceChildren(); d3?.setRadar(null); mark(); syncTools(); d3?.refresh(); refreshCoach(); }
function measureHint(t) { $('#hint').replaceChildren(h('span', {}, t), h('button', { class: 'btn sm', onclick: stopMeasure }, '結束量測')); }
async function measurePick(hit) {
  if (!hit) return; const q = measuring; if (q.picks.length === 2) { q.picks = []; vp.annotate([]); } q.picks.push(hit); mark(); if (q.picks.length < 2) { measureHint(descInfo(hit.kind, infoOf(hit)) + '。再點第二個計算距離'); return; }
  try { const r = await apiJson('measure', Object.fromEntries(['a', 'b'].map((k, i) => [k, { h: q.picks[i].item.h, m: q.picks[i].item.m.elements, kind: q.picks[i].kind, i: q.picks[i].i }]))); if (measuring !== q) return; vp.annotate(r.dist > 1e-6 ? [vp.line(r.p, r.q)] : []); measureHint([`最短距離 ${fmt(r.dist, 3)} mm`, r.centers != null && `圓心距 ${fmt(r.centers, 3)} mm`, r.angle != null && `夾角 ${fmt(r.angle, 2)}°`].filter(Boolean).join('，')); } catch (e) { toast(e.message, 'err'); }
}
const adjust = new Adjust({ vp, placeOf, renderProps: () => renderProps(), gizmo: () => asm.mode === 'asm' && !session && gz, picked: movable, sync: () => { updateGizmo(); syncTools(); }, box: h('div') }); $('#dock').append(adjust.box); $('#stage').insertBefore(adjust.tips, $('#dock'));
const autoAssemble = () => { if (!roots().some(n => n.type !== 'sketch')) { toast('請先放入齒輪等零件，再按「自動組裝」'); return; } toAsm(); endSession(true); stopMeasure(); setGz(null); autoDialog(selIds().map(rootOf).filter((v, i, a) => a.indexOf(v) === i), { vp, play: () => mo.playing || mo.toggle() }); };
faces = new FaceCards({ vp, box: h('div'), pick: hit => session?.onPick(hit) }); $('#dock').append(faces.box);
checks = new Joints({ vp, adjust, bed: () => asm.bed.slice(0, 2), hint: $('#hint'), sync: () => syncTools(), hidden: () => asm.mode !== 'asm' || !$('#motion-box').hidden && (mo.playing || mo.t > 0) || !!session || !!measuring || sk.active || !!grab?.on,
  start: o => { select([]); startSession({ kind: 'any', ...o }); vp.pick = {}; }, stop: () => endSession(true), step: (m, t) => { if (!session) return; session.marks = m ? [m] : []; session.hint = t; hint(); mark(); if (m) faces.open(m.id, false); else faces.close(); } });
$('#empty').addEventListener('contextmenu', e => { e.preventDefault(); nodeMenu({ x: e.clientX, y: e.clientY }); });
$('#stage').insertBefore(checks.layer, $('#cube-wrap')); $('#dock').append(checks.panel); $('#stage').append(h('div', { id: 'sel-chip', role: 'status' }));
adv.hooks.arrange = (sets, k) => adjust.arrange(sets.map(([l, a, d]) => [l, new T.Vector3().setComponent('xyz'.indexOf(a), d)]), k);
{ const top = [$('#sel-chip'), $('#hint')], ro = new ResizeObserver(() => $('#stage').style.setProperty('--tip-top', Math.max(12, ...top.filter(e => e.offsetHeight && e.offsetTop < 60).map(e => e.offsetTop + e.offsetHeight + 8)) + 'px')); top.forEach(e => ro.observe(e)); } // 上方的提示依序往下排
coachEl = h('div', { id: 'coach-box', hidden: true }); $('#stage').append(coachEl);
d3 = new Direct3D({ vp, stage: $('#stage'), chain, renderProps: () => renderProps(), hidden: () => asm.mode !== 'asm' || !!session || !!measuring || sk.active || !!grab?.on || !!gz || (!$('#motion-box').hidden && (mo.playing || mo.t > 0)) });
grab = new Grab({ vp, adjust, hint: $('#hint'), ids: () => { const q = session?.marks[0]; if (!S.sel.length && q?.whole) select([{ id: q.id }]); return [...new Set(selIds().filter(i => node(i)?.type !== 'sketch').map(rootOf))]; }, pick: id => select([{ id }]), last: () => { const l = fallback(); if (l.length) { toAsm(); select(l.map(id => ({ id }))); } return l; }, before: () => { toAsm(); endSession(true); stopMeasure(); checks.closeBar?.(); vp.setGizmo(null); }, moving: v => { $('#stage').classList.toggle('grabbing', v); checks.place(); d3?.refresh(); if (v) $('#sel-chip').replaceChildren(); }, after: () => { updateGizmo(); mark(); checks.place(); d3?.refresh(); } });
const sec = { ax: 'y', t: 0.5, flip: false };
function buildSection() {
  const b = $('#section-box'), seg = h('div', { class: 'seg' }), draw = () => { seg.replaceChildren(...['x', 'y', 'z'].map(a => h('button', { class: sec.ax === a ? 'on' : '', onclick: () => { sec.ax = a; draw(); applySection(); } }, a.toUpperCase() + ' 向'))); }; draw();
  b.replaceChildren(h('b', {}, '剖面檢視'), seg, h('input', { type: 'range', min: 0, max: 1, step: 0.002, value: String(sec.t), 'aria-label': '剖面位置', oninput: e => { sec.t = +e.target.value; applySection(); } }), h('p', { class: 'note', style: { margin: '2px 0 4px' } }, '💡 切開後可搭配「量測 (M)」直接點選內部腔壁檢查組裝間隙！'), h('div', { class: 'acts', style: { margin: 0 } }, h('button', { class: 'btn sm', onclick: () => { sec.flip = !sec.flip; applySection(); } }, '反向'), h('button', { class: 'btn sm', onclick: () => cmd.section() }, '關閉')));
}
function applySection() {
  let c = null; if (!$('#section-box').hidden) { const b = vp.box(); if (!b.isEmpty()) { const n = new T.Vector3(+(sec.ax === 'x'), +(sec.ax === 'y'), +(sec.ax === 'z')), v = b.min[sec.ax] + (b.max[sec.ax] - b.min[sec.ax]) * sec.t, s = sec.flip ? -1 : 1; c = new T.Plane(n.multiplyScalar(s), -v * s); } }
  if (c || vp.clip) { vp.clip = c; vp.style(); mark(); }
}

// ================= 模型樹 =================
function expandTo(id) { for (let p = parentsOf(id)[0]; p; p = parentsOf(p.id)[0]) treeOpen.add(p.id); }
function renderTree() {
  const el = $('#tree'), ids = selIds(), y = el.scrollTop, out = [];
  const row = (n, d) => {
    const err = S.res.nodes[n.id]?.error, kids = (n.in || []).map(node).filter(Boolean), op = treeOpen.has(n.id), lay = !d && n.layer ? layerOf(n.layer) : null, sw = n.type !== 'sketch' && (n.color || lay?.color), hid = !d && !isVisible(n);
    const r = h('div', { class: `row${ids.includes(n.id) ? ' sel' : ''}${hid || n.off ? ' off' : ''}${err ? ' err' : ''}`, role: 'treeitem', 'aria-selected': String(ids.includes(n.id)), 'data-id': n.id, title: err || (lay ? `圖層：${lay.name}` : ''), style: { paddingLeft: 4 + d * 15 + 'px' },
      onclick: e => { if (e.ctrlKey) select(ids.includes(n.id) ? S.sel.filter(s => s.id !== n.id) : [...S.sel, { id: n.id }]); else select([{ id: n.id }]); }, ondblclick: () => n.type === 'sketch' ? editSketch(n.id) : rename(n.id), oncontextmenu: e => { e.preventDefault(); if (!selIds().includes(n.id)) select([{ id: n.id }]); nodeMenu({ x: e.clientX, y: e.clientY }); } },
      h('button', { class: 'tw' + (op ? ' open' : ''), tabIndex: -1, 'aria-label': '展開', style: { visibility: kids.length ? '' : 'hidden' }, onclick: e => { e.stopPropagation(); op ? treeOpen.delete(n.id) : treeOpen.add(n.id); renderTree(); } }, ic('chev')), ic(n.type), h('span', { class: 'nm' }, n.name), sw && h('span', { class: 'sw', style: { background: sw } }), err && h('span', { class: 'bad' }, ic('warn')),
      !d && h('button', { class: 'ib eye' + (n.visible === false ? ' off' : ''), tabIndex: -1, title: '顯示／隱藏', 'aria-label': '顯示或隱藏', onclick: e => { e.stopPropagation(); commit(() => { n.visible = n.visible === false; }); } }, ic(n.visible === false ? 'eyeoff' : 'eye')));
    out.push(r); if (op) kids.forEach(k => row(k, d + 1));
  };
  roots().forEach(n => row(n, 0)); el.replaceChildren(...(out.length ? out : [h('p', { class: 'none' }, '尚無特徵。從上方工具列開始建立。')])); el.scrollTop = y;
}
function rename(id) {
  const r = $(`.row[data-id="${id}"] .nm`); if (!r) return; const n = node(id); let live = true; const stop = ok => { if (!live) return; live = false; const v = inp.value.trim(); if (ok && v && v !== n.name) commit(() => { node(id).name = v; }); renderTree(); renderProps(); };
  const inp = h('input', { type: 'text', value: n.name, onkeydown: e => { e.stopPropagation(); if (e.key === 'Enter') stop(true); if (e.key === 'Escape') stop(false); }, onblur: () => stop(true), onclick: e => e.stopPropagation(), ondblclick: e => e.stopPropagation() }); r.replaceWith(inp); inp.focus(); inp.select();
}
const canOff = n => (n.in || []).some(i => node(i) && node(i).type !== 'sketch') && n.type !== 'group' && !(n.type === 'sketch');
function subtree(id, s = new Set()) { if (!s.has(id)) { s.add(id); (node(id)?.in || []).forEach(i => subtree(i, s)); } return s; }
function remove(ids, deep) {
  if (!ids.length) return; commit(d => {
    for (const id of ids) {
      const n = node(id); if (!n) continue; const gone = deep ? subtree(id) : new Set([id]), heir = deep ? null : (n.in || []).filter(i => node(i)?.type !== 'sketch').at(TYPES[n.type].feat ? -1 : 0);
      for (const q of d.nodes) { if (gone.has(q.id)) continue; q.in = (q.in || []).flatMap(i => gone.has(i) ? (heir && !q.in.includes(heir) && i === id ? [heir] : []) : [i]); if (heir && q.p?.ref?.node === id) q.p.ref.node = heir; }
      if (n.motion && heir && !consumed().has(id)) node(heir).motion = n.motion;
      d.nodes = d.nodes.filter(q => !gone.has(q.id));
    }
    if (d.joints) { d.joints = d.joints.filter(j => node(j.a) && node(j.b)); if (!d.joints.length) delete d.joints; }
  }); select([]);
}
function duplicate() {
  const ids = selIds().filter(i => !consumed().has(i)); if (!ids.length) { toast('請選取頂層物件再複製'); return; } const made = [], tag = newId(), whole = {};
  commit(d => { for (const id of ids) { const map = {}; for (const i of subtree(id)) map[i] = newId() + Object.keys(map).length; for (const i of Object.keys(map)) { const c = JSON.parse(JSON.stringify(node(i))); c.id = map[i]; if (c.glue) c.glue += '-' + tag; c.in = c.in.map(k => map[k]); if (c.p.ref && map[c.p.ref.node]) c.p.ref.node = map[c.p.ref.node]; if (i === id) { c.name = uniqueName(c.name.replace(/ \d+$/, '')); if (c.type === 'sketch' && c.pos && typeof c.pos[0] === 'number') c.pos[0] += 10; made.push({ id: c.id }); } d.nodes.push(c); } Object.assign(whole, map); } const js = copyJoints(d.joints, whole); if (js.length) d.joints.push(...js); (S.fresh ||= []).push(made.map(m => m.id)); }); select(made);
}
function nodeMenu(at) {
  const ids = selIds(), n = one(), top = ids.length && ids.every(i => !consumed().has(i));
  if (!ids.length) {
    menu(at, [
      { label: '✏️ 畫 2D 草圖', icon: 'sketch', key: 'K', run: () => cmd.sketch() },
      { label: '📦 新增方塊', icon: 'box', run: () => cmd.box() },
      { label: '🛢️ 新增圓柱', icon: 'cylinder', run: () => cmd.cylinder() },
      { label: '🔩 標準零件庫…', icon: 'part', key: 'P', run: () => cmd.library() },
      { label: '✨ 精靈與方便工具…', icon: 'spark', key: 'W', run: () => cmd.wizard() },
      null,
      { label: '縮放至全部', icon: 'fit', key: 'F', run: () => vp.fit() }, ...(vp.roll ? [{ label: '視角轉正', icon: 'rotate', run: () => vp.setRoll(0) }] : []),
      { label: '貼上', icon: 'copy', key: 'Ctrl+V', run: adv.paste },
      S.doc.nodes.some(q => q.visible === false) && { label: '全部顯示', icon: 'eye', run: () => commit(d => d.nodes.forEach(q => { q.visible = true; })) },
      { label: '🧭 互動介面導覽', icon: 'help', run: () => gd.startTour(guideCtx) },
    ].filter(Boolean));
    return;
  }
  const sub = S.sel.length === 1 ? S.sel[0].sub : null;
  const subItems = [];
  if (sub?.kind === 'face' && sub.info?.t === 'PLANE' && top) {
    subItems.push(
      { label: '✏️ 在此面畫草圖', icon: 'sketch', run: () => cmd.sketch() },
      { label: '🕳️ 在此面鑽孔', icon: 'hole', run: () => cmd.hole() },
      { label: '🔲 從此面薄殼挖空', icon: 'shell', run: () => cmd.shell() },
      null,
    );
  } else if (sub?.kind === 'edge' && sub.info?.t === 'CIRCLE' && top) {
    const sc = matchScrewForDia((sub.info.r || 0) * 2);
    if (sc) subItems.push({ label: `🔩 在此孔配入 ${sc.size} 螺絲`, icon: 'part', run: () => insertMatchedScrew(sub, sc) });
    subItems.push(
      { label: '📐 孔口倒角', icon: 'chamfer', run: () => cmd.chamfer() },
      { label: '✨ 圓角', icon: 'fillet', run: () => cmd.fillet() },
      null,
    );
  } else if (sub?.kind === 'edge' && top) {
    subItems.push(
      { label: '✨ 此邊加圓角', icon: 'fillet', run: () => cmd.fillet() },
      { label: '📐 此邊加倒角', icon: 'chamfer', run: () => cmd.chamfer() },
      null,
    );
  }
  menu(at, [
    ...subItems,
    n?.type === 'sketch' && { label: '編輯草圖', icon: 'sketch', run: () => editSketch(n.id) },
    n?.type === 'sketch' && { label: '擠出長厚', icon: 'extrude', run: () => fromSketch('extrude', n.id) },
    n?.type === 'sketch' && roots().some(r => r.type !== 'sketch') && { label: '擠出挖孔（切除）', icon: 'cut', run: () => extrudeCutSketch(n.id) },
    ['extrude', 'revolve'].includes(n?.type) && node(n.in?.[0])?.type === 'sketch' && { label: '編輯內部 2D 草圖', icon: 'sketch', run: () => editSketch(n.in[0]) },
    n?.type === 'cut' && (n.in?.length || 0) >= 2 && { label: '⇄ 對調主體與刀具', icon: 'undo', run: () => swapCutOrder(n.id) },
    n && { label: '重新命名', icon: 'text', key: 'F2', run: () => rename(n.id) },
    n && n.type !== 'sketch' && top && { label: '貼附到面或孔', icon: 'attach', run: cmd.attach }, top && ids.length > 0 && n?.type !== 'sketch' && { label: '微調位置', icon: 'move', run: () => setGz('translate') },
    top && n?.type !== 'sketch' && { label: '自動組裝', icon: 'auto', run: cmd.auto },
    top && (ids.length > 1 || n?.glue) && { label: ids.every(i => node(i).glue && node(i).glue === node(ids[0]).glue) ? '解除黏合' : '黏在一起', icon: 'glue', run: cmd.glue },
    top && n?.type !== 'sketch' && relatedOf(ids).length > 0 && { label: `一起選取相關零件（${relatedOf(ids).length}）`, icon: 'select', run: () => select([...ids, ...relatedOf(ids)].map(id => ({ id }))) },
    n && top && jointsOf(n.id).length > 0 && { label: `解除接合（${jointsOf(n.id).length}）`, icon: 'x', run: () => unjoin(n.id) },
    { label: '縮放至選取', icon: 'fit', run: () => vp.fit(ids) },
    { label: '複製一份', icon: 'copy', key: 'Ctrl+D', disabled: !top, run: duplicate },
    { label: '複製到剪貼簿', icon: 'copy', key: 'Ctrl+C', disabled: !top, run: () => adv.copy(ids, subtree) },
    n && canOff(n) && { label: n.off ? '啟用特徵' : '停用特徵', icon: 'eye', run: () => { commit(() => { if (n.off) delete node(n.id).off; else node(n.id).off = true; }); renderProps(); } },
    { label: '顯示／隱藏', icon: 'eye', key: 'H', disabled: !top, run: toggleVis },
    top && ids.some(isSolid) && { label: '輸出選取項目', icon: 'export', run: () => exportDlg(true) },
    null,
    { label: '刪除', icon: 'trash', key: 'Del', run: () => remove(ids) },
    n?.in?.length && { label: '刪除（含來源）', icon: 'trash', run: () => remove(ids, true) },
  ].filter(x => x !== false && x !== undefined && x !== 0));
}
const toggleVis = () => { const ids = selIds(); commit(() => { const v = ids.some(i => node(i).visible === false); ids.forEach(i => { node(i).visible = v; }); }); };

// ================= 圖層 =================
const LAYER_COLS = ['#ee7b30', '#2a9d9a', '#2f6fdb', '#e8b93a', '#d2453c', '#7a5cc7', '#4f9d69', '#9aa7b8'];
function renderLayers() {
  const el = $('#layers'); if (!el) return;
  if (activeLayer && !layerOf(activeLayer)) activeLayer = '';
  const ls = layers(), rs = roots();
  const countOf = id => rs.filter(n => (n.layer || '') === id).length;
  const rows = [];
  if (ls.length) {
    const defCnt = countOf('');
    rows.push(h('div', { class: 'lay' + (!activeLayer ? ' on' : ''), title: '點選設為作用中圖層（新建物件會歸入此層）', onclick: () => { activeLayer = ''; renderLayers(); } },
      h('span', { style: { width: '14px', textAlign: 'center', color: 'var(--faint)', flex: 'none' } }, '•'),
      h('span', { class: 'nm' }, '預設圖層'), defCnt > 0 && h('span', { class: 'cnt' }, `×${defCnt}`)));
  }
  for (const l of ls) {
    const cnt = countOf(l.id), vis = l.visible !== false, lk = !!l.locked;
    rows.push(h('div', { class: `lay${activeLayer === l.id ? ' on' : ''}${vis ? '' : ' off'}`, 'data-lid': l.id,
      title: '點選設為作用中圖層，雙擊改名，右鍵開啟選單',
      onclick: () => { activeLayer = l.id; renderLayers(); },
      ondblclick: () => renameLayer(l.id),
      oncontextmenu: e => { e.preventDefault(); layerMenu(l, { x: e.clientX, y: e.clientY }); } },
      h('input', { type: 'color', value: l.color || '#ee7b30', title: '圖層標記色', 'aria-label': `${l.name} 圖層顏色`, onclick: e => e.stopPropagation(), oninput: e => commit(d => { const q = d.layers.find(x => x.id === l.id); if (q) q.color = e.target.value; }, 'layc' + l.id) }),
      h('span', { class: 'nm' }, l.name),
      cnt > 0 && h('span', { class: 'cnt' }, `×${cnt}`),
      h('button', { class: 'ib lk' + (lk ? ' on' : ''), tabIndex: -1, title: lk ? '解鎖圖層' : '鎖定圖層（避免誤點）', 'aria-label': lk ? '解鎖圖層' : '鎖定圖層', onclick: e => { e.stopPropagation(); commit(d => { const q = d.layers.find(x => x.id === l.id); if (q) q.locked = !q.locked; }); } }, ic(lk ? 'lock' : 'unlock')),
      h('button', { class: 'ib eye' + (vis ? '' : ' off'), tabIndex: -1, title: '顯示／隱藏整個圖層', 'aria-label': '顯示或隱藏圖層', onclick: e => { e.stopPropagation(); commit(d => { const q = d.layers.find(x => x.id === l.id); if (q) q.visible = q.visible === false; }); } }, ic(vis ? 'eye' : 'eyeoff'))));
  }
  el.replaceChildren(...(rows.length ? rows : [h('p', { class: 'none', style: { padding: '0 6px' } }, '按 + 新增圖層，方便分類隱藏或鎖定零件。')]));
}
function addLayer() {
  const ls = layers(); let i = ls.length + 1; while (ls.some(l => l.name === '圖層 ' + i)) i++;
  const id = 'L' + Math.random().toString(36).slice(2, 7), col = LAYER_COLS[ls.length % LAYER_COLS.length];
  commit(d => { (d.layers ||= []).push({ id, name: '圖層 ' + i, color: col, visible: true, locked: false }); });
  activeLayer = id; renderLayers(); renameLayer(id);
}
function renameLayer(id) {
  const row = $(`.lay[data-lid="${id}"] .nm`), l = layerOf(id); if (!row || !l) return;
  let live = true; const stop = ok => { if (!live) return; live = false; const v = inp.value.trim(); if (ok && v && v !== l.name) commit(d => { const q = d.layers.find(x => x.id === id); if (q) q.name = v; }); renderLayers(); renderProps(); };
  const inp = h('input', { type: 'text', value: l.name, onkeydown: e => { e.stopPropagation(); if (e.key === 'Enter') stop(true); if (e.key === 'Escape') stop(false); }, onblur: () => stop(true), onclick: e => e.stopPropagation(), ondblclick: e => e.stopPropagation() });
  row.replaceWith(inp); inp.focus(); inp.select();
}
function layerMenu(l, at) {
  const mine = roots().filter(n => n.layer === l.id);
  menu(at, [
    { label: `選取此圖層物件（${mine.length}）`, icon: 'select', disabled: !mine.length, run: () => select(mine.map(n => ({ id: n.id }))) },
    { label: '只顯示此圖層（隔離）', icon: 'eye', run: () => commit(d => { (d.layers || []).forEach(q => { q.visible = q.id === l.id; }); }) },
    { label: '顯示全部圖層', icon: 'eye', run: () => commit(d => { (d.layers || []).forEach(q => { q.visible = true; }); }) },
    { label: '重新命名', icon: 'text', run: () => renameLayer(l.id) },
    null,
    { label: '刪除圖層（保留物件）', icon: 'trash', run: () => commit(d => { d.layers = (d.layers || []).filter(q => q.id !== l.id); d.nodes.forEach(n => { if (n.layer === l.id) delete n.layer; }); if (activeLayer === l.id) activeLayer = ''; }) },
  ]);
}
const layerSelect = ids => {
  const ls = layers(); if (!ls.length) return null;
  const cur = new Set(ids.map(i => node(i)?.layer || '')), val = cur.size === 1 ? [...cur][0] : '__mix';
  return fld('圖層', h('select', { 'aria-label': '所屬圖層', onchange: e => { const v = e.target.value; if (v === '__mix') return; commit(() => { ids.forEach(i => { const q = node(i); if (!q) return; if (v) q.layer = v; else delete q.layer; }); }); renderProps(); } },
    val === '__mix' && h('option', { value: '__mix', selected: true }, '（多個圖層）'),
    h('option', { value: '', selected: val === '' }, '預設圖層'),
    ...ls.map(l => h('option', { value: l.id, selected: val === l.id }, l.name))));
};

// ================= 變數 =================
function renderVars() {
  const el = $('#vars'); if (el.contains(document.activeElement) && document.activeElement.tagName === 'INPUT') { S.doc.params.forEach((p, i) => { const v = el.children[i]?.querySelector('.v'); if (v) setVal(v, p); }); return; }
  const setName = (i, inp) => { const v = inp.value.trim(), p = S.doc.params[i]; if (v === p.name) return; if (!/^[A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff]*$/.test(v) || v === 'pi' || S.doc.params.some((q, j) => j !== i && q.name === v)) { toast('變數名稱需唯一，且只能用文字、數字與底線（不可數字開頭）', 'err'); inp.value = p.name; return; } const re = new RegExp(`(?<![\\w\\u4e00-\\u9fff])${p.name}(?![\\w\\u4e00-\\u9fff])`, 'g'); commit(d => { const fix = (o, key) => { if (!o || typeof o !== 'object') return; for (const k of Object.keys(o)) { if (typeof o[k] === 'string') { if (!['text', 'name', 'type', 'id', 'part', 'blob', 'filename', 'plane', 'op', 'size', 'kind', 'axis', 'line', 'node', 't', 'edges', 'extent', 'font', 'material', 'color', 'format', 'keep', 'seal'].includes(k) && key !== 'refs' && key !== 'points_') o[k] = o[k].replace(re, v); } else fix(o[k], k); } }; d.nodes.forEach(n => { fix(n.p); fix(n.pos); fix(n.rot); fix(n.motion); n.sk?.constraints.forEach(c => { if (typeof c.value === 'string') c.value = c.value.replace(re, v); }); }); d.params.forEach(q => { if (typeof q.expr === 'string') q.expr = q.expr.replace(re, v); }); d.params[i].name = v; }); renderProps(); };
  el.replaceChildren(...S.doc.params.map((p, i) => { const v = h('span', { class: 'v' }); setVal(v, p); if (typeof p.expr === 'number' || !isNaN(+p.expr)) adv.scrub(v, () => +S.doc.params[i].expr, x => { commit(d => { d.params[i].expr = x; }, 'var' + i); const q = el.children[i]?.querySelectorAll('input')[1]; if (q) q.value = x; }); return h('div', { class: 'var' }, h('input', { type: 'text', value: p.name, 'aria-label': '變數名稱', title: p.note || '', onchange: e => setName(i, e.target) }), h('input', { type: 'text', value: p.expr, title: String(p.expr), 'aria-label': `${p.name} 的值`, oninput: e => { const t = e.target.value.trim(); if (t) commit(d => { d.params[i].expr = isNaN(+t) ? t : +t; }, 'var' + i); } }), v, ibtn('x', '刪除變數', () => commit(d => d.params.splice(i, 1)))); }));
  if (!S.doc.params.length) el.append(h('p', { class: 'none', style: { padding: '0 4px' } }, '新增變數後，可在任何數值欄輸入算式，例如 寬度/2 + 5。'));
}
function setVal(v, p) { const e = S.res.paramErrors[p.name], x = S.res.params[p.name]; v.textContent = e ? '錯誤' : x === undefined ? '' : fmt(x, 3); v.title = e || p.note || ''; v.style.color = e ? 'var(--err)' : ''; }
function addVar() { let i = 1; while (S.doc.params.some(p => p.name === '變數' + i)) i++; commit(d => d.params.push({ name: '變數' + i, expr: 10 })); renderVars(); const q = $('#vars').children[S.doc.params.length - 1]?.querySelector('input'); q?.focus(); q?.select(); }

// ================= 屬性面板 =================
let errSlot, statSlot;
function numInput(value, set, { u = '', label, id } = {}) {
  const w = h('div', { class: 'u', 'data-u': u }), sync = v => w.classList.toggle('fx', typeof v === 'string' && isNaN(+v)); sync(value);
  const put = t => { t = String(t).trim(); if (!t) return; const v = isNaN(+t) ? t : +t; sync(v); set(v); };
  w.append(h('input', { type: 'text', value: value ?? 0, id, 'aria-label': label, inputMode: 'decimal', oninput: e => put(e.target.value), onkeydown: e => { if ((e.key === 'ArrowUp' || e.key === 'ArrowDown') && !isNaN(+e.target.value)) { e.preventDefault(); const s = e.shiftKey ? 10 : e.altKey ? 0.1 : 1; e.target.value = r3(+e.target.value + (e.key === 'ArrowUp' ? s : -s)); put(e.target.value); } if (e.key === 'Enter') e.target.select(); } })); return w;
}
const fld = (label, c, id) => { const l = h('label', { for: id }, label), q = c?.classList?.contains('u') && c.querySelector('input'); if (q) adv.scrub(l, () => q.value.trim() && !isNaN(+q.value) ? +q.value : null, x => { q.value = x; q.dispatchEvent(new Event('input')); }); return h('div', { class: 'fld' }, l, c); };
const hold = (g, m, l) => grab.holdable(h('button', { class: 'btn sm' + (gz === g ? ' on' : ''), title: `${l}（${m === 'move' ? 'G' : 'R'}）`, onclick: () => cmd[m]() }, ic(m), l), m);
const secT = (...t) => h('div', { class: 'sec' }, ...t);
function renderProps() {
  const el = $('#props'), n = one(), y = el.scrollTop; errSlot = h('div'); statSlot = h('div');
  if (!S.sel.length) { $('#props-title').textContent = '專案'; el.replaceChildren(gd.featureGuideBox('project', guideCtx), secT('說明'), h('textarea', { rows: 4, placeholder: '記錄用途、材質、列印設定…', 'aria-label': '專案說明', onchange: e => commit(d => { d.desc = e.target.value; }) }, S.doc.desc || ''), secT('列印方式'), fld('模式', h('select', { id: 'doc-whole', 'aria-label': '專案列印方式', onchange: e => { commit(d => { if (e.target.value === 'whole') d.whole = true; else delete d.whole; }); renderProps(); } }, [['split', '拆件獨立排版'], ['whole', '一體原位列印（多頭一體）']].map(([a, b]) => h('option', { value: a, selected: (S.doc.whole ? 'whole' : 'split') === a }, b))), 'doc-whole'), h('p', { class: 'note' }, S.doc.whole ? '切到「列印」時整組維持組裝位置落床，輸出為單一多色物件（適合多頭印表機＋PETG 支撐）。' : '切到「列印」時各零件自動貼床獨立排版，匯出為各自獨立物件。'), statSlot); stats(); return; }
  if (!n) { const ids = selIds(), topIds = ids.filter(i => !consumed().has(i)); $('#props-title').textContent = `已選 ${S.sel.length} 項`; el.replaceChildren(...[gd.featureGuideBox('multi', guideCtx), secT('布林與群組'), h('div', { class: 'acts' }, ...['fuse', 'cut', 'common', 'group'].map(t => h('button', { class: 'btn sm', disabled: ids.length < (t === 'group' ? 1 : 2), onclick: () => cmd[t]() }, ic(t), TYPES[t].n))), h('p', { class: 'note' }, '差集會以第一個選取的實體為主體。'), ...adv.alignPanel(ids, vp), ...adv.batchPanel(ids, renderProps), topIds.length > 0 && layerSelect(topIds), secT('套用外觀'), appearance(ids), statSlot].filter(Boolean)); stats(); return; }
  $('#props-title').textContent = n.name; const t = TYPES[n.type], id = n.id, isChild = consumed().has(id), set = (k, v, key) => commit(() => { node(id).p[k] = v; }, key && id + k);
  const ghostBox = isChild && h('div', { class: 'ghost-banner' },
    h('div', {}, `👻 正在編輯內部歷史步驟（3D 半透明預覽）：改尺寸會自動更新最終成品「${node(rootOf(id))?.name || ''}」。`),
    h('div', { class: 'acts', style: { margin: '6px 0 0' } }, h('button', { class: 'btn sm pri', onclick: () => select([{ id: rootOf(id) }]) }, '選取最終成品')));
  const kids = [errSlot, ghostBox, gd.featureGuideBox(n.type, guideCtx, n.type === 'part' ? partSpec(n.p.part) : null)], rer = (k, v) => { set(k, v); renderProps(); };
  kids.push(secT(n.type === 'part' ? partSpec(n.p.part)?.name || '標準件' : t.n));
  if (canOff(n)) kids.push(h('label', { class: 'chk', title: '暫時略過這個特徵，不必刪除就能比較前後差異' }, h('input', { type: 'checkbox', checked: !n.off, onchange: e => { commit(() => { if (e.target.checked) delete node(id).off; else node(id).off = true; }); renderProps(); } }), '啟用此特徵'));
  if (n.type === 'part') { const s = partSpec(n.p.part); if (s) kids.push(s.std && h('p', { class: 'note' }, s.std), ...partFields(s, n.p, (k, v) => rer(k, v))); }
  if (n.type === 'import') kids.push(h('p', { class: 'note' }, `來源檔案：${n.p.filename}`));
  if (n.type === 'sketch') kids.push(h('div', { class: 'acts' }, h('button', { class: 'btn pri', onclick: () => editSketch(id) }, ic('sketch'), '編輯草圖')));
  for (const f of t.f) {
    if (f.w && !f.w(n.p)) continue; const v = n.p[f.k] ?? f.d, fid = 'f-' + f.k;
    if (f.t === 'num') kids.push(fld(f.l, numInput(v, x => set(f.k, x, 1), { u: f.u, id: fid }), fid));
    else if (f.t === 'text') kids.push(fld(f.l, h('input', { type: 'text', id: fid, value: v, maxlength: 200, oninput: e => set(f.k, e.target.value, 1) }), fid));
    else if (f.t === 'chk') kids.push(h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: !!v, onchange: e => set(f.k, e.target.checked) }), f.l));
    else if (f.t === 'sel') kids.push(fld(f.l, h('select', { id: fid, onchange: e => { const x = e.target.value; if (f.k === 'op') setOp(id, x); else if (n.type === 'sketch' && x === 'face') { e.target.value = v; pickPlane(id); return; } else set(f.k, x); if (f.k === 'edges' && x === 'pick' && !n.p.refs?.length) pickField(id, t.f.find(q => q.k === 'refs')); renderProps(); } }, f.o.map(([a, b]) => h('option', { value: a, selected: a === v }, b))), fid));
    else if (f.t === 'pick') { const c = f.multi ? n.p[f.k]?.length || 0 : +!!n.p[f.k], act = session?.hide === id && session.field === f.k; kids.push(fld(f.l, h('button', { class: 'btn sm' + (act ? ' on' : ''), onclick: () => act ? endSession() : pickField(id, f) }, ic('select'), act ? '完成選取' : c ? f.multi ? `已選 ${c}，修改` : '重新選取' : '點選…'))); }
    else if (f.t === 'skline') { const sk0 = node(n.in[0])?.sk, ls = sk0?.entities.filter(e => e.type === 'line') || []; kids.push(fld(f.l, h('select', { id: fid, onchange: e => set(f.k, e.target.value) }, h('option', { value: '' }, '選擇…'), ls.map((e, i) => h('option', { value: e.id, selected: e.id === v }, `線段 ${i + 1}${e.aux ? '（輔助線）' : ''}`))), fid)); }
    else if (f.t === 'points') { const ps = n.p.points || []; kids.push(h('div', { class: 'note', style: { margin: '8px 0 4px' } }, '孔位（相對於面中心，單位 mm）'), ...ps.map((q, i) => h('div', { style: { display: 'grid', gridTemplateColumns: '1fr 1fr 26px', gap: '4px', marginBottom: '4px' } }, numInput(q[0], x => commit(() => { node(id).p.points[i][0] = x; }, id + 'px' + i), { label: `孔 ${i + 1} X` }), numInput(q[1], x => commit(() => { node(id).p.points[i][1] = x; }, id + 'py' + i), { label: `孔 ${i + 1} Y` }), ibtn('x', '刪除孔位', () => { commit(() => { node(id).p.points.splice(i, 1); }); renderProps(); }))), h('div', { class: 'acts' }, h('button', { class: 'btn sm', onclick: () => { commit(() => { const a = node(id).p.points ||= []; a.push(a.length ? [...a.at(-1)] : [0, 0]); }); renderProps(); } }, ic('plus'), '新增孔位'), n.p.ref && h('button', { class: 'btn sm', onclick: () => pickHoles(id) }, ic('select'), '在面上點選'))); }
  }
  if (['extrude', 'revolve'].includes(n.type) && (n.p.op || 'new') !== 'new') { const cur = n.in[1], opts = roots().filter(r => r.type !== 'sketch' && r.id !== rootOf(id) && !dependsOn(r.id, id)); kids.push(fld('目標實體', h('select', { onchange: e => commit(() => { node(id).in[1] = e.target.value; }) }, [node(cur), ...opts].filter(Boolean).map(q => h('option', { value: q.id, selected: q.id === cur }, q.name))))); }
  if (n.in?.length) { kids.push(secT(n.type === 'cut' ? '主體與刀具' : '來源', n.type === 'cut' && n.in.length >= 2 && h('button', { class: 'lnk', style: { float: 'right', fontWeight: 500 }, onclick: () => swapCutOrder(id) }, '⇄ 對調主體與刀具')), h('div', { class: 'lst' }, n.in.map((i, k) => { const q = node(i); return h('div', {}, h('span', {}, (n.type === 'cut' && !k ? '主體：' : '') + (q?.name ?? '（已刪除）')), q?.type === 'sketch' && ibtn('sketch', '編輯草圖', () => editSketch(i)), n.in.length > 1 && k > 0 && ['cut', 'fuse', 'common', 'group', 'loft', 'sweep'].includes(n.type) && ibtn('undo', '上移', () => { commit(() => { const a = node(id).in; [a[k - 1], a[k]] = [a[k], a[k - 1]]; }); renderProps(); }), ibtn('chev', '選取此來源', () => { expandTo(i); select([{ id: i }]); })); }))); }
  if (!t.noPlace) { const tri = (k, u, lab) => h('div', { class: 'tri' }, [0, 1, 2].map(i => { const w = numInput(n[k]?.[i] ?? 0, x => commit(() => { const a = node(id)[k] ||= [0, 0, 0]; a[i] = x; }, id + k + i), { label: `${lab} ${'XYZ'[i]}` }); w.className += ' ax'; w.dataset.a = 'XYZ'[i]; w.classList.remove('u'); return w; }));
    const turn90 = k => { if (!isChild) adjust.turn(k, 90); else { commit(() => { const a = node(id).rot ||= [0, 0, 0]; a[k] = adv.shift(a[k], 90); }); renderProps(); } };
    const dropZ0 = () => { const b = vp.box([id]); if (b.isEmpty()) return; commit(() => { const a = node(id).pos ||= [0, 0, 0]; a[2] = adv.shift(a[2], -b.min.z); }); renderProps(); toast('已貼齊地面 Z = 0', 'ok'); };
    kids.push(secT('位置'), h('div', { class: 'note', style: { margin: '0 0 4px' } }, '移動 mm'), tri('pos', 'mm', '位置'), h('div', { class: 'note', style: { margin: '8px 0 4px' } }, '旋轉角度'), tri('rot', '°', '旋轉'), h('div', { class: 'acts' }, !isChild ? hold('translate', 'move', '拖移') : h('button', { class: 'btn sm', onclick: () => cmd.move() }, ic('move'), '拖移'), !isChild ? hold('rotate', 'rotate', '旋轉') : h('button', { class: 'btn sm', onclick: () => cmd.rotate() }, ic('rotate'), '旋轉'), !isChild && h('button', { class: 'btn sm', onclick: () => cmd.attach() }, ic('attach'), '貼附'), h('button', { class: 'btn sm', onclick: () => { commit(() => { node(id).pos = [0, 0, 0]; node(id).rot = [0, 0, 0]; }); renderProps(); } }, '歸零')), h('div', { class: 'acts', style: { marginTop: '4px' } }, h('button', { class: 'btn sm', title: '繞 X 軸翻轉 90°', onclick: () => turn90(0) }, '↻ X+90°'), h('button', { class: 'btn sm', title: '繞 Y 軸翻轉 90°', onclick: () => turn90(1) }, '↻ Y+90°'), h('button', { class: 'btn sm', title: '繞 Z 軸旋轉 90°', onclick: () => turn90(2) }, '↻ Z+90°'), !isChild && h('button', { class: 'btn sm', title: '底部貼齊 Z = 0 地面', onclick: dropZ0 }, '⬇️ 貼地')), secT('外觀與材質'), appearance([id]));
    if (!isChild) kids.push(layerSelect([id]), ...adv.alignPanel([id], vp));
    if (!isChild) kids.push(secT('製作'), ...makeFields(n), secT('運動'), ...motionFields(n)); }
  kids.push(statSlot); el.replaceChildren(...kids.filter(Boolean)); el.scrollTop = y; stats();
}
function makeFields(n) {
  const id = n.id, put = (k, v) => { commit(() => { if (v) node(id)[k] = v; else delete node(id)[k]; }); renderProps(); }, us = [...new Set((S.res.nodes[id]?.parts || []).map(p => p.u))], buy = us.length > 0 && us.every(u => S.res.asm?.[u]?.buy);
  const s = (k, l, o) => fld(l, h('select', { id: 'mk-' + k, onchange: e => put(k, e.target.value) }, o.map(([a, b]) => h('option', { value: a, selected: a === (n[k] || '') }, b))), 'mk-' + k);
  return [s('make', '來源', [['', `自動（${buy ? '外購' : '列印'}）`], ['print', '3D 列印'], ['buy', '外購']]), (n.make || (buy ? 'buy' : 'print')) === 'print' && s('lay', '列印擺放', [['', '自動'], ['keep', '維持組裝方向'], ['flip', '上下翻轉'], ['x+', '+X 面朝下'], ['x-', '-X 面朝下'], ['y+', '+Y 面朝下'], ['y-', '-Y 面朝下'], ['whole', '整組原位列印（關節玩具）']])].filter(Boolean);
}
function pickMotionPivot(id) {
  const n = node(id); if (!n || !n.motion) return;
  startSession({
    kind: 'any',
    hint: `【抓取「${n.name}」運動軸心】請點選模型上的圓孔邊緣、圓柱面或轉軸中心位置`,
    radar: hit => ({ ok: true, text: `✓ 點擊抓取「${describe(hit)}」的中心設為旋轉軸心` }),
    onPick: hit => {
      const inf = infoOf(hit);
      const c = inf.c ? new T.Vector3(...inf.c).applyMatrix4(hit.item.m) : hit.point.clone();
      let newAx = null;
      if (inf.d && ['CIRCLE', 'CYLINDER', 'CONE', 'TORUS'].includes(inf.t)) {
        const d = new T.Vector3(...inf.d).transformDirection(hit.item.m).normalize();
        const k = [0, 1, 2].find(i => Math.abs(d.getComponent(i)) > 0.92);
        if (k !== undefined) newAx = 'xyz'[k];
      }
      endSession(true);
      commit(() => {
        const q = node(id); if (!q?.motion) return;
        q.motion.cx = r3(c.x); q.motion.cy = r3(c.y); q.motion.cz = r3(c.z);
        if (newAx) q.motion.axis = newAx;
      });
      select([{ id }]);
      renderProps();
      d3?.refresh();
      toast(`已將軸心設為 (${r3(c.x)}, ${r3(c.y)}, ${r3(c.z)})${newAx ? `，軸向自動對齊 ${newAx.toUpperCase()} 軸` : ''}`, 'ok');
    },
  });
  vp.pick = {};
}
function motionFields(n) {
  const id = n.id, m = n.motion || {}, K = m.kind || '', put = (k, v, key) => commit(() => { node(id).motion[k] = v; }, key && id + 'mo' + k);
  const nf = (k, l, u = '') => fld(l, numInput(m[k] ?? 0, v => put(k, v, 1), { u, id: 'mo-' + k }), 'mo-' + k);
  const setKind = k => { commit(() => { const q = node(id); if (!k) { delete q.motion; return; } const at = k === 'planet' ? [0, 0, 0] : q.pos || [0, 0, 0]; q.motion = { axis: 'z', cx: at[0], cy: at[1], cz: at[2], ratio: 1, ...(k === 'planet' && { spin: 1 }), ...(k === 'slide' && { stroke: 20 }), ...(k === 'swing' && { angle: 30 }), ...(k === 'path' && { let: '', x: '0', y: '0', z: '0', a: '0', turns: 1 }), ...q.motion, kind: k }; }); renderProps(); d3?.refresh(); };
  const out = [fld('方式', h('select', { id: 'mo-kind', onchange: e => setKind(e.target.value) }, [['', '固定不動'], ['rotate', '旋轉'], ['planet', '公轉＋自轉（行星輪）'], ['slide', '往復滑動'], ['swing', '來回擺動'], ['path', '公式運動（連桿、間歇）']].map(([a, b]) => h('option', { value: a, selected: a === K }, b))), 'mo-kind')];
  if (!K) return out;
  out.push(fld('軸向', h('select', { id: 'mo-axis', onchange: e => { put('axis', e.target.value); d3?.refresh(); } }, ['x', 'y', 'z'].map(a => h('option', { value: a, selected: a === (m.axis || 'z') }, a.toUpperCase() + ' 軸'))), 'mo-axis'));
  if (K === 'slide') out.push(nf('stroke', '行程', 'mm'), nf('ratio', '每圈往復', '次'), nf('phase', '起始相位', '圈'));
  else out.push(
    h('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', margin: '0 0 4px' } },
      h('span', { class: 'note', style: { margin: 0 } }, '軸心 mm'),
      h('button', { class: 'btn sm', title: '直接在 3D 模型上點選圓孔或轉軸來自動帶入軸心座標與軸向', onclick: () => pickMotionPivot(id) }, '🎯 點孔／軸抓軸心')),
    h('div', { class: 'tri', style: { marginBottom: '8px' } }, ['cx', 'cy', 'cz'].map((k, i) => { const w = numInput(m[k] ?? 0, v => { put(k, v, 1); d3?.refresh(); }, { label: '軸心 ' + 'XYZ'[i] }); w.className += ' ax'; w.dataset.a = 'XYZ'[i]; w.classList.remove('u'); return w; })), K === 'path' && h('div', {}, ...[['let', '中間變數', 1], ['x', '位置 X'], ['y', '位置 Y'], ['z', '位置 Z'], ['a', '轉角 °']].map(([k, l, big]) => fld(l, h(big ? 'textarea' : 'input', { id: 'mo-' + k, value: m[k] ?? '', spellcheck: false, ...(big && { rows: 3, placeholder: '例如 r=20; sx=r*cos(q)' }), onchange: e => put(k, e.target.value) }, big && (m[k] ?? '')), 'mo-' + k)), nf('turns', '幾圈重複', '圈')), K === 'swing' && nf('angle', '擺動角', '°'), K !== 'path' && nf('ratio', K === 'planet' ? '公轉比' : K === 'swing' ? '每圈擺動' : '轉速比', K === 'swing' ? '次' : '圈'), K === 'swing' && nf('phase', '起始相位', '圈'), K === 'planet' && nf('spin', '自轉比', '圈'));
  out.push(h('p', { class: 'note' }, K === 'path' ? 't 是主動件圈數，q 是主動件角度（360*t）。填各時刻的位置與轉角，畫面上的位置就是 t=0。' : '以主動件轉 1 圈為準，負數為反向。齒輪對可填 -主動齒數/從動齒數。'), h('div', { class: 'acts' }, h('button', { class: 'btn sm', onclick: () => mo.toggle() }, ic('play'), '播放／暫停'), h('button', { class: 'btn sm', onclick: () => wiz.motionWizard(wizCtx) }, ic('spark'), '運動精靈')));
  return out.filter(Boolean);
}
function appearance(ids) {
  const n = node(ids[0]), put = (k, v) => { commit(() => ids.forEach(i => { const q = node(i); if (v) q[k] = v; else delete q[k]; }), k === 'color' && 'col'); renderProps(); };
  return h('div', {}, fld('材質', h('select', { onchange: e => put('material', e.target.value) }, Object.entries(MATERIALS).map(([k, m]) => h('option', { value: k, selected: k === (n.material || '') }, m.n)))), fld('顏色', h('div', { class: 'sws' }, SWATCHES.map(c => h('button', { style: { background: c }, class: n.color === c ? 'on' : '', title: c, 'aria-label': `顏色 ${c}`, onclick: () => put('color', c) })), h('input', { type: 'color', value: n.color || '#9aa7b8', title: '自訂顏色', 'aria-label': '自訂顏色', onchange: e => put('color', e.target.value) }))), n.color && ['part', 'group'].includes(n.type) && h('div', { class: 'acts' }, h('button', { class: 'btn sm', onclick: () => put('color', null) }, '還原預設顏色')));
}
function setOp(id, op) {
  const n = node(id); let tgt = n.in[1]; if (op !== 'new' && !tgt) { const s = node(n.in[0]), ref = s?.p.plane === 'face' && s.p.ref?.node, c = roots().filter(r => r.type !== 'sketch' && r.id !== rootOf(id) && !dependsOn(r.id, id)); tgt = (ref && c.find(r => dependsOn(r.id, ref))?.id) || c.at(-1)?.id; if (!tgt) { toast('沒有可作為目標的其他實體', 'err'); renderProps(); return; } }
  commit(() => { n.p.op = op; if (op === 'new') n.in = n.in.slice(0, 1); else n.in = [n.in[0], tgt]; if (node(n.in[0])?.p.plane === 'face' && n.type === 'extrude') n.p.reverse = op === 'cut' || op === 'intersect'; });
}
function pickPlane(id) { startSession({ kind: 'face', hint: '點選新的草圖平面', onPick: async hit => { if (infoOf(hit).t !== 'PLANE') return toast('請選擇平面'); if (dependsOn(hit.item.id, id)) return toast('不能使用由此草圖產生的面', 'err'); try { const r = await makeRef(hit); endSession(true); commit(() => { Object.assign(node(id).p, { plane: 'face', ref: r }); }); renderProps(); } catch (e) { toast(e.message, 'err'); } } }); }
async function pickHoles(id) {
  const n = node(id), base = n.in[0]; let m; try { m = (await apiJson('match', { doc: doc4(), id: base, kind: 'face', refs: [n.p.ref] }))[0]; } catch { /* 忽略 */ } if (!m) return toast('找不到鑽孔面，請重新選取', 'err');
  startSession({ kind: 'face', multi: true, show: [base], hide: id, only: base, hint: '在標示的面上點擊放置孔位', marks: [{ ...m, id: base }], onPick: hit => { if (hit.i !== m.i || hit.item.k !== m.k) return toast('請點擊標示的面'); commit(() => { (node(id).p.points ||= []).push(localPoint(hit, node(id).p.ref)); }); session.dots = (session.dots || []).concat([vp.line(hit.point.toArray(), hit.point.clone().add(new T.Vector3(0, 0, vp.pxSize() * 14)).toArray())]); vp.annotate(session.dots); }, done: () => vp.annotate([]) }); session.marks = [{ ...m, id: base }]; mark();
}
function refreshStates() {
  renderTree(); renderLayers(); renderVars();
  const n = one(), e = n && (S.res.nodes[n.id]?.error || S.res.nodes[n.id]?.motionError);
  errSlot?.replaceChildren(...(e ? [h('div', { class: 'errbox' }, h('div', {}, e), h('div', { style: { marginTop: '5px', fontSize: '11.5px', opacity: 0.9 } }, gd.diagnoseError(e, n?.type)))] : []));
}
async function stats() {
  const ids = S.sel.length ? selIds() : null, its = vp.items.filter(x => x.mesh && (!ids || ids.includes(x.id))), errs = Object.values(S.res.nodes).filter(r => r.error).length;
  const vol = its.reduce((a, x) => a + x.d.volume, 0), area = its.reduce((a, x) => a + x.d.area, 0), mass = its.reduce((a, x) => a + x.d.volume / 1000 * (MATERIALS[x.mat || ''] || MATERIALS['']).rho, 0), sized = its.some(x => x.mat);
  const b = vp.box(ids), s = b.isEmpty() ? null : b.getSize(new T.Vector3()), sub = S.sel.length === 1 && S.sel[0].sub, box = s && `${fmt(s.x)} × ${fmt(s.y)} × ${fmt(s.z)} mm`;
  $('#st-info').replaceChildren(...(errs ? [h('span', { class: 'err' }, `${errs} 個特徵有錯誤`), '　'] : []), s ? `尺寸 ${box}　體積 ${fmt(vol / 1000)} cm³　重建 ${S.res.ms ?? 0} ms` : ''); $('#st-main').textContent = idle(); if (!statSlot) return;
  const dl = (...r) => h('dl', { class: 'stat', style: { margin: 0 } }, r.filter(Boolean).flatMap(([a, c]) => [h('dt', {}, a), h('dd', {}, c)]));
  statSlot.replaceChildren(...[sub && secT('選取的' + (sub.kind === 'face' ? '面' : '邊')), sub && dl(['類型', NAMES[sub.info.t] || '自由曲面'], [sub.kind === 'face' ? '面積' : '長度', fmt(sub.info.s, 3) + (sub.kind === 'face' ? ' mm²' : ' mm')], sub.info.r && ['直徑', fmt(sub.info.r * 2, 3) + ' mm']), s && its.length > 0 && secT(ids ? '物理性質' : '整體'), s && its.length > 0 && dl(['尺寸', box], ['體積', fmt(vol / 1000, 3) + ' cm³'], ['表面積', fmt(area / 100, 2) + ' cm²'], sized && ['質量', fmt(mass, 1) + ' g'], !ids && ['實體數', String(roots().filter(n => n.type !== 'sketch').length)])].filter(Boolean));
}
on('select', () => { if (S.sel.length) lastSel = [...new Set(selIds().map(rootOf))]; if (session) endSession(true); expandSel(); renderTree(); renderProps(); syncTools(); const need = selIds().some(i => consumed().has(i)) || vp.items.some(i => i.ghost); need ? rebuild(0) : (mark(), updateGizmo(), d3?.refresh(), refreshCoach()); });
const expandSel = () => { for (const i of selIds()) expandTo(i); };
on('change', () => { $('#doc-name').value = S.doc.name; $('#dirty').classList.toggle('on', S.dirty); document.title = `${S.doc.name}${S.dirty ? ' *' : ''} - EasyCAD`; renderTree(); renderLayers(); renderVars(); if (!$('#props').contains(document.activeElement) || !['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName)) renderProps(); syncTools(); });

// ================= 檔案 =================
const guard = async () => !S.dirty || !S.doc.nodes.length || await ask({ title: '放棄未儲存的變更？', text: `「${S.doc.name}」有尚未儲存的變更。`, ok: '放棄變更', danger: true });
async function newDoc() { if (await guard()) load({ name: '未命名零件' }); }
async function save(as) {
  if (sk.active) return; let name = S.file, over = true; if (!name || as === true) { name = await ask({ title: '儲存專案', value: S.doc.name, ok: '儲存' }); if (!name) return; name = name.replace(/[\\/:*?"<>|]/g, '_'); over = false; }
  if (S.doc.name !== name && !S.file) S.doc.name = name; const body = { ...S.doc, name: as === true ? name : S.doc.name, thumb: S.doc.nodes.length ? vp.shot() : null }, put = o => apiJson(`projects/${encodeURIComponent(name)}?overwrite=${o}`, body, 'PUT');
  try { let r; try { r = await put(over); } catch (e) { if (e.status !== 409) throw e; if (!await ask({ title: '覆寫現有專案？', text: `已有名為「${name}」的專案。`, ok: '覆寫', danger: true })) return; r = await put(true); } S.file = r.name; S.doc.name = body.name; S.dirty = false; $('#dirty').classList.remove('on'); $('#doc-name').value = S.doc.name; document.title = `${S.doc.name} - EasyCAD`; toast('已儲存', 'ok'); api('autosave', { dirty: false }, 'PUT').catch(() => {}); } catch (e) { toast(e.message, 'err'); }
}
async function openProject(name, example, cat) { try { const d = await apiJson(`projects/${encodeURIComponent(name)}?example=${!!example}`); load(d, example ? null : name); api('usage', { name, example: !!example, cat }).catch(() => {}); return true; } catch (e) { toast(e.message, 'err'); } }
const GEN = '未列入範例的新生成', genUrl = (n, x = '') => `ai/generated/${encodeURIComponent(n)}${x}`;
async function openGen(name) {
  try { const d = await apiJson(`projects/${encodeURIComponent(name)}?gen=true`), w = d.ai?.warnings || []; if (!d.thumb) aiThumb(name).catch(() => {}); delete d.ai; load(d); if (w.length) aiWarn(w); } catch (e) { toast(e.message, 'err'); }
}
// 替 AI 生成的模型補縮圖：不必開啟，也不影響目前編輯中的模型；同一個只算一次
const thumbing = new Map();
function aiThumb(name, example = false) {
  const k = `${example}/${name}`; if (thumbing.has(k)) return thumbing.get(k);
  const p = (async () => {
    const d = await apiJson(`projects/${encodeURIComponent(name)}?${example ? 'example' : 'gen'}=true`); if (d.thumb) return d.thumb;
    const used = new Set(d.nodes.flatMap(n => n.in || [])), off = new Set((d.layers || []).filter(l => l.visible === false).map(l => l.id));
    const top = d.nodes.filter(n => !used.has(n.id) && n.type !== 'sketch' && n.visible !== false && !off.has(n.layer));
    const r = await apiJson('rebuild', { doc: { params: d.params, nodes: d.nodes }, show: top.map(n => n.id) });
    const thumb = await vp.shotOf(top.flatMap(n => (r.nodes[n.id]?.parts || []).map(q => ({ h: q.h, m: mat4(q.m), color: q.c, mat: n.material }))));
    await api(genUrl(name, `/thumb?example=${example}`), { thumb }, 'PUT'); return thumb;
  })().finally(() => thumbing.delete(k));
  thumbing.set(k, p); return p;
}
const keepGen = async name => { await aiThumb(name).catch(() => {}); const r = await apiJson(genUrl(name, '/keep'), {}); toast(`已列入範例「${r.saved}」`, 'ok'); return r.saved; };
const ago = t => { const s = Date.now() / 1000 - t; return s < 3600 ? `${Math.max(1, Math.round(s / 60))} 分鐘前` : s < 86400 ? `${Math.round(s / 3600)} 小時前` : new Date(t * 1000).toLocaleDateString('zh-TW'); };
async function startDlg(first = null) {
  let d, au = {}; try { [d, au] = await Promise.all([apiJson('projects'), apiJson('autosave').catch(() => ({}))]); } catch (e) { toast(e.message, 'err'); return; }
  const go = async f => { if (!await guard()) return; m.close(); f(); }, rec = h('div', { class: 'recent' }), restore = au.dirty && au.doc?.nodes?.length && !S.doc.nodes.length;
  const draw = () => rec.replaceChildren(...(d.projects.length ? d.projects.map(p => h('div', { class: 'rc' }, h('button', { onclick: () => go(() => openProject(p.name)) }, p.thumb ? h('img', { src: p.thumb, alt: '' }) : h('span', { class: 'ph' }), h('span', { style: { minWidth: 0 } }, h('b', {}, p.name), h('small', {}, `${ago(p.mtime)}，${p.count} 個特徵`))), ibtn('undo', `${p.name} 的版本紀錄`, () => adv.history(p.name, go)), ibtn('trash', `刪除 ${p.name}`, async () => { if (await ask({ title: '刪除專案？', text: `「${p.name}」會移到專案資料夾的 .trash。`, ok: '刪除', danger: true })) { await api('projects/' + encodeURIComponent(p.name), undefined, 'DELETE'); d.projects = d.projects.filter(q => q !== p); draw(); } }))) : [h('p', { class: 'none', style: { padding: 0 } }, '還沒有儲存的專案。')])); draw();
  const us = d.usage, recent = us.recent.map(q => ({ q, e: (q.example ? d.examples : d.projects).find(e => e.name === q.name) })).filter(q => q.e).slice(0, 6);
  const ex = d.examples, order = [...new Set([...ex.filter(e => parseInt(e.name) > 100), ...ex].map(e => e.cat || '其他'))], latest = [...ex].sort((a, b) => (b.mtime || 0) - (a.mtime || 0)).slice(0, 24), of = c => c === '全部' ? ex : c === '最新' ? latest : ex.filter(e => (e.cat || '其他') === c);
  const nav = h('nav', { class: 'cats' }), main = h('div', { class: 'main' }), find = h('input', { type: 'text', placeholder: '搜尋範例', 'aria-label': '搜尋範例', oninput: () => show(find.value.trim() ? '全部' : cat) });
  const img = e => h('span', { class: 'im' }, e?.thumb && h('img', { src: e.thumb, alt: '', loading: 'lazy' }));
  const cards = l => h('div', { class: 'exs' }, l.map(e => h('button', { class: 'ex', onclick: () => go(() => openProject(e.name, true, cat === '全部' || cat === '最新' ? e.cat : null)) }, img(e), h('div', {}, h('b', {}, e.title), h('p', {}, e.desc.split('\n')[0])))));
  const gens = () => h('div', { class: 'exs' }, d.generated.map(e => h('div', { class: 'gx' }, h('button', { class: 'ex', onclick: () => go(() => openGen(e.name)) }, h('span', { class: 'im', 'data-gen': e.name }, e.thumb ? h('img', { src: e.thumb, alt: '' }) : h('small', {}, '正在產生圖片…')), h('div', {}, h('b', {}, e.title), h('p', {}, `${AI_WHO[e.ai?.by] || 'AI'}・${e.cat}・${e.count} 個特徵・${ago(e.mtime)}${e.ai?.warnings?.length ? `・⚠ ${e.ai.warnings.length} 項提醒` : ''}`))),
    h('div', { class: 'acts' }, h('button', { class: 'btn sm', onclick: async () => { try { await keepGen(e.name); Object.assign(d, await apiJson('projects')); m.close(); startDlg(GEN); } catch (x) { toast(x.message, 'err'); } } }, '列入範例'), ibtn('trash', `刪除 ${e.title}`, async () => { if (await ask({ title: '刪除這個模型？', text: `「${e.title}」會移到專案資料夾的 .trash。`, ok: '刪除', danger: true })) { try { await api(genUrl(e.name), undefined, 'DELETE'); d.generated = d.generated.filter(q => q !== e); show(GEN); } catch (x) { toast(x.message, 'err'); } } })))));
  let cat = null, filled = false;
  const fill = async () => { // 沒有縮圖的逐一補上，視窗關閉就停
    if (filled) return; filled = true;
    for (const e of d.generated.filter(q => !q.thumb)) {
      if (!main.isConnected) return; if (!d.generated.includes(e)) continue;
      try { e.thumb = await aiThumb(e.name); } catch { /* 顯示無法產生 */ }
      main.querySelector(`[data-gen="${CSS.escape(e.name)}"]`)?.replaceChildren(e.thumb ? h('img', { src: e.thumb, alt: '' }) : h('small', {}, '無法產生圖片'));
    }
  };
  const pick = c => { find.value = ''; show(c); if (order.includes(c)) { us.cats[c] = (us.cats[c] || 0) + 1; api('usage', { cat: c }).catch(() => {}); } };
  const tile = o => h('button', { class: 'tile', onclick: () => pick(o) }, o === '全部' ? h('span', { class: 'im mix' }, order.slice(0, 4).map(q => h('img', { src: of(q)[0].thumb || '', alt: '' }))) : img(of(o)[0]), h('div', {}, h('b', {}, o), h('small', {}, `${of(o).length} 個`)));
  const often = () => order.filter(o => us.cats[o] > 1).sort((a, b) => us.cats[b] - us.cats[a]).slice(0, 4);
  const show = c => {
    cat = c; const t = find.value.trim().toLowerCase(), l = c && c !== '我的專案' && c !== GEN ? of(c).filter(e => !t || `${e.title} ${e.desc} ${e.cat}`.toLowerCase().includes(t)) : [];
    nav.replaceChildren(...[['我的專案', '我的專案', d.projects.length], [null, '選擇類別'], ['最新', '最新', latest.length], ['全部', '全部', ex.length], [GEN, GEN, d.generated.length], ...order.map(o => [o, o, of(o).length])].map(([k, n, q]) => h('button', { class: k === c ? 'on' : '', 'aria-current': k === c, onclick: () => pick(k) }, n, q != null && h('span', {}, q))));
    const fav = often();
    main.replaceChildren(...(c === null ? [...(recent.length ? [h('div', { class: 'sec' }, '最近使用', h('button', { class: 'lnk', onclick: () => { api('usage', { clear: true }).catch(() => {}); recent.length = 0; us.cats = {}; show(null); } }, '清除紀錄')), h('div', { class: 'recent last' }, recent.map(({ q, e }) => h('div', { class: 'rc' }, h('button', { onclick: () => go(() => openProject(e.name, q.example, q.example ? e.cat : null)) }, e.thumb ? h('img', { src: e.thumb, alt: '' }) : h('span', { class: 'ph' }), h('span', { style: { minWidth: 0 } }, h('b', {}, e.title), h('small', {}, q.example ? e.cat : '我的專案'))))))] : []), ...(fav.length ? [secT('常用類別'), h('div', { class: 'favs' }, fav.map(o => h('button', { class: 'btn', onclick: () => pick(o) }, o, h('small', {}, `開啟 ${us.cats[o]} 次`))))] : []), secT('選擇範例類別'), h('div', { class: 'tiles' }, ['最新', '全部', ...order].map(tile)), secT('我的專案'), rec]
      : c === GEN ? [secT(GEN), h('p', { class: 'note' }, 'AI 生成的模型會自動存在這裡。喜歡的按「列入範例」，就會編號並放進所屬類別。'), d.generated.length ? gens() : h('p', { class: 'none', style: { padding: 0 } }, '目前沒有。')]
      : c === '我的專案' ? [secT('我的專案'), rec] : [secT(t ? `搜尋「${find.value.trim()}」：${l.length} 個` : c), l.length ? cards(l) : h('p', { class: 'none', style: { padding: 0 } }, '找不到符合的範例。')])); main.scrollTop = 0; if (c === GEN) setTimeout(fill);
  }; show(typeof first === 'string' && !(first === '我的專案' && !d.projects.length) ? first : null); // 還沒有專案就從選類別開始
  const m = modal({ title: 'EasyCAD', cls: 'start', head: h('div', { class: 'search' }, ic('search'), find), body: h('div', { class: 'cols' }, nav, h('div', { class: 'side' }, restore && h('div', { class: 'toast', style: { boxShadow: 'none', maxWidth: 'none' } }, h('span', { style: { flex: 1 } }, `上次關閉時「${au.doc.name}」尚未儲存。`), h('button', { class: 'btn sm pri', onclick: () => { m.close(); load(au.doc, au.file, true); } }, '還原')), h('div', { class: 'acts' }, h('button', { class: 'btn pri', autofocus: true, onclick: () => go(() => load({ name: '未命名零件' })) }, ic('new'), '空白零件'), h('button', { class: 'btn', onclick: () => go(() => { load({ name: '未命名零件' }); setTimeout(() => wiz.openWizardHub(wizCtx), 80); }) }, ic('spark'), '精靈建立…'), h('button', { class: 'btn', onclick: () => $('#file-open').click() }, ic('open'), '開啟檔案…'), h('button', { class: 'btn', onclick: () => { m.close(); setTimeout(() => gd.startTour(guideCtx), 120); } }, ic('help'), '新手導覽')), main)) }); startDlg.m = m;
}
async function openFile(f) { if (!await guard()) return; try { const d = await apiJson('unpack', JSON.parse(await f.text())); startDlg.m?.close(); load(d, null, true); } catch (e) { toast(e instanceof SyntaxError ? '這不是有效的 EasyCAD 專案檔' : e.message, 'err'); } }
async function importFile(f) { if (/\.ecad$/i.test(f.name)) return openFile(f); $('#busy').hidden = false; const b = new FormData(); b.append('file', f); try { const r = await fetch('api/import', { method: 'POST', body: b }), j = await r.json(); if (!r.ok) throw new Error(j.error || '匯入失敗'); const first = !S.doc.nodes.length; add('import', { name: f.name.replace(/\.[^.]+$/, ''), p: j }); if (first) S.fit = true; toast(`已匯入 ${f.name}`, 'ok'); } catch (e) { toast(e.message, 'err'); } $('#busy').hidden = true; }
function download(blob, name) { const a = h('a', { href: URL.createObjectURL(blob), download: name }); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); }
const FMT = [['3mf', '3MF', 'Bambu Studio 專案或標準 3MF'], ['blend', 'Blender .blend', '含材質、燈光、攝影機與動畫'], ['step', 'STEP', '精確曲面，供其他 CAD 使用'], ['stl', 'STL', '通用列印網格'], ['glb', 'glTF .glb', '網頁與 AR 展示'], ['obj', 'OBJ', '通用網格交換']];
const PRINTF = ['3mf', 'stl', 'obj']; let ex = { f: '3mf', q: 'fine' };
// Bambu Studio 專案：P3C、CMYKW 混色、膚色、PETG 支撐面
const p3c = { nozzle: '0.2', skin: '', support: true, ok: false, colors: [] };
try { const q = JSON.parse(localStorage.getItem('p3c')) || {}; for (const k of ['nozzle', 'skin', 'support']) if (typeof q[k] === typeof p3c[k]) p3c[k] = q[k]; } catch { /* 使用預設值 */ }
const p3cSave = () => { try { localStorage.setItem('p3c', JSON.stringify({ nozzle: p3c.nozzle, skin: p3c.skin, support: p3c.support })); } catch { /* 僅本次有效 */ } };
const p3cReady = fetch('api/info').then(r => r.json()).then(i => { p3c.ok = i.studio; p3c.colors = i.filaments; if (!/^#[0-9a-f]{6}$/i.test(p3c.skin)) p3c.skin = i.skin; }).catch(() => {});
const p3cOn = () => p3c.ok && p3c.nozzle !== 'std';
function p3cBox(redraw) {
  const set = (k, v) => { p3c[k] = v; p3cSave(); }, pr = h('select', { id: 'ex-p', onchange: e => { set('nozzle', e.target.value); redraw(); } }, [['0.2', 'Bambu Lab P3C，0.2 mm 噴嘴'], ['0.4', 'Bambu Lab P3C，0.4 mm 噴嘴'], ['std', '標準 3MF（其他機種）']].map(([a, b]) => h('option', { value: a, selected: a === p3c.nozzle }, b)));
  if (!p3c.ok) return [h('p', { class: 'note' }, '這台電腦沒有 Bambu Studio 的 P3C 設定，將輸出標準 3MF。安裝或更新 Bambu Studio 後重新開啟即可。')];
  if (!p3cOn()) return [fld('印表機', pr, 'ex-p')];
  const skin = h('input', { type: 'color', value: p3c.skin, 'aria-label': '膚色耗材的顏色', title: '點選改成手邊膚色耗材的顏色', onchange: e => set('skin', e.target.value.toUpperCase()) });
  const chip = (n, c, t) => h('li', { title: t }, typeof c === 'string' ? h('i', { style: { background: c } }) : c, h('b', {}, n), h('span', {}, t));
  return [fld('印表機', pr, 'ex-p'), fld('支撐', h('label', { class: 'chk' }, h('input', { type: 'checkbox', id: 'ex-s', checked: p3c.support, onchange: e => set('support', e.target.checked) }), ' 開啟，支撐面使用第 7 卷'), 'ex-s'),
    h('ol', { class: 'spools' }, ['青', '洋紅', '黃', '黑', '白'].map((t, i) => chip(i + 1, p3c.colors[i], t)), chip(6, skin, '膚色'), chip(7, '#FFFFFF', 'PETG 白')),
    h('p', { class: 'note' }, '零件顏色由 1～5 卷自動混色，沖刷使用省料模式。請依上列順序裝料。')];
}
function exportDlg(onlySel) {
  if (!roots().some(n => n.type !== 'sketch')) { toast('目前沒有可輸出的實體'); return; } const ids = selIds().filter(i => isSolid(i) && !consumed().has(i)); let scope = onlySel && ids.length ? 'sel' : 'all', what = asm.mode === 'print' || (ex.f === '3mf' && p3cOn()) ? 'print' : 'asm'; if (what === 'print' && !PRINTF.includes(ex.f)) ex.f = '3mf'; const wh = h('div'), fmtTip = h('div', { class: 'fguide', style: { marginBottom: '12px' } }), go = h('button', { class: 'btn pri', onclick: run }, ic('export'), '輸出'), cards = h('div', { class: 'fmts' });
  const draw = () => { cards.replaceChildren(...FMT.map(([k, a, b]) => h('button', { class: 'fmt' + (ex.f === k ? ' on' : ''), 'aria-pressed': String(ex.f === k), onclick: () => { ex.f = k; draw(); cards.querySelector('.on').focus(); drawW(); } }, h('b', {}, a), h('small', {}, b)))); fmtTip.textContent = gd.EXPORT_FORMAT_TIPS[ex.f] || ''; }; draw(); const drawW = () => wh.replaceChildren(...(PRINTF.includes(ex.f) ? [fld('內容', h('select', { id: 'ex-w', onchange: e => { what = e.target.value; } }, [['asm', '組裝狀態'], ['print', `${S.doc.whole ? '一體原位列印' : '列印排版'}（${ex.f === '3mf' && p3cOn() ? '256 × 256' : asm.bed.join(' × ')} mm，不含外購件）`]].map(([a, b]) => h('option', { value: a, selected: a === what }, b))), 'ex-w')] : []), ...(ex.f === '3mf' ? p3cBox(drawW) : [])); drawW(); const name = h('input', { type: 'text', value: S.doc.name, id: 'ex-n' });
  const m = modal({ title: '輸出', body: h('div', { class: 'body' }, cards, fmtTip, wh, fld('檔名', name, 'ex-n'), fld('網格精度', h('select', { onchange: e => { ex.q = e.target.value; } }, [['draft', '草稿'], ['normal', '一般'], ['fine', '精細'], ['ultra', '極精細']].map(([a, b]) => h('option', { value: a, selected: ex.q === a }, b)))), ids.length > 0 && fld('範圍', h('select', { onchange: e => { scope = e.target.value; } }, h('option', { value: 'all' }, '全部可見實體'), h('option', { value: 'sel', selected: scope === 'sel' }, `僅選取的 ${ids.length} 個`)))), foot: [h('button', { class: 'btn', onclick: async () => { const d = await apiJson('pack', S.doc); download(new Blob([JSON.stringify(d)], { type: 'application/json' }), (name.value || S.doc.name) + '.ecad'); m.close(); } }, '專案檔 .ecad'), h('button', { class: 'btn', onclick: () => { m.close(); wiz.bomTableModal(wizCtx); } }, '📋 BOM 清單'), h('span', { style: { flex: 1 } }), go] });
  async function run() { go.disabled = true; go.lastChild.textContent = '輸出中…'; try { const r = await api('export', { doc: { ...doc4(), name: S.doc.name }, format: ex.f, quality: ex.q, name: name.value, ids: scope === 'sel' ? ids : null, bed: what === 'print' && PRINTF.includes(ex.f) ? asm.bed : null, studio: ex.f === '3mf' && p3cOn() ? { nozzle: p3c.nozzle, skin: p3c.skin, support: p3c.support } : null }); download(await r.blob(), `${name.value.trim() || S.doc.name}.${/\.zip$/.test(r.headers.get('X-Path') || '') ? 'zip' : ex.f}`); m.close(); toast(`已輸出至 ${decodeURIComponent(r.headers.get('X-Path') || '')}`, 'ok'); } catch (e) { toast(e.message, 'err'); go.disabled = false; go.lastChild.textContent = '輸出'; } }
}
function showDualBar(cat, results, origDoc = null) {
  document.getElementById('ai-cmp-bar')?.remove();
  let cur = results.findIndex(r => r.doc);
  if (cur < 0) return;
  const bar = h('div', { id: 'ai-cmp-bar', class: 'aicmp', role: 'region', 'aria-label': '雙 AI 結果比較' });
  const applyDoc = (doc) => {
    load(JSON.parse(JSON.stringify(doc)), null, true);
    S.fit = true;
  };
  const showWarn = (w, who) => modal({ title: `${who} 還有問題需要修正`, cls: 'help', body: h('div', { class: 'body' }, h('p', { class: 'note' }, 'AI 已修正多次，下列問題仍在。模型可以開啟編輯，但先不要列印：'), h('ul', {}, w.map(t => h('li', {}, t)))) });
  const render = () => {
    const r = cur >= 0 ? results[cur] : null;
    const sw = h('div', { class: 'seg' },
      ...results.map((x, idx) => h('button', {
        class: cur === idx ? 'on' : '',
        disabled: !x.doc,
        title: x.error || `${x.label}（${x.model}）`,
        onclick: () => { cur = idx; applyDoc(x.doc); render(); },
      }, x.label, x.doc ? ` (${x.doc.nodes?.length || 0}節點${x.warnings?.length ? ` · ⚠${x.warnings.length}` : ''})` : ' (失敗)')),
      origDoc && h('button', {
        class: cur === -1 ? 'on' : '',
        onclick: () => { cur = -1; applyDoc(origDoc); render(); },
      }, '原本模型'),
    );
    const saveBtn = r?.doc && h('button', { class: 'btn', disabled: !!r.kept, onclick: async () => {
      try {
        if (r.gen) { await keepGen(r.gen); r.gen = null; r.kept = true; render(); return; }
        const res = await apiJson('ai/save_example', { doc: r.doc });
        toast(`已將 ${r.label} 版本存為範例「${res.saved}」`, 'ok'); r.kept = true; render();
      } catch (e) { toast(e.message, 'err'); }
    } }, '存為範例');
    const warnBtn = r?.warnings?.length > 0 && h('button', { class: 'btn', onclick: () => showWarn(r.warnings, r.label) }, `⚠ ${r.warnings.length} 項提醒`);
    const keepBtn = h('button', { class: 'btn pri', onclick: () => {
      if (origDoc && r?.doc) {
        // 讓修改結果進入復原歷史，確保 Ctrl+Z 可回到原本模型
        load(JSON.parse(JSON.stringify(origDoc)), null, true);
        commit(d => {
          d.name = r.doc.name || d.name; d.desc = r.doc.desc ?? d.desc;
          d.params = r.doc.params || []; d.nodes = r.doc.nodes || [];
          if (r.doc.layers) d.layers = r.doc.layers;
          if (r.doc.whole) d.whole = true; else delete d.whole;
        });
        S.fit = true;
      }
      bar.remove();
      toast(r ? `已採用 ${r.label} 版本「${r.doc.name}」` : '已保留原本模型', 'ok');
    } }, '採用此版');
    bar.replaceChildren(...[
      h('b', { style: { fontSize: '12px', color: 'var(--accent)', whiteSpace: 'nowrap' } }, '雙 AI 比較'),
      sw,
      r?.doc && h('span', { class: 'tag', title: r.doc.name }, r.doc.name),
      warnBtn, saveBtn, keepBtn,
    ].filter(Boolean));
  };
  applyDoc(results[cur].doc);
  render();
  document.body.appendChild(bar);
}
// ---------- AI 背景生成：每個來源各一個，互不等待 ----------
const AI_WHO = { antigravity: 'Antigravity', claude: 'Claude' }, aiJobs = [];
let aiView = null, aiTick = 0;
const aiWarn = w => modal({ title: '還有問題需要修正', cls: 'help', body: h('div', { class: 'body' }, h('p', { class: 'note' }, 'AI 已修正多次，下列問題仍在。模型可以開啟編輯，但先不要列印：'), h('ul', {}, w.map(t => h('li', {}, t))), h('p', { class: 'note' }, '可以在「AI 生成 → 修改目前模型」貼上這些問題，請 AI 再修一次。')) });
const jobSec = j => { const s = Math.floor((performance.now() - j.t0) / 1000); return s < 60 ? `${s} 秒` : `${Math.floor(s / 60)} 分 ${s % 60} 秒`; };
async function openJob(j) {
  if (!await guard()) return;
  aiView?.close(); if (j.r.saved) load(JSON.parse(JSON.stringify(j.r.doc))); else openGen(j.r.gen);
}
function drawJobs() {
  let box = document.getElementById('ai-jobs');
  if (!aiJobs.length) { box?.remove(); return; }
  if (!box) document.body.append(box = h('div', { id: 'ai-jobs', class: 'aijobs', role: 'region', 'aria-label': 'AI 生成工作' }));
  box.replaceChildren(...aiJobs.map(j => h('div', { class: 'job', 'data-src': j.pv },
    j.done ? h('div', { class: 'info' }, h('b', {}, j.r ? j.r.doc.name : `${AI_WHO[j.pv]}：${j.stop ? '已停止' : '生成失敗'}`),
      h('span', { class: j.err && !j.stop ? 'bad' : '' }, j.r ? `${AI_WHO[j.pv]}・${j.r.cat}・${j.r.doc.nodes.length} 節點${j.r.warnings?.length ? `・⚠ ${j.r.warnings.length} 項提醒` : ''}${j.r.saved ? '・已列入範例' : ''}` : j.stop ? '' : j.err)) : jobProg(j),
    ...(j.r ? [h('button', { class: 'btn sm pri', onclick: () => openJob(j) }, '開啟'), !j.r.saved && h('button', { class: 'btn sm', onclick: async () => { try { j.r.saved = await keepGen(j.r.gen); drawJobs(); } catch (e) { toast(e.message, 'err'); } } }, '列入範例')].filter(Boolean) : []),
    ...[j.done ? h('button', { class: 'btn sm', title: '從清單移除', 'aria-label': '從清單移除', onclick: () => { aiJobs.splice(aiJobs.indexOf(j), 1); drawJobs(); } }, '✕')
      : null].filter(Boolean))));
}
// 進度：標題、進度條、目前內容；可展開逐步紀錄。同一個工作可同時顯示在右下角與 AI 視窗
function jobPct(j) { // 構思 0–20%，書寫依特徵數到 80%，之後是檢查
  const p = j.p || {}, s = (performance.now() - j.t0) / 1000;
  return p.stage === 'clash' ? 0.93 : p.stage === 'check' ? 0.85 : p.stage === 'write' ? 0.2 + 0.6 * (1 - Math.exp(-(p.nodes || 0) / 18)) : 0.2 * (1 - Math.exp(-s / 40));
}
function jobProg(j) {
  const log = h('details', { class: 'log', open: !!j.open, ontoggle: e => { j.open = e.target.open; } }, h('summary', {}, '進度內容'), h('ol', {}));
  const e = h('div', { class: 'info jobprog', 'data-job': j.id }, h('b', {}), h('div', { class: 'bar', role: 'progressbar', 'aria-label': '生成進度' }, h('i')), h('div', { class: 'row' }, h('span', { class: 'now' }), h('small', {})),
    h('div', { class: 'foot' }, log, h('button', { class: 'btn sm stop', onclick: () => stopJob(j) }, '停止')));
  paintJob(j, e); return e;
}
function stopJob(j) {
  j.stop = true; document.querySelectorAll(`[data-job="${j.id}"]`).forEach(e => paintJob(j, e));
  apiJson('ai/cancel', { provider: j.pv }).catch(e => { j.stop = false; toast(e.message, 'err'); });
}
function paintJob(j, e) {
  const st = e.querySelector('.stop'); st.disabled = !!j.stop; st.textContent = j.stop ? '停止中…' : '停止';
  const p = j.p || {}, q = Math.round(jobPct(j) * 100);
  e.querySelector('b').textContent = `${j.stop ? `${AI_WHO[j.pv]} 停止中` : p.step || `${AI_WHO[j.pv]} 設計中`}・${j.cat === 'random' ? '隨機類別' : j.cat}`;
  e.querySelector('.bar i').style.width = `${q}%`; e.querySelector('.bar').setAttribute('aria-valuenow', q);
  e.querySelector('.now').textContent = p.name || '準備中'; e.querySelector('small').textContent = jobSec(j);
  const ol = e.querySelector('ol'), L = p.log || [];
  if (ol.dataset.k !== JSON.stringify(L)) { ol.dataset.k = JSON.stringify(L); ol.replaceChildren(...L.map(([t, x]) => h('li', {}, h('small', {}, `${t} 秒`), x))); ol.scrollTop = ol.scrollHeight; }
}
async function tickJobs() {
  const run = aiJobs.filter(j => !j.done); if (!run.length) { clearInterval(aiTick); aiTick = 0; return; }
  const p = await apiJson('ai/jobs').catch(() => ({}));
  for (const j of run) { j.p = p[j.pv]; if (!j.done) document.querySelectorAll(`[data-job="${j.id}"]`).forEach(e => paintJob(j, e)); }
}
async function startJob(pv, req) {
  const j = { id: Math.random().toString(36).slice(2), pv, cat: req.cat, t0: performance.now() };
  aiJobs.push(j); drawJobs(); aiTick ||= setInterval(tickJobs, 1000);
  try {
    j.r = await apiJson('ai/generate', { ...req, provider: pv });
    aiThumb(j.r.saved || j.r.gen, !!j.r.saved).catch(() => {});
    toast(`${AI_WHO[pv]} 完成「${j.r.doc.name}」`, 'ok', { label: '開啟', run: () => openJob(j) });
  } catch (e) { j.err = e.message; if (!j.stop) toast(`${AI_WHO[pv]}：${e.message}`, 'err'); }
  j.done = true; drawJobs(); aiView?.refresh();
}
async function aiDlg(tab = 'gen') {
  let cfg;
  try { cfg = await apiJson('ai/config'); } catch (e) { toast(e.message, 'err'); return; }
  let mode = cfg.provider;
  const bothReady = () => !!(cfg.ok.antigravity && cfg.ok.claude);
  const isReady = () => mode === 'both' ? bothReady() : cfg.ready;
  if (!isReady()) tab = 'cfg';
  const state = {
    cat: 'random', complexity: 'high', whole: false, save: false, prompt: '', modPrompt: '',
    model: cfg.model,
    agModel: cfg.selected_models?.antigravity || cfg.all_models?.antigravity?.[0]?.id || 'gemini-4-neon-medium',
    clModel: cfg.selected_models?.claude || cfg.all_models?.claude?.[0]?.id || 'opus',
  };
  const body = h('div', { class: 'body' }), tabs = h('div', { class: 'seg', style: { marginBottom: '12px' } });
  let dlg, busy = false;
  const fill = (...x) => body.replaceChildren(...x.filter(Boolean));
  const WHO = { antigravity: 'Antigravity (agy)', claude: 'Claude', both: '雙 AI 並排' }, who = () => WHO[mode];
  const NEED = {
    antigravity: '尚未連線到 Antigravity（agy），請在「AI 模型設定」依步驟安裝並登入一次。',
    claude: '尚未連線到 Claude，請在「AI 模型設定」依步驟登入一次。',
    both: '「雙 AI 並排」需要 Antigravity (agy) 與 Claude 皆已就緒，請先切換到未就緒的來源完成設定。',
  };
  const setCfg = async (path, body, method) => {
    try {
      cfg = await apiJson(path, body, method);
      state.model = cfg.model;
      if (cfg.selected_models) { state.agModel = cfg.selected_models.antigravity; state.clModel = cfg.selected_models.claude; }
      draw();
    } catch (e) { toast(e.message, 'err'); }
  };
  const srcSel = () => h('div', { class: 'seg', id: 'ai-prov', role: 'group', 'aria-label': 'AI 來源', style: { marginBottom: '12px' } },
    ['antigravity', 'claude', 'both'].map(k => {
      const ok = k === 'both' ? bothReady() : cfg.ok[k];
      return h('button', {
        class: mode === k ? 'on' : '', 'data-src': k, 'aria-pressed': String(mode === k), disabled: busy,
        style: { height: '40px', fontSize: '13px' },
        onclick: () => {
          if (mode === k) return;
          if (k === 'both') { mode = 'both'; if (!bothReady()) tab = 'cfg'; else if (tab === 'cfg') tab = 'gen'; draw(); }
          else { mode = k; setCfg('ai/config', { provider: k }, 'PUT'); }
        },
      }, WHO[k], h('span', { style: { marginLeft: '6px', fontSize: '11px', color: ok ? '#4f9d69' : 'inherit' } }, k !== 'both' && working(k) ? '◌ 設計中' : ok ? (k === 'both' ? '● 雙就緒' : '● 已就緒') : '○ 未就緒'));
    }));
  const modelDrop = (list, val, label, onCh) => h('select', { style: { width: 'auto', maxWidth: '175px', height: '24px', fontSize: '12px' }, 'aria-label': label, onchange: e => onCh(e.target.value) },
    ...(!list.some(m => m.id === val) && val ? [h('option', { value: val, selected: true }, val)] : []),
    ...list.map(m => h('option', { value: m.id, selected: val === m.id }, m.label.split('（')[0])));
  const statusBanner = () => isReady()
    ? (mode === 'both'
      ? h('div', { class: 'gtop', style: { marginBottom: '10px', padding: '7px 10px', flexWrap: 'wrap', gap: '6px' } },
        h('span', { style: { color: '#4f9d69', fontWeight: 600, fontSize: '12px' } }, '● 雙 AI 並排就緒（同時設計兩版供切換比較）'),
        h('div', { style: { display: 'flex', gap: '6px', alignItems: 'center', flexWrap: 'wrap' } },
          modelDrop(cfg.all_models?.antigravity || [], state.agModel, 'Antigravity AI 模型', v => { state.agModel = v; apiJson('ai/config', { ag_model: v }, 'PUT').catch(() => {}); }),
          modelDrop(cfg.all_models?.claude || [], state.clModel, 'Claude AI 模型', v => { state.clModel = v; apiJson('ai/config', { claude_model: v }, 'PUT').catch(() => {}); })))
      : h('div', { class: 'gtop', style: { marginBottom: '10px', padding: '7px 10px' } }, h('span', { style: { color: '#4f9d69', fontWeight: 600 } }, `● 已就緒 ${who()}（使用你的 ${mode === 'claude' ? 'Claude' : 'Google / Antigravity'} 帳號，免 API Key）`),
        modelDrop(cfg.models, state.model, '選擇 AI 模型', v => { state.model = v; apiJson('ai/config', { model: v }, 'PUT').catch(() => {}); })))
    : h('div', { class: 'errbox' }, NEED[mode]);
  const stopBtn = () => busy && h('button', { class: 'btn', onclick: () => apiJson('ai/cancel', mode === 'both' ? {} : { provider: mode }).catch(() => {}) }, '停止');
  const warn = r => r.warnings?.length && aiWarn(r.warnings);
  const working = k => aiJobs.some(j => !j.done && (k === 'both' || j.pv === k));
  const draw = () => {
    tabs.replaceChildren(...[['gen', '生成新範例'], ['mod', '修改目前模型'], ['cfg', `AI 模型設定${isReady() ? '' : '（未就緒）'}`]].map(([k, l]) => h('button', { class: tab === k ? 'on' : '', disabled: busy, onclick: () => { tab = k; draw(); } }, l)));
    if (tab === 'gen') {
      const catSel = h('select', { id: 'ai-cat', onchange: e => { state.cat = e.target.value; } },
        h('option', { value: 'random', selected: state.cat === 'random' }, '隨機類別（自動發想）'),
        ...cfg.categories.map(c => h('option', { value: c, selected: state.cat === c }, c)));
      const cmpSel = h('select', { id: 'ai-cmp', onchange: e => { state.complexity = e.target.value; } },
        [['medium', '中級（12～20 特徵，參數化多件）'], ['high', '高級（20～35 特徵，圖層＋動畫，推薦）'], ['expert', '專家級（30+ 特徵，精密機構＋全連動）']].map(([a, b]) => h('option', { value: a, selected: state.complexity === a }, b)));
      const whSel = h('select', { id: 'ai-wh', onchange: e => { state.whole = e.target.value === 'whole'; } },
        [['split', '拆件獨立排版'], ['whole', '一體原位列印（多頭一體）']].map(([a, b]) => h('option', { value: a, selected: (state.whole ? 'whole' : 'split') === a }, b)));
      const pr = h('textarea', { id: 'ai-pr', rows: 3, placeholder: '選填：描述想做的機構或造型；留空會依所選（或隨機）類別自動發想複雜範例…', oninput: e => { state.prompt = e.target.value; } }, state.prompt);
      const sv = mode !== 'both' && h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: state.save, onchange: e => { state.save = e.target.checked; } }), `直接列入範例（不勾選會放在「${GEN}」）`);
      const go = h('button', { class: 'btn pri', disabled: busy || working(mode), onclick: async () => {
        if (!isReady()) { tab = 'cfg'; draw(); toast(NEED[mode], 'err'); return; }
        if (mode !== 'both') { startJob(mode, { cat: state.cat, prompt: state.prompt, complexity: state.complexity, whole: state.whole, save_example: state.save, model: state.model }); draw(); return; }
        if (!await guard()) return;
        busy = true; draw();
        try {
          {
            const r = await withProgress('雙 AI 並排設計中（Antigravity + Claude 同步執行）', () => apiJson('ai/generate_dual', { cat: state.cat, prompt: state.prompt, complexity: state.complexity, whole: state.whole, ag_model: state.agModel, claude_model: state.clModel }));
            dlg.close();
            showDualBar(r.cat, r.results);
            const okN = r.results.filter(x => x.doc).length;
            toast(`雙 AI 並排完成（${okN}/2 成功），可在上方比較列切換檢視與挑選`, 'ok');
          }
        } catch (e) { toast(e.message, 'err'); busy = false; draw(); }
      } }, ic('spark'), busy || working(mode) ? '設計中…' : (mode === 'both' ? '同時開始生成（2 版）' : '開始生成'));
      const genChips = h('div', { class: 'ai-chips' }, gd.AI_GEN_TEMPLATES.map(([lab, cat, txt]) =>
        h('button', { type: 'button', onclick: () => { state.cat = cat; state.prompt = txt; catSel.value = cat; pr.value = txt; } }, lab)));
      fill(srcSel(), tabs, statusBanner(),
        fld('類別', catSel, 'ai-cat'), fld('複雜度', cmpSel, 'ai-cmp'), fld('列印方式', whSel, 'ai-wh'),
        h('div', { class: 'note', style: { margin: '8px 0 2px' } }, '設計需求（選填，或點選下方靈感範本快速帶入）'), genChips, pr, sv,
        working(mode) && h('div', { class: 'aiprogs' }, aiJobs.filter(j => !j.done && (mode === 'both' || j.pv === mode)).map(jobProg)),
        working(mode) && h('p', { class: 'note' }, mode === 'both' ? '有 AI 正在設計，完成後才能使用雙 AI 並排。' : `${AI_WHO[mode]} 在背景設計，可以按上方切換到 ${AI_WHO[mode === 'claude' ? 'antigravity' : 'claude']} 同時生成另一個，或關閉視窗繼續編輯；進度在右下角。`),
        h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, stopBtn(), go));
    } else if (tab === 'mod') {
      const hasDoc = S.doc.nodes.length > 0;
      const pr = h('textarea', { id: 'ai-mpr', rows: 4, placeholder: '例如：把外殼加厚 2 mm 並在四角鑽 M4 固定孔；或：改成一體原位列印並放大關節間隙到 0.35 mm…', oninput: e => { state.modPrompt = e.target.value; } }, state.modPrompt);
      const go = h('button', { class: 'btn pri', disabled: busy || !hasDoc || working(mode), onclick: async () => {
        if (!isReady()) { tab = 'cfg'; draw(); toast(NEED[mode], 'err'); return; }
        if (!state.modPrompt.trim()) { toast('請輸入修改說明', 'err'); return; }
        busy = true; draw();
        try {
          if (mode === 'both') {
            const orig = JSON.parse(JSON.stringify(S.doc));
            const r = await withProgress('雙 AI 並排修改中（Antigravity + Claude 同步執行）', () => apiJson('ai/modify_dual', { doc: S.doc, prompt: state.modPrompt, ag_model: state.agModel, claude_model: state.clModel }));
            dlg.close();
            showDualBar(r.cat, r.results, orig);
            toast('雙 AI 修改完成，可在上方比較列切換預覽並點「採用此版」', 'ok');
          } else {
            const r = await withProgress(`${who()} 正在修改並檢查`, () => apiJson('ai/modify', { doc: S.doc, prompt: state.modPrompt, model: state.model }));
            dlg.close();
            commit(d => {
              d.name = r.doc.name || d.name; d.desc = r.doc.desc ?? d.desc;
              d.params = r.doc.params || []; d.nodes = r.doc.nodes || [];
              if (r.doc.layers) d.layers = r.doc.layers;
              if (r.doc.whole) d.whole = true; else delete d.whole;
            });
            S.fit = true;
            toast('AI 修改完成（可按 Ctrl+Z 復原）', 'ok'); warn(r);
          }
        } catch (e) { toast(e.message, 'err'); busy = false; draw(); }
      } }, ic('spark'), busy ? '修改中…' : working(mode) ? '等待生成完成' : (mode === 'both' ? '雙 AI 並排修改（2 版）' : 'AI 修改並套用'));
      const modChips = h('div', { class: 'ai-chips' }, gd.AI_MOD_TEMPLATES.map(txt =>
        h('button', { type: 'button', onclick: () => { state.modPrompt = txt; pr.value = txt; } }, '💡 ' + txt.slice(0, 14) + '…')));
      fill(srcSel(), tabs, statusBanner(),
        h('p', { class: 'note' }, hasDoc ? `目前專案：「${S.doc.name}」（${S.doc.nodes.length} 個特徵，修改後可隨時 Ctrl+Z 復原）。點選常用指令範本或自行輸入：` : '目前沒有開啟任何模型，請先開啟範例或建立模型，或改用「生成新範例」。'),
        modChips, pr,
        h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, stopBtn(), go));
    } else if (mode === 'both') {
      const agInp = h('input', { type: 'text', id: 'ai-agm', value: state.agModel, list: 'ai-ag-list', oninput: e => { state.agModel = e.target.value.trim(); } });
      const clInp = h('input', { type: 'text', id: 'ai-clm', value: state.clModel, list: 'ai-cl-list', oninput: e => { state.clModel = e.target.value.trim(); } });
      const agList = h('datalist', { id: 'ai-ag-list' }, ...(cfg.all_models?.antigravity || []).map(m => h('option', { value: m.id }, m.label)));
      const clList = h('datalist', { id: 'ai-cl-list' }, ...(cfg.all_models?.claude || []).map(m => h('option', { value: m.id }, m.label)));
      const svBtn = h('button', { class: 'btn pri', onclick: async () => {
        try {
          cfg = await apiJson('ai/config', { ag_model: agInp.value.trim() || state.agModel, claude_model: clInp.value.trim() || state.clModel }, 'PUT');
          if (cfg.selected_models) { state.agModel = cfg.selected_models.antigravity; state.clModel = cfg.selected_models.claude; }
          toast('雙 AI 模型設定已儲存', 'ok');
          if (bothReady()) { tab = 'gen'; draw(); } else draw();
        } catch (e) { toast(e.message, 'err'); }
      } }, '儲存設定');
      fill(srcSel(), tabs, statusBanner(),
        fld('Antigravity AI 模型', h('div', {}, agInp, agList), 'ai-agm'),
        fld('Claude AI 模型', h('div', {}, clInp, clList), 'ai-clm'),
        h('p', { class: 'note' }, '「雙 AI 並排」會同時呼叫本機 Antigravity (agy) 與 Claude 各生成一版模型並自動通過 OpenCascade 檢查；完成後畫面頂部會出現比較列，可即時切換 3D 預覽、單獨存為範例或點「採用此版」。'),
        h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, svBtn));
    } else {
      const cl = cfg.claude || {}, agy = cfg.agy || {}, isC = mode === 'claude';
      const agyCmd = agy.install_cmd || 'irm https://antigravity.google/cli/install.ps1 | iex';
      const setup = isC
        ? (!cfg.ready && h('div', {},
          h('ol', { class: 'note' }, h('li', {}, cl.installed ? '已安裝 Claude Code ✓' : '到 claude.com/claude-code 安裝 Claude Code，再重新開啟 EasyCAD。'), h('li', {}, '按「登入 Claude」，在跳出的瀏覽器用自己的 Claude 帳號登入（只需一次）。'), h('li', {}, '回到這裡按「重新檢查」。')),
          h('div', { class: 'acts', style: { marginBottom: '10px' } }, h('button', { class: 'btn', disabled: !cl.installed, onclick: () => apiJson('ai/login', { provider: 'claude' }).then(() => toast('請在跳出的視窗與瀏覽器完成登入', 'ok')).catch(e => toast(e.message, 'err')) }, '登入 Claude'), h('button', { class: 'btn', onclick: () => setCfg('ai/recheck') }, '重新檢查'))))
        : h('div', { style: { marginBottom: '10px' } },
          !cfg.ready && h('ol', { class: 'note' },
            agy.installed ? h('li', {}, '已安裝 agy ✓') : h('li', {}, '按「安裝 agy」自動開啟 PowerShell 執行官方安裝腳本（或手動執行：', h('code', { style: { userSelect: 'all', padding: '1px 4px', background: 'rgba(0,0,0,.08)', borderRadius: '3px' } }, agyCmd), '）。'),
            h('li', {}, '按「登入 agy」，在瀏覽器用自己的 Google / Antigravity 帳號登入（只需一次）。'),
            h('li', {}, '回到這裡按「重新檢查」。')),
          h('div', { class: 'acts' },
            !agy.installed && h('button', { class: 'btn pri', onclick: () => apiJson('ai/install', {}).then(() => toast('已開啟 PowerShell 安裝 agy，完成後請點「重新檢查」', 'ok')).catch(e => toast(e.message, 'err')) }, '安裝 agy'),
            h('button', { class: 'btn', disabled: !agy.installed, onclick: () => apiJson('ai/login', { provider: 'antigravity' }).then(() => toast('已開啟 agy 視窗，請在瀏覽器完成 Google 帳號登入', 'ok')).catch(e => toast(e.message, 'err')) }, '登入 agy'),
            h('button', { class: 'btn', onclick: () => setCfg('ai/recheck') }, '重新檢查')));
      const modInp = h('input', { type: 'text', id: 'ai-mod', value: state.model, list: 'ai-mod-list', placeholder: '選擇或輸入自訂 AI 模型 ID', oninput: e => { state.model = e.target.value.trim(); } });
      const modList = h('datalist', { id: 'ai-mod-list' }, ...cfg.models.map(m => h('option', { value: m.id }, m.label)));
      const svBtn = h('button', { class: 'btn pri', onclick: async () => {
        try {
          const payload = { model: modInp.value.trim() || cfg.model };
          cfg = await apiJson('ai/config', payload, 'PUT');
          state.model = cfg.model;
          toast('AI 設定已儲存', 'ok');
          if (cfg.ready) { tab = 'gen'; draw(); } else draw();
        } catch (e) { toast(e.message, 'err'); }
      } }, '儲存設定');
      fill(srcSel(), tabs, statusBanner(),
        setup, fld('AI 模型', h('div', {}, modInp, modList), 'ai-mod'),
        h('p', { class: 'note' }, isC
          ? `使用你自己的 Claude 帳號${cl.plan ? `（${cl.plan} 方案）` : ''}，會計入該方案的用量；不使用 API Key。送出的內容只有設計需求、目前模型與一個參考範例。`
          : '透過本機 Antigravity CLI（agy）執行，使用你的 Google / Antigravity 帳號，免 API Key，也不必從對話視窗啟動。送出的內容只有設計需求、目前模型與一個參考範例。'),
        h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, svBtn));
    }
  };
  draw();
  aiView = { close: () => dlg.close(), refresh: () => { // 重畫時保留正在輸入的位置
    if (busy) return; const a = document.activeElement, id = body.contains(a) && a.id, p = a?.selectionStart; draw();
    const e = id && document.getElementById(id); if (e) { e.focus(); if (e.tagName === 'TEXTAREA') e.setSelectionRange(p, p); }
  } };
  dlg = modal({ title: 'AI 模型生成與修改', cls: 'help', body, onclose: () => { aiView = null; } });
}

function help(tab = 'all') {
  const K = { 'Ctrl+S / O / N': '儲存、開啟、新增', 'Ctrl+Z / Y': '復原、重做', 'Ctrl+點選': '複選物件、面或邊', 'Shift+拖曳': '圈選，碰到的零件都會選取', N: '開關磁鐵（移動時自動吸附）', O: '開關不可重疊（移動時碰到其他零件就停住）', 空白鍵: '播放或暫停運動', G: '移動：滑鼠直接帶著零件走', R: '旋轉：滑鼠直接轉動零件', 'G / R 之後': 'X、Y、Z 鎖定軸向，數字輸入距離或角度，左鍵確定，右鍵取消', J: '接合兩個零件', C: '組裝檢查', M: '量測', K: '畫草圖', E: '擠出', P: '零件庫', F: '縮放至全部', '1 / 2 / 3 / 0': '前視、右視、上視、等角', '選面時按 Tab': '換到被擋住的面（Shift+Tab 往回），右鍵可從清單挑', '[ / ]': '視角平面旋轉 15°（加 Shift 轉 90°）', H: '顯示或隱藏', 'Ctrl+K': '指令搜尋', 'Ctrl+C / X / V': '複製、剪下、貼上（可跨專案）', 'Ctrl+D': '複製一份，放在旁邊空位', F2: '重新命名', Del: '刪除', '↑ / ↓': '數值欄微調（Shift ×10、Alt ×0.1）' };
  const allGuide = [
    ['1. 基本體與 2D 草圖建模', [
      '基本體：直接從工具列放置方塊、圓柱（或空白處按右鍵快速建立）；選取基本體或擠出件時，3D 模型外圍會顯示「↔ 尺寸控點」，可直接按住推拉縮放或點一下原地打字改尺寸！',
      '草圖（K）：可直接點選 3D 原點的藍/綠/紅互動基準面或模型平面進入 2D 草圖；繪製矩形、圓或線段時可直接敲數字鍵輸入尺寸（Tab 切換寬高／角度，Enter 自動落點並上約束），若有未接好的端點可點「🔗 自動封閉缺口」。',
      '長出實體：完成草圖後使用「擠出（E）」、「旋轉」、「放樣（多截面過渡）」或「掃掠（沿路徑）」生成實體或對既有實體做切除。',
    ]],
    ['2. 特徵修飾、布林與陣列', [
      '修飾特徵：選取邊或面後套用「圓角」、「倒角」、「薄殼（挖空留壁厚）」、「鑽孔（依標準螺絲規格）」、「分割」或「縮放」。',
      '布林運算：按住 Ctrl 複選多個實體，執行「聯集（合併）」、「差集（第一個減去其餘）」或「交集」。',
      '陣列與鏡射：使用「線性陣列」、「環形陣列」、「鏡射」快速複製幾何；屬性中取消勾選「啟用此特徵」可暫時略過特徵比較前後差異。',
    ]],
    ['3. 標準零件庫、精靈引導與全功能輔助', [
      '零件庫（P）：內建 240 種標準件（17 大分類），涵蓋緊固件（含抽芯鉚釘、馬車螺栓、方型 U 螺栓）、銷扣（波子螺絲、帶孔插銷）、軸承（含魚眼桿端軸承）、齒輪（含勒洛三角等寬凸輪、擺線輪、雙聯齒輪、蝸輪、槽輪、棘輪）、傳動（Oldham／梅花聯軸器、手輪、心形凸輪、MGN12 線軌）、馬達致動（電磁鐵、電動推桿）、電子（軌道電源、SMA/BNC 接頭、麵包板）、「機器人・支架」（GoPro／Arca／VESA／舵機架／針筒夾座）、「流體・葉輪」（螺旋槳、離心葉輪、佩爾頓水輪、文丘里管、止逆閥、靜態混合芯、噴嘴）、「建築・模型・光學」（旋轉樓梯、三角桁架樑、圓拱橋、飛簷亭頂、光學立柱座／鏡筒、求生哨、音叉）、「3D列印・機構」（一體滾柱軸承、一體活頁盒、快拆背包插扣、Gridfinity）與「居家・創客」（鑽孔導規、尋心角尺、斜切鋸盒、試管架、漏斗、繞線盤），全數附專屬提示與精靈直達鈕。',
      '精靈工具（W）：內建 32 大互動精靈（新增流體葉輪、建築結構、木工鑽孔治具、快拆背包插扣、實驗室試管／針筒架、旋轉車削 Revolve 等）與 22 種一鍵方便工具（新增 BOM 零件耗材重量清單、專屬型腔收納底座、外接毛坯框、十字防彎加強肋等，共 54 項）。',
      '全功能引導：點選平面／圓孔／邊線時，頂部自動浮現「下一步情境動作列」（點圓孔可自動辨識規格配入 M2～M12 螺絲）；單選零件點「差集」自動進入互動點選刀具模式（切反可一鍵對調）；運動設定支援「🎯 點圓孔／軸自動抓軸心」與 3D 旋轉軸即時標線；右下角附可收合「🧭 下一步建議員」。',
    ]],
    ['4. 設計變數、算式與尺寸方案', [
      '參數化算式：在左下角「設計變數」按 + 新增變數，所有數值欄皆支援算式與角度制三角函數（如 寬度/2 + 5、cos(30)*中心距）。',
      '拖曳調值與方案：在屬性標籤上左右拖曳可即時調值（Shift 加快、Alt 放慢）；按「尺寸方案」可存多組變數規格隨時切換。',
    ]],
    ['5. 圖層（Layers）分類管理', [
      '分類歸層：左側「圖層」面板按 + 新增圖層、雙擊改名、點色塊改標記色；點選某圖層設為「作用中」後，新建物件會自動歸入該層，也可在右側屬性隨時更換圖層。',
      '隱藏、鎖定與隔離：點眼睛一鍵隱藏整層（同步影響 3D 與列印），點鎖頭鎖定該層防止誤點，右鍵圖層可「只顯示此圖層（隔離）」或「選取此圖層物件」。',
    ]],
    ['6. 接合、檢查、量測與剖面', [
      '接合（J）：先點要移過去的零件（點哪裡都可以），再點另一個零件上要貼合的面、孔或軸，會自動選面裝好；可再換貼合面、翻面、置中與間距。先選好兩件再按 J 就不用點面。記住接合後，移動或改尺寸時另一件會跟著動。',
      '選被擋住的面：任何選面操作中，滑鼠停在零件上按 Tab 依序換到後面的面（Shift+Tab 往回），或按右鍵從清單挑，不必轉視角。',
      '組裝檢查（C）：零件停下後自動標記，綠色為已接合、黃色差一點、紅色互相穿入、橘色超出列印床。點標記或清單上的「修正」可直接處理。',
      '圈選與磁鐵：Shift＋左鍵拖曳可圈選多個零件；磁鐵開啟時，移動中的零件會貼上附近的表面、孔或軸，按住 Alt 暫時不吸附。','直接拖：按住零件拖曳就能移動，不必先點選。斜著看時在水平面走；從側面看（按 1 或 2，或點右上角方塊的前、右）可上下拖；任何角度拖到一半按 Z 就只上下移動，X、Y 同理。移動時和其他零件的邊緣或中心對齊，會畫出粉紅色對齊線；磁鐵開啟時會吸過去，關閉時只顯示線和還差多少。套在孔裡的零件（例如螺絲穿過墊圈）往旁邊拉不出來，要沿孔的方向拉：拖曳中按 Z 上下移動。已圈選多件時，拖其中一件會一起動。拖曳空白處是轉視角；零件佔滿畫面時用中鍵或右上角方塊轉。','移動與旋轉（G／R）：按下後移動滑鼠就能擺放，左鍵確定、右鍵取消；也可以按住「移動」「旋轉」按鈕直接拖。右上角方塊可按住拖曳轉視角。',
      '平面旋轉視角：點右上角方塊的面會轉到正對，再點一次就轉 90°；也可以拖曳外圈，或按 [ ]（15°）、Shift+[ ]（90°）。點角度數字轉正。只改變看的方向，不會動到零件。',
      '量測（M）：依序點選兩個面或邊，即時顯示最短距離、圓心距與夾角。',
      '剖面：沿 X／Y／Z 切開檢視內部間隙與防脫結構。',
    ]],
    ['7. 運動動畫與任意轉速', [
      '設定運動：選取頂層實體後在右側「運動」選擇「旋轉」、「公轉＋自轉」、「往復滑動」、「來回擺動」或「公式運動（path）」，轉速比支援算式（如 -主動齒/從動齒）。',
      '播放控制：按空白鍵播放或拖曳進度條；轉速欄可自由輸入任意數值（小數、科學記號如 1e8、負數反轉，↑/↓ 微調），或點右側 ▾ 選擇常用轉速。',
    ]],
    ['8. 組裝／分解／列印與 Bambu Lab P3C 多頭輸出', [
      '三種檢視：左上角切換「組裝」（原位與動畫）、「分解」（依遮擋順序自動拉開）、「列印」（自動選最佳貼床面並分盤，可勾選哪些零件要印或外購）。',
      '拆件 vs 一體原位列印：點空白處在右側「專案 → 列印方式」切換。拆件模式匯出給 Bambu Studio 時每個零件皆為獨立物件（可直接貼合表面）；一體原位模式整組落床並自動搭配 P3C 第 7 卷 PETG 零間隙支撐介面。',
      '多格式輸出：右上角「輸出」支援 3MF（P3C 多色混色專案或標準 3MF）、Blender（含動畫）、STEP、STL、glTF 與 OBJ。',
    ]],
    ['9. AI 模型生成與修改', [
      '點右上角「AI 生成」。支援本機 Antigravity CLI（agy）、Claude Code，以及「雙 AI 並排」模式（同時呼叫兩者各生成一版，完成後在 3D 畫面頂部比較列即時切換預覽、單獨存為範例或採用）。皆使用自己的帳號、免 API Key。',
      '可指定 11 種分類或「隨機類別」自動發想不同複雜度（中級／高級／專家級）範例，也能用自然語言直接修改目前開啟的模型（支援 Ctrl+Z 復原），並自動以 OpenCascade 檢查幾何與零件互撞，有問題會自動請 AI 重修。',
    ]],
    ['10. 快捷操作與版本紀錄', [
      'Ctrl+K 可一次搜尋所有工具、標準零件、範例與變數；Ctrl+C / X / V 可跨專案複製貼上並自動帶入用到的變數；每次存檔自動保留最多 20 份版本紀錄（Ctrl+K 搜尋「版本紀錄」開啟）。',
    ]],
  ];
  const steps = [
    ['1. 建立設計變數與圖層', [
      '左下角「設計變數」按 + 新增「間隙 = 0.35」，後續所有可動孔徑都用算式（如 5 + 2*間隙），太緊或太鬆改一個數值即可整台連動。',
      '點 3D 空白處取消選取，在右側「專案 → 列印方式」切換為「一體原位列印（多頭一體）」。',
      '左側「圖層」按 + 建立 4 個圖層：履帶底盤、上部車體、動臂與斗桿、鏟斗。點選圖層設為作用中後新建物件會自動歸層；做內部腔室時可用眼睛隱藏外層、用鎖頭防誤點。',
    ]],
    ['2. 履帶底盤與 T 型防脫迴轉軸', [
      '選「履帶底盤」圖層：用方塊＋兩端圓柱＋線性陣列履齒建立左履帶，聯集後以 XZ 平面鏡射複製出右履帶。',
      '中間加底盤方塊與迴轉座圓柱（直徑 44、高 6、Z = 19.9）。',
      '加上階梯 T 型防脫軸：迴轉頸（直徑 10、Z = 25.8..32.0）＋迴轉防脫盤（直徑 16、Z = 31.9..35.0），全部聯集後鎖定此圖層。',
    ]],
    ['3. 上部車體、封頂防脫腔與一體臂座銷', [
      '選「上部車體」圖層：建平台（Z = 28..37，離迴轉座留 2.1 mm 支撐空間）、引擎室、挖窗駕駛艙、配重與左右兩片臂座（Y = ±9.2）。',
      '在動臂轉軸 O 點放一根直徑 5、長 22.4 的水平圓柱橫跨左右臂座，與車體直接聯集成一體防脫銷。',
      '在中心用兩顆圓柱對車體做「差集」挖出封頂防脫腔：下頸孔（直徑 10 + 2*間隙、Z = 26..31.5）＋上防脫腔（直徑 16 + 2*間隙、Z = 31.5..35.5），上方留 1.5 mm 封頂，可 360° 旋轉又不脫落。',
    ]],
    ['4. 動臂與一體 U 型叉斗桿', [
      '選「動臂與斗桿」圖層：在 XZ 平面畫草圖擠出厚 9 mm 的動臂（Y = -4.5..+4.5），在 O、J 點以直徑 5 + 2*間隙 差集鑽孔。',
      '斗桿做成兩片厚 4.4 mm 側板（Y = +4.9..+9.3 與 -9.3..-4.9，與動臂留 0.4 mm 軸向間隙），並在 J、K 點各加直徑 5、長 18.6 的水平銷，將雙側板與雙銷聯集成一體 U 型叉。',
    ]],
    ['5. 鏟斗', [
      '選「鏟斗」圖層：在 XZ 平面畫鏟斗側剖面擠出寬 40 mm，加側板與 4 顆斗齒；斗背切出 19.4 mm 讓位槽、接上厚 8.6 mm 斗耳，於 K 點以 5 + 2*間隙 鑽出滑動孔。',
    ]],
    ['6. 間隙檢查、動畫與多頭 P3C 輸出', [
      '右鍵圖層 →「顯示全部圖層」，用「檢查」確認 5 個實體完全零重疊，用「剖面」＋「量測（M）」確認內部 T 型腔與各關節留有 0.35 mm 以上間隙。',
      '切到左上角「列印」，會自動以「一體原位列印（1 組）」落床並避開換料塔；按「輸出列印檔」選 Bambu Lab P3C 專案 3MF（自動啟用第 7 卷 PETG 零間隙支撐介面），印完拆支撐即可活動。',
    ]],
  ];
  const body = h('div', { class: 'body' }), tabs = h('div', { class: 'seg', style: { marginBottom: '12px' } });
  let dlg;
  const draw = () => {
    tabs.replaceChildren(...[['all', '全功能教學'], ['guide', '一體列印挖土機教學'], ['keys', '快捷鍵']].map(([k, l]) => h('button', { class: tab === k ? 'on' : '', onclick: () => { tab = k; draw(); } }, l)));
    if (tab === 'keys') {
      body.replaceChildren(tabs, h('dl', { class: 'keys' }, Object.entries(K).flatMap(([a, b]) => [h('dt', {}, a), h('dd', {}, b)])), h('p', { class: 'note' }, '所有數值欄都能輸入算式與變數，例如 寬度/2 + 5、sin(30)*10。三角函數使用角度。'));
    } else if (tab === 'all') {
      body.replaceChildren(tabs, h('div', { class: 'guide' },
        h('div', { class: 'gtop' },
          h('p', { class: 'note', style: { margin: 0 } }, 'EasyCAD 完整功能導覽：從草圖建模、圖層管理、運動模擬到多頭 3D 列印與 AI 生成。'),
          h('div', { style: { display: 'flex', gap: '6px', flex: 'none' } },
            h('button', { class: 'btn sm', onclick: () => { dlg.close(); gd.startTour(guideCtx); } }, ic('help'), '🧭 互動導覽'),
            h('button', { class: 'btn sm pri', onclick: () => { dlg.close(); startDlg(); } }, ic('open'), '瀏覽範例庫'))),
        ...allGuide.map(([t, ps]) => h('div', { class: 'gsec' }, h('h4', {}, t), h('ul', {}, ...ps.map(x => h('li', {}, x)))))));
    } else {
      body.replaceChildren(tabs, h('div', { class: 'guide' },
        h('div', { class: 'gtop' },
          h('p', { class: 'note', style: { margin: 0 } }, '示範如何完全在 EasyCAD 內做出「整台一次印出、免組裝、全關節可動且不脫落」的多頭列印挖土機。'),
          h('button', { class: 'btn sm pri', onclick: async () => { if (await guard()) { dlg.close(); openProject('751-挖土機（一體列印）', true, '可動玩具'); } } }, ic('open'), '開啟成品範例')),
        h('table', { class: 'gtbl' },
          h('thead', {}, h('tr', {}, h('th', {}, '結構'), h('th', {}, '拆件組裝版'), h('th', {}, '一體原位列印版'))),
          h('tbody', {},
            h('tr', {}, h('td', {}, '關節間隙'), h('td', {}, '單邊 0.2 mm'), h('td', {}, '單邊 0.35 mm（防水平孔黏死）')),
            h('tr', {}, h('td', {}, '迴轉座'), h('td', {}, '直圓柱＋開放孔'), h('td', {}, '內嵌 T 型防脫軸＋封頂腔')),
            h('tr', {}, h('td', {}, '關節銷'), h('td', {}, '獨立直銷壓入'), h('td', {}, '與一側聯集成 U 型叉防脫')))),
        ...steps.map(([t, ps]) => h('div', { class: 'gsec' }, h('h4', {}, t), h('ul', {}, ...ps.map(x => h('li', {}, x)))))));
    }
  };
  draw();
  dlg = modal({ title: '說明與教學', cls: 'help', body });
}

const openPalette = () => adv.palette({
  tools: [...Object.entries(tools).map(([k, b]) => ({ l: b.textContent, s: b.title === b.textContent ? '' : b.title, i: k, run: () => b.click() })), ...[...primitives.slice(2), 'text'].map(t => ({ l: TYPES[t].n, i: t, run: cmd[t] })),
    { l: '🧭 8 步互動式介面導覽', i: 'help', run: () => gd.startTour(guideCtx) }, { l: '📋 BOM 零件清單與耗材重量估算', i: 'export', run: () => wiz.bomTableModal(wizCtx) }, { l: '精靈引導與方便工具（W）', i: 'spark', run: () => wiz.openWizardHub(wizCtx) }, { l: '🌀 流體葉輪／螺旋槳精靈', i: 'play', run: () => wiz.impellerWizard(wizCtx) }, { l: '🏛️ 建築結構（樓梯／桁架／拱橋）精靈', i: 'box', run: () => wiz.archStructureWizard() }, { l: '🛠️ 木工與鑽孔導引治具精靈', i: 'box', run: () => wiz.jigWizard() }, { l: '🎒 快拆背包插扣精靈', i: 'part', run: () => wiz.buckleWizard() }, { l: '🔬 實驗室試管架／注射器座精靈', i: 'box', run: () => wiz.labwareWizard() }, { l: '🔺 旋轉體車削造型精靈（Revolve）', i: 'revolve', run: () => wiz.revolveWizard() }, { l: '🕳️ 一鍵做「專屬型腔收納底座」', i: 'cut', run: () => wiz.negativeTrayTool(wizCtx) }, { l: '📦 一鍵產生外接保護毛坯框', i: 'box', run: () => wiz.boundingBlankTool(wizCtx) }, { l: '➕ 一鍵加十字防彎補強肋', i: 'fuse', run: () => wiz.crossRibsTool(wizCtx) }, { l: '⚙️ 齒輪嚙合精靈', i: 'part', run: () => wiz.gearWizard(wizCtx) }, { l: '⚙️ 多級齒輪減速箱精靈', i: 'part', run: () => wiz.gearTrainWizard(wizCtx) }, { l: '⚙️ 擺線減速機精靈', i: 'part', run: () => wiz.cycloidWizard(wizCtx) }, { l: '🔗 曲柄滑塊連桿精靈', i: 'play', run: () => wiz.linkageWizard(wizCtx) }, { l: '🌀 蘇格蘭軛往復機構精靈', i: 'play', run: () => wiz.scotchYokeWizard(wizCtx) }, { l: '🤖 舵機雲台關節精靈', i: 'play', run: () => wiz.servoJointWizard(wizCtx) }, { l: '🔄 運動動畫設定精靈', i: 'play', run: () => wiz.motionWizard(wizCtx) }, { l: '🎡 一體列印滾柱軸承精靈', i: 'part', run: () => wiz.pipBearingWizard() }, { l: '🧩 3D 列印關節／卡扣精靈', i: 'part', run: () => wiz.pipWizard() }, { l: '🌪️ 放樣過渡造型精靈（Loft）', i: 'loft', run: () => wiz.loftWizard() }, { l: '〰️ 掃掠彎管／把手精靈（Sweep）', i: 'sweep', run: () => wiz.sweepWizard() }, { l: '📦 客製外殼盒精靈', i: 'box', run: () => wiz.enclosureWizard() }, { l: '🗂️ Gridfinity 收納盒精靈', i: 'box', run: () => wiz.gridfinityWizard() }, { l: '🧩 Gridfinity 底座＋盒套組', i: 'box', run: () => wiz.gridfinitySetWizard() }, { l: '🔋 電池／記憶卡收納精靈', i: 'box', run: () => wiz.organizerWizard() }, { l: '🏺 參數化容器／罐盒精靈', i: 'cylinder', run: () => wiz.containerWizard() }, { l: '🧪 免支撐漏斗精靈', i: 'cone', run: () => wiz.funnelWizard() }, { l: '📱 手機／平板立架精靈', i: 'box', run: () => wiz.standWizard() }, { l: '📐 L 型／U 型支架精靈', i: 'box', run: () => wiz.bracketWizard() }, { l: '💨 散熱風扇轉接罩精靈', i: 'cone', run: () => wiz.fanDuctWizard() }, { l: '🔩 客製法蘭盤／聯軸器精靈', i: 'cylinder', run: () => wiz.flangeWizard() }, { l: '🔩 螺絲開孔與配對精靈', i: 'hole', run: () => wiz.boltWizard() }, { l: '🧱 散熱孔／蜂巢開孔精靈', i: 'cut', run: () => wiz.ventPatternWizard(wizCtx) }, { l: '🔤 文字浮雕／凹刻精靈', i: 'text', run: () => wiz.textEmbossWizard(wizCtx) }, { l: '🏷️ 銘牌／鑰匙圈精靈', i: 'text', run: () => wiz.nameplateWizard() }, { l: '🎯 3D 列印綜合校準測試板', i: 'measure', run: () => wiz.stressTestWizard() }, { l: '📏 產生 3D 列印公差測試盤', i: 'measure', run: () => wiz.toleranceGaugeTool() }, { l: '🧊 產生 20mm XYZ 校準方塊', i: 'box', run: () => wiz.calibCubeTool() }, { l: '🧱 一鍵加 4 孔底座法蘭', i: 'box', run: () => wiz.quickFlangeTool(wizCtx) }, { l: '🔩 一鍵四角鑽 M3 孔', i: 'hole', run: () => wiz.cornerHolesTool(wizCtx) }, { l: '🧲 一鍵底部埋 6×2 磁鐵孔', i: 'hole', run: () => wiz.magnetHoleTool(wizCtx) }, { l: '✂️ 一鍵沿中線上下剖半', i: 'split', run: () => wiz.splitHalfTool(wizCtx) }, { l: '🪞 一鍵左右鏡射成對', i: 'mirror', run: () => wiz.mirrorPairTool() }, { l: '🔁 一鍵環形陣列 ×6', i: 'polar', run: () => wiz.quickPolarTool() }, { l: '📊 一鍵 3×3 矩陣陣列', i: 'linear', run: () => wiz.quickGridTool(wizCtx) }, { l: '🎯 一鍵居中原點並落地', i: 'attach', run: () => wiz.centerOriginTool(wizCtx) }, { l: '🎨 一鍵分色＋建圖層', i: 'group', run: () => wiz.autoColorLayersTool() }, { l: '⬇️ 全部零件一鍵落地', i: 'attach', run: () => wiz.dropAllToGroundTool(wizCtx) }, { l: '🧹 清除全部運動動畫', i: 'x', run: () => wiz.clearAllMotionTool() },
    { l: '播放運動', i: 'play', run: () => mo.toggle() }, { l: '組裝檢視', i: 'group', run: () => asm.set('asm') }, { l: '分解檢視', i: 'group', run: () => asm.set('explode') }, { l: '列印檢視', i: 'group', run: () => asm.set('print') }, { l: '輸出檔案', i: 'export', run: () => exportDlg() }, { l: '儲存', i: 'save', run: () => save() }, { l: '另存新檔', i: 'save', run: () => save(true) }, { l: '尺寸方案', i: 'scale', run: () => adv.schemes($('#var-tools')) }, { l: '版本紀錄', i: 'open', run: () => S.file ? adv.history(S.file, async f => await guard() && f()) : toast('先儲存專案，之後才會保留版本') }, { l: 'AI 生成／修改模型（Antigravity、Claude）', i: 'spark', run: () => aiDlg('gen') }, { l: '全功能教學', i: 'help', run: () => help('all') }, { l: '一體列印挖土機教學', i: 'help', run: () => help('guide') }, { l: '快捷鍵說明', i: 'help', run: () => help('keys') }, { l: '貼上', i: 'copy', run: adv.paste }],
  openExample: async e => { if (await guard()) openProject(e.name, true, e.cat); },
  insertPart: (s, p) => { const f = S.sel.find(q => q.sub && (q.sub.info.t === 'PLANE' || q.sub.info.t === 'CIRCLE')), first = !S.doc.nodes.length; add('part', { name: s.name, p: { part: s.id, ...p }, ...(f ? attachTo(f.sub) : {}) }); if (first) S.fit = true; suggest(autoAssemble); },
});

// ================= 工具列 =================
const wizCtx = { vp, mo };
const guideCtx = { vp, mo, cmd, openWizard: k => wiz.openWizardHub(wizCtx, k) };
wizCtx.tour = () => gd.startTour(guideCtx);
const tools = {};
const tool = (id, label, fn, tip = '', cls = '') => tools[id] = h('button', { class: 'tool ' + cls, 'data-ic': id, title: tip || label, onclick: e => e.currentTarget.classList.contains('dim') ? gd.explainUnavailableTool(id, guideCtx) : fn(e) }, ic(id), label);
const grp = (...k) => h('div', { class: 'grp' }, ...k), T_ = (id, tip) => tool(id, TYPES[id]?.n || id, () => cmd[id](), tip);
$('#ribbon').append(
  grp(tool('sketch', '草圖', () => cmd.sketch(), '在平面上畫 2D 輪廓（K）', 'hero'), T_('extrude', '將草圖長出厚度，或切除實體（E）'), T_('revolve', '將草圖繞軸旋轉'), T_('loft', '在多個草圖之間過渡'), T_('sweep', '沿路徑掃出輪廓')),
  grp(T_('box'), T_('cylinder'), h('button', { class: 'tool', title: '更多基本體', onclick: e => menu(e.currentTarget, [...primitives.slice(2), 'text'].map(t => ({ label: TYPES[t].n, icon: t, run: cmd[t] }))) }, ic('down'), '更多')),
  grp(tool('part', '零件庫', () => cmd.library(), '240 種標準零件與使用精靈（P）', 'hero'), tool('spark', '精靈工具', () => cmd.wizard(), '54 項互動精靈與方便工具（W）', 'hero'), h('button', { class: 'tool', title: '一鍵方便工具快選', onclick: e => wiz.quickToolsMenu(e.currentTarget, wizCtx) }, ic('down'), '方便工具')),
  grp(T_('fillet'), T_('chamfer'), T_('shell', '挖空實體並保留壁厚'), T_('hole', '依螺絲規格鑽孔'), T_('split'), T_('scale')),
  grp(T_('fuse', '合併選取的實體'), T_('cut', '第一個減去其餘實體'), T_('common', '保留重疊部分')), grp(tool('linear', '陣列', () => cmd.linear(), '線性陣列'), tool('polar', '環形', () => cmd.polar(), '環形陣列'), T_('mirror'), T_('group', '將零件組成組件')),
  grp(tool('join', '接合', () => cmd.join(), '點兩個零件要接在一起的位置，自動移過去裝好（J）'), tool('attach', '貼附', () => cmd.attach(), '把物件對齊到面或圓孔'), tool('auto', '自動組裝', () => cmd.auto(), '齒輪自動對齒、設定運轉並補上軸承、軸、防脫件與底座'), tool('glue', '黏合', () => cmd.glue(), '把選取的零件黏在一起移動；再按一次解除'), tool('measure', '量測', () => cmd.measure(), '量測距離、角度與尺寸（M）'), tool('common2', '檢查', () => cmd.check(), '檢查零件有沒有裝好：已接合、差一點、互相穿入、超出列印床（C）'), tool('section', '剖面', () => cmd.section(), '切開模型檢查內部')));
/** 寬度不夠時，把右邊放不下的工具收進最右側小箭頭的下拉選單 */
const moreB = h('button', { id: 'tool-more', class: 'tool', title: '更多工具', 'aria-label': '更多工具', 'aria-haspopup': 'menu', 'aria-expanded': 'false', hidden: true, onclick: () => { if (!more) openMore(); else if (more.hover && performance.now() - more.t0 < 400) more.hover = false; else more.m.shut(); }, onpointerenter: e => { if (e.pointerType === 'mouse' && !e.buttons && !document.querySelector('.menu')) openMore(true); } }, ic('down')); $('#ribbon').append(moreB);
/** 滑過是暫時展開，移開就收；點一下切換顯示與隱藏，點開的會固定住。剛滑過去就點（0.4 秒內）視為要固定，不是要收起 */
let more = null;
function openMore(hover) {
  const out = []; for (const g of $('#ribbon').querySelectorAll('.grp')) { const l = [...g.children].filter(t => t.hidden); if (l.length) out.push(...(out.length ? [null] : []), ...l.map(t => ({ label: t.textContent, icon: t.dataset.ic, key: t.classList.contains('on') ? '使用中' : undefined, run: () => t.click() }))); }
  const m = menu(moreB, out, hover), o = more = { m, hover, t0: performance.now() }; m.own = moreB; moreB.classList.add('on'); moreB.setAttribute('aria-expanded', 'true');
  let t = 0; const stay = () => clearTimeout(t), go = () => { stay(); if (o.hover) t = setTimeout(() => o.hover && m.shut(), 250); }; // 留一點時間讓滑鼠從箭頭移到選單
  for (const e of [m, moreB]) { e.addEventListener('pointerenter', stay); e.addEventListener('pointerleave', go); }
  m.shutdown = () => { stay(); more = null; moreB.classList.remove('on'); moreB.setAttribute('aria-expanded', 'false'); moreB.removeEventListener('pointerenter', stay); moreB.removeEventListener('pointerleave', go); };
}
function fitRibbon() {
  more?.m.shut();
  const box = $('#ribbon'), all = [...box.querySelectorAll('.grp>.tool')], groups = [...box.querySelectorAll('.grp')], wide = () => groups.reduce((w, g) => w + g.getBoundingClientRect().width, 0) + (moreB.hidden ? 0 : moreB.offsetWidth) > Math.min(box.clientWidth, innerWidth) - 8;
  all.forEach(t => { t.hidden = false; }); groups.forEach(g => { g.hidden = false; }); moreB.hidden = true; if (!wide()) return; moreB.hidden = false;
  for (let i = all.length; i-- && wide();) { all[i].hidden = true; const g = all[i].parentNode; g.hidden = [...g.children].every(t => t.hidden); }
}
new ResizeObserver(fitRibbon).observe($('#ribbon')); addEventListener('resize', fitRibbon);
const tb = (i, l, title, fn, cls = '') => h('button', { class: 'tb ' + cls, title, 'aria-label': title, onclick: fn }, ic(i), l && h('span', {}, l)), sp = () => h('span', { class: 'sep' });
const uB = tb('undo', '', '復原（Ctrl+Z）', doUndo), rB = tb('redo', '', '重做（Ctrl+Y）', doRedo);
$('#file-actions').append(sp(), tb('new', '新增', '新增（Ctrl+N）', newDoc), tb('open', '開啟', '開啟（Ctrl+O）', startDlg), tb('save', '儲存', '儲存（Ctrl+S）', () => save()), tb('search', '', '指令搜尋（Ctrl+K）', openPalette), tb('import', '匯入', '匯入 STEP、STL、OBJ、3MF', () => cmd.import()), sp(), uB, rB);
$('#right-actions').append(tb('spark', 'AI 生成', '用 AI 生成範例或修改目前模型', () => aiDlg('gen')), tb('help', '導覽', '8 步互動式介面導覽', () => gd.startTour(guideCtx)), tb('sun', '', '切換明暗主題', () => setTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark')), tb('help', '', '說明與教學（?）', () => help('all')), h('button', { class: 'btn sm pri', style: { marginLeft: '6px' }, onclick: () => exportDlg() }, ic('export'), '輸出'));
document.body.append(h('input', { type: 'file', id: 'file-import', accept: '.step,.stp,.stl,.obj,.3mf', hidden: true, onchange: e => { const f = e.target.files[0]; e.target.value = ''; if (f) importFile(f); } }), h('input', { type: 'file', id: 'file-open', accept: '.ecad', hidden: true, onchange: e => { const f = e.target.files[0]; e.target.value = ''; if (f) openFile(f); } }));
$('#tree-tools').append(ibtn('help', '模型樹操作引導', () => gd.panelGuideModal('tree')));
$('#layer-tools').append(ibtn('help', '圖層分類引導', () => gd.panelGuideModal('layers')), ibtn('plus', '新增圖層', addLayer));
$('#var-tools').append(ibtn('group', '尺寸方案：儲存與套用不同尺寸', e => adv.schemes(e.currentTarget)), ibtn('plus', '新增變數', addVar), ibtn('help', '設計變數與算式引導', () => gd.panelGuideModal('vars'))); $('#btn-home').onclick = startDlg; $('#doc-name').addEventListener('change', e => { const v = e.target.value.trim(); if (v) commit(d => { d.name = v; }); else e.target.value = S.doc.name; }); $('#doc-name').addEventListener('keydown', e => { if (e.key === 'Enter') e.target.blur(); });
function refreshCoach() {
  if (!coachEl) return;
  gd.updateCoach(coachEl, {
    cmd, select, canUndo, doUndo,
    extrudeCut: sid => extrudeCutSketch(sid),
    setMode: m => asm.set(m),
    exportDlg: () => exportDlg(),
    hide: () => asm.mode !== 'asm' || !!session || !!measuring || sk.active || !!grab?.on || !!document.getElementById('ecad-tour'),
  });
}

const vb = {}, V = (id, title, fn) => vb[id] = ibtn(id, title, fn), mode = m => { vp.mode = vp.mode === m ? 'shaded' : m; vp.style(); syncTools(); };
$('#viewbar').append(V('fit', '縮放至全部（F）', () => vp.fit()), V('persp', '透視／正交', () => { vp.setOrtho(vp.cam === vp.persp); syncTools(); }), h('span', { class: 'sep' }), V('shaded', '著色', () => { vp.mode = 'shaded'; vp.style(); syncTools(); }), V('wire', '線框', () => mode('wire')), V('xray', '透視實體', () => mode('xray')), V('edges', '顯示邊線', () => { vp.showEdges = !vp.showEdges; vp.style(); syncTools(); }), V('gridi', '顯示格線', () => { vp.grid.visible = !vp.grid.visible; vp.draw(); syncTools(); }), V('dim', '顯示／隱藏 3D 模型尺寸拉桿', () => { d3?.toggle(); syncTools(); }), h('span', { class: 'sep' }), grab.holdable(V('move', '移動（G）', () => cmd.move()), 'move'), grab.holdable(V('rotate', '旋轉（R）', () => cmd.rotate()), 'rotate'), V('boxsel', '圈選模式：拖曳方框，碰到的零件都會選取（平常可用 Shift＋拖曳）', () => setBoxing(!vp.boxing)), V('magnet', '磁鐵：移動時自動吸附到附近零件的表面、孔與軸（N）', () => cmdMagnet()), V('solid', '不可重疊：移動時碰到其他零件就停住（O）', () => cmdSolid()), h('span', { class: 'sep' }), V('play', '播放運動（空白鍵）', () => mo.toggle()));
function setBoxing(v) { if (v) { toAsm(); endSession(true); stopMeasure(); } vp.boxing = v; $('#stage').classList.toggle('boxing', v); syncTools(); if (v) toast('圈選模式：按住左鍵拉出方框，碰到的零件都會選取。轉視角用滑鼠中鍵；按 Esc 離開'); }
function cmdSolid() { adjust.setApart(!adjust.apart); toast(adjust.apart ? '不可重疊已開啟：移動零件時碰到其他零件會停住；按住 Alt 可穿過' : '不可重疊已關閉：移動時可以和其他零件重疊'); }
function cmdMagnet() { adjust.setMagnet(!adjust.magnet); toast(adjust.magnet ? '磁鐵已開啟：移動零件時會吸附到附近的表面、孔與軸；按住 Alt 暫時不吸附' : '磁鐵已關閉'); }
let cubeDrag = false;
// 每面：[法向, 右方, 上方]，以矩陣直接定義，文字方向才會正確
const VIEWS = { 前: [[0, -1, 0], [1, 0, 0], [0, 0, 1]], 後: [[0, 1, 0], [-1, 0, 0], [0, 0, 1]], 右: [[1, 0, 0], [0, 1, 0], [0, 0, 1]], 左: [[-1, 0, 0], [0, -1, 0], [0, 0, 1]], 上: [[0, 0, 1], [1, 0, 0], [0, 1, 0]], 下: [[0, 0, -1], [1, 0, 0], [0, -1, 0]] };
for (const [n, [d, r, u]] of Object.entries(VIEWS)) $('#cube').append(h('button', { style: { transform: `matrix3d(${[...r, 0, ...u.map(v => -v), 0, ...d, 0, ...d.map(v => v * 28), 1]})` }, title: n + '視圖；已正對時再點一次轉 90°，按住拖曳可旋轉方向', onclick: () => { if (cubeDrag) return; if (vp.facing(d)) vp.turn(Math.PI / 2); else vp.view(d); } }, n));
{ // 拖曳方塊旋轉視角；移動超過 4 px 才算拖曳，否則視為點選該面
  const w = $('#cube-wrap'); let at = null;
  w.addEventListener('pointerdown', e => { if (e.button) return; at = [e.clientX, e.clientY]; cubeDrag = false; });
  addEventListener('pointermove', e => { if (!at) return; const x = e.clientX - at[0], y = e.clientY - at[1]; if (!cubeDrag && Math.hypot(x, y) < 4) return; cubeDrag = true; w.classList.add('drag'); at = [e.clientX, e.clientY]; vp.spin(x * 0.012, y * 0.012); });
  for (const t of ['pointerup', 'pointercancel']) addEventListener(t, () => { if (!at) return; at = null; w.classList.remove('drag'); setTimeout(() => { cubeDrag = false; }); });
}
{ // 方塊外圈：平面旋轉視角
  const w = $('#cube-wrap'), D = Math.PI / 180; let g = null;
  const btn = (cls, title, d, k) => h('button', { class: cls, title, 'aria-label': title, onpointerdown: e => e.stopPropagation(), onclick: () => vp.turn(k * 90 * D), html: `<svg viewBox="0 0 24 24"><path d="${d}"/></svg>` });
  const ring = h('div', { id: 'roll-ring', html: '<svg viewBox="0 0 112 112"><title>按住外圈拖曳可平面旋轉；Shift 每 15° 一格</title><circle class="hit" cx="56" cy="56" r="52"/><circle class="line" cx="56" cy="56" r="52"/><path class="mark" d="M56 1v7"/></svg>' });
  w.prepend(ring); w.append(btn('rl', '逆時針轉 90°（Shift+[）', 'M4 4v6h6M4.500 10a8 8 0 1 1 .5 5', -1), btn('rr', '順時針轉 90°（Shift+]）', 'M20 4v6h-6M19.500 10a8 8 0 1 0 -.5 5', 1),
    h('button', { id: 'roll-deg', hidden: true, title: '視角轉正', onpointerdown: e => e.stopPropagation(), onclick: () => vp.setRoll(0) }));
  const an = e => { const r = w.getBoundingClientRect(); return Math.atan2(e.clientY - r.top - r.height / 2, e.clientX - r.left - r.width / 2); };
  ring.querySelector('.hit').addEventListener('pointerdown', e => { if (e.button) return; e.stopPropagation(); e.preventDefault(); g = { a: an(e), v: vp.roll }; w.classList.add('roll'); });
  addEventListener('pointermove', e => {
    if (!g) return; const a = an(e), d = a - g.a; g.a = a; g.v += Math.atan2(Math.sin(d), Math.cos(d));
    const q = g.v / D, n = Math.round(q / 90) * 90; vp.setRoll((e.shiftKey ? Math.round(q / 15) * 15 : Math.abs(q - n) < 4 ? n : q) * D, true);
  });
  for (const t of ['pointerup', 'pointercancel']) addEventListener(t, () => { g = null; w.classList.remove('roll'); });
}
function showRoll() {
  const b = $('#roll-deg'); if (!b) return; const a = Math.round(vp.roll * 180 / Math.PI) % 360; b.hidden = !vp.roll; b.textContent = `${a}°`; $('#roll-ring .mark').style.transform = `rotate(${vp.roll}rad)`;
}
function syncTools() {
  uB.disabled = !canUndo(); rB.disabled = !canRedo(); const solid = S.doc.nodes.some(n => n.type !== 'sketch');
  for (const t of ['fillet', 'chamfer', 'shell', 'hole', 'split', 'scale', 'linear', 'polar', 'mirror', 'group', 'measure', 'section', 'attach']) tools[t].classList.toggle('dim', !solid);
  const many = roots().filter(n => n.type !== 'sketch').length > 1;
  tools.common2.classList.toggle('dim', !solid); tools.common2.classList.toggle('on', !!checks?.open);
  for (const t of ['fuse', 'cut', 'common', 'join']) tools[t].classList.toggle('dim', !many);
  tools.measure.classList.toggle('on', !!measuring); tools.section.classList.toggle('on', !$('#section-box').hidden); for (const m of ['shaded', 'wire', 'xray']) vb[m].classList.toggle('on', vp.mode === m); vb.edges.classList.toggle('on', vp.showEdges); vb.gridi.classList.toggle('on', vp.grid.visible); vb.dim?.classList.toggle('on', !!d3?.enabled); vb.persp.classList.toggle('on', vp.cam === vp.persp); vb.move.classList.toggle('on', gz === 'translate'); vb.boxsel.classList.toggle('on', vp.boxing); vb.magnet.classList.toggle('on', adjust.magnet); vb.solid.classList.toggle('on', adjust.apart); vb.solid.setAttribute('aria-pressed', adjust.apart); vb.rotate.classList.toggle('on', gz === 'rotate'); vb.play.classList.toggle('on', mo.playing);
}
function setTheme(t) { document.documentElement.dataset.theme = t; try { localStorage.setItem('theme', t); } catch { /* 無法記憶時沿用本次設定 */ } vp.style(); if (sk.active) sk.draw(); }

addEventListener('keydown', e => {
  if (document.querySelector('.modal') || document.querySelector('.menu')) return; if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k' && !sk.active) { e.preventDefault(); openPalette(); return; } if (sk.active) { if (sk.key(e)) e.preventDefault(); return; }
  if (e.key === 'Tab' && (session || measuring) && vp.last && !e.ctrlKey && !e.altKey) { e.preventDefault(); const r = vp.cycle(e.shiftKey ? -1 : 1); if (r) $('#st-main').textContent = `第 ${r[0]} / ${r[1]} 個：${describe(vp.deep.list[vp.deep.n])}`; return; }
  const typing = e.target.matches?.('input:not([type=checkbox]):not([type=range]),textarea,select'), k = e.key.toLowerCase(), c = e.ctrlKey || e.metaKey, go = f => { e.preventDefault(); f(); };
  if (c && k === 's') return go(() => { document.activeElement?.blur?.(); save(e.shiftKey); }); if (c && k === 'o') return go(startDlg); if (c && k === 'n') return go(newDoc); if (typing) { if (k === 'escape') e.target.blur(); return; }
  if (c && k === 'z') return go(e.shiftKey ? doRedo : doUndo); if (c && k === 'y') return go(doRedo); if (c && k === 'd') return go(duplicate); if (c && k === 'c' && S.sel.length && !String(getSelection())) return go(() => adv.copy(selIds(), subtree)); if (c && k === 'x' && S.sel.length) return go(() => { const ids = selIds(); if (adv.copy(ids, subtree)) remove(ids.filter(i => !consumed().has(i)), true); }); if (c && k === 'v') return go(adv.paste); if (c && k === 'a') return go(() => select(roots().map(n => ({ id: n.id })))); if (c || e.altKey && !/^(arrow|page)/.test(k)) return;
  if (k === 'escape') return go(() => { if (session) endSession(); else if (measuring) stopMeasure(); else if (vp.boxCancel()) return; else if (vp.boxing) setBoxing(false); else if (gz) setGz(null); else if (S.sel.length) select([]); else mo.close(); }); if (k === 'enter' && session?.multi) return go(() => endSession());
  if (k === ' ') { if (!e.target.matches?.('button')) go(() => mo.toggle()); return; }
  if (e.target.id === 'tree' && (k === 'arrowdown' || k === 'arrowup')) return go(() => { const rs = [...document.querySelectorAll('.row')].map(r => r.dataset.id), i = rs.indexOf(S.sel[0]?.id), n = rs[Math.max(0, Math.min(rs.length - 1, i + (k === 'arrowdown' ? 1 : -1)))]; if (n) select([{ id: n }]); });
  if (gz && movable().length && ['arrowleft', 'arrowright', 'arrowup', 'arrowdown', 'pageup', 'pagedown'].includes(k)) return go(() => adjust.arrow(k, e));
  const map = { delete: () => remove(selIds()), backspace: () => remove(selIds()), f2: () => one() && rename(one().id), g: () => grab.start('move', 'g'), n: cmdMagnet, o: cmdSolid, r: () => grab.start('rotate', 'r'), j: cmd.join, c: cmd.check, m: () => !tools.measure.classList.contains('dim') && cmd.measure(), k: () => cmd.sketch(), e: cmd.extrude, p: cmd.library, w: cmd.wizard, f: () => vp.fit(), h: () => S.sel.length && toggleVis(), 1: () => vp.view([0, -1, 0]), 2: () => vp.view([1, 0, 0]), 3: () => vp.view([0, 0, 1]), '[': () => vp.turn(-Math.PI / 12), ']': () => vp.turn(Math.PI / 12), '{': () => vp.turn(-Math.PI / 2), '}': () => vp.turn(Math.PI / 2), 0: () => { vp.setRoll(0); vp.fit(null, new T.Vector3(1, -1.25, 0.85)); }, '?': help }; if (map[k]) go(map[k]);
});
addEventListener('dragover', e => e.preventDefault()); addEventListener('drop', e => { e.preventDefault(); const f = e.dataTransfer?.files[0]; if (f && !sk.active) importFile(f); });
addEventListener('beforeunload', e => { if (S.dirty && S.doc.nodes.length && !window.pywebview) e.preventDefault(); });

try { const t = localStorage.getItem('theme'); if (t) document.documentElement.dataset.theme = t; } catch { /* 使用預設主題 */ }
window.EasyCAD = { checks, grab, d3, S, vp, mo, asm, load, commit, select, cmd, sk, getMesh, building };
catalog().then(() => renderProps()).catch(e => toast(e.message, 'err'));
const q = new URLSearchParams(location.search); load(S.doc); if (q.get('example')) openProject(q.get('example'), true); else if (q.has('file')) apiJson('startup-file').then(d => load(d)).catch(e => toast(e.message, 'err')); else if (!q.has('blank')) startDlg('我的專案');
