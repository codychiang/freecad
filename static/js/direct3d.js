// 3D 畫布直覺手動操作輔助：
// 1. DirectDims：選取基本體／擠出件時，於模型外圍顯示可拖拉（Push-Pull）與點擊原地輸入的 3D 尺寸膠囊
// 2. OriginPlanes：選草圖平面時，於 3D 原點顯示藍 XY／綠 XZ／紅 YZ 三片可互動點擊的半透明基準面
// 3. MotionAxisVis：選取含運動設定的零件時，於 3D 畫面即時繪製旋轉／滑動軸心標線
// 4. CursorRadar：進入點選／量測／接合模式時，游標旁即時顯示目標是否可點選與原因
import { h, fmt, toast } from './ui.js';
import { S, node, commit } from './store.js';
import { T } from './viewport.js';
import { shift } from './advanced.js';

const r3 = v => { const r = Math.round(v * 1e3) / 1e3; return Object.is(r, -0) ? 0 : r; };
const isNumVal = v => v !== '' && v != null && !isNaN(+v);

function evalNum(raw, params, fallback = 10) {
  if (typeof raw === 'number' && Number.isFinite(raw)) return raw;
  if (isNumVal(raw)) return +raw;
  if (typeof raw === 'string' && params && raw.trim() in params) return +params[raw.trim()];
  return fallback;
}

/** 定義每種特徵可在 3D 畫面直接推拉與點擊編輯的尺寸控點 */
function handlesFor(n, res) {
  const P = res?.params || {}, p = n.p || {};
  const v = (k, d) => Math.max(0.1, Math.abs(evalNum(p[k] ?? d, P, d)));
  if (n.type === 'box') {
    const l = v('l', 40), w = v('w', 30), hh = v('h', 20);
    return [
      { key: 'l', label: '長 X', val: l, raw: p.l ?? 40, min: 0.5, pos: [l / 2, w / 2, 0], out: [1, 0.45, -0.15], dir: [1, 0, 0], scale: 1, col: '#ef6461' },
      { key: 'w', label: '寬 Y', val: w, raw: p.w ?? 30, min: 0.5, pos: [-l / 2, w / 2, 0], out: [-0.45, 1, -0.15], dir: [0, 1, 0], scale: 1, col: '#58b368' },
      { key: 'h', label: '高 Z', val: hh, raw: p.h ?? 20, min: 0.5, pos: [l / 2, -w / 2, hh], out: [0.85, -0.5, 0.5], dir: [0, 0, 1], scale: 1, col: '#5b8def' },
    ];
  }
  if (n.type === 'cylinder') {
    const d = v('d', 20), hh = v('h', 20);
    return [
      { key: 'd', label: '直徑 Ø', val: d, raw: p.d ?? 20, min: 0.5, pos: [d / 2, 0, 0], out: [1, 0.35, -0.15], dir: [1, 0, 0], scale: 2, col: '#ef6461' },
      { key: 'h', label: '高 Z', val: hh, raw: p.h ?? 20, min: 0.5, pos: [0, d / 2, hh], out: [0.35, 1, 0.45], dir: [0, 0, 1], scale: 1, col: '#5b8def' },
    ];
  }
  if (n.type === 'tube') {
    const od = v('od', 24), id = v('id', 16), hh = v('h', 20);
    return [
      { key: 'od', label: '外徑 Ø', val: od, raw: p.od ?? 24, min: 1, pos: [od / 2, 0, 0], out: [1, 0.35, -0.15], dir: [1, 0, 0], scale: 2, col: '#ef6461' },
      { key: 'id', label: '內徑 ø', val: id, raw: p.id ?? 16, min: 0.4, pos: [-id / 2, 0, hh], out: [-1, -0.35, 0.35], dir: [-1, 0, 0], scale: 2, col: '#e8b93a' },
      { key: 'h', label: '高 Z', val: hh, raw: p.h ?? 20, min: 0.5, pos: [0, od / 2, hh], out: [0.35, 1, 0.45], dir: [0, 0, 1], scale: 1, col: '#5b8def' },
    ];
  }
  if (n.type === 'cone') {
    const d1 = v('d1', 24), d2 = Math.max(0, evalNum(p.d2 ?? 0, P, 0)), hh = v('h', 24);
    return [
      { key: 'd1', label: '底徑 Ø', val: d1, raw: p.d1 ?? 24, min: 0.5, pos: [d1 / 2, 0, 0], out: [1, 0.35, -0.15], dir: [1, 0, 0], scale: 2, col: '#ef6461' },
      { key: 'd2', label: '頂徑 ø', val: d2, raw: p.d2 ?? 0, min: 0, pos: [-d2 / 2, 0, hh], out: [-1, 0.35, 0.35], dir: [-1, 0, 0], scale: 2, col: '#e8b93a' },
      { key: 'h', label: '高 Z', val: hh, raw: p.h ?? 24, min: 0.5, pos: [0, Math.max(d1, d2) / 2, hh], out: [0.35, 1, 0.45], dir: [0, 0, 1], scale: 1, col: '#5b8def' },
    ];
  }
  if (n.type === 'sphere') {
    const d = v('d', 24);
    return [
      { key: 'd', label: '球徑 Ø', val: d, raw: p.d ?? 24, min: 0.5, pos: [d / 2, 0, 0], out: [1, 0.35, 0.35], dir: [1, 0, 0], scale: 2, col: '#ef6461' },
    ];
  }
  if (n.type === 'prism') {
    const d = v('d', 24), hh = v('h', 20);
    return [
      { key: 'd', label: '外接徑 Ø', val: d, raw: p.d ?? 24, min: 0.5, pos: [d / 2, 0, 0], out: [1, 0.35, -0.15], dir: [1, 0, 0], scale: 2, col: '#ef6461' },
      { key: 'h', label: '高 Z', val: hh, raw: p.h ?? 20, min: 0.5, pos: [0, d / 2, hh], out: [0.35, 1, 0.45], dir: [0, 0, 1], scale: 1, col: '#5b8def' },
    ];
  }
  if (n.type === 'wedge') {
    const l = v('l', 30), w = v('w', 20), hh = v('h', 20);
    return [
      { key: 'l', label: '底長 X', val: l, raw: p.l ?? 30, min: 0.5, pos: [l / 2, w / 2, 0], out: [1, 0.45, -0.15], dir: [1, 0, 0], scale: 1, col: '#ef6461' },
      { key: 'w', label: '寬 Y', val: w, raw: p.w ?? 20, min: 0.5, pos: [-l / 2, w / 2, 0], out: [-0.45, 1, -0.15], dir: [0, 1, 0], scale: 1, col: '#58b368' },
      { key: 'h', label: '高 Z', val: hh, raw: p.h ?? 20, min: 0.5, pos: [-l / 2, -w / 2, hh], out: [-0.85, -0.5, 0.5], dir: [0, 0, 1], scale: 1, col: '#5b8def' },
    ];
  }
  if (n.type === 'extrude' && (p.extent || 'distance') !== 'through') {
    const dep = v('depth', 10), skRes = res?.nodes?.[n.in?.[0]];
    const pl = skRes?.plane, rev = p.reverse ? -1 : 1;
    const dir = pl?.z ? pl.z.map(c => c * rev) : [0, 0, rev];
    const org = pl?.o || [0, 0, 0];
    const tip = [org[0] + dir[0] * dep, org[1] + dir[1] * dep, org[2] + dir[2] * dep];
    return [
      { key: 'depth', label: '擠出厚', val: dep, raw: p.depth ?? 10, min: 0.2, worldPos: tip, out: [0.7, 0.7, 0.5], worldDir: dir, scale: 1, col: '#f08c2e' },
    ];
  }
  return [];
}

export class Direct3D {
  /** ctx: { vp, stage, hidden(), chain(id), renderProps() } */
  constructor(ctx) {
    Object.assign(this, ctx);
    this.enabled = true;
    try { const v = localStorage.getItem('ecad_dim3d'); if (v !== null) this.enabled = v === '1'; } catch { /* 忽略 */ }

    // HTML 浮動層（尺寸控點膠囊、基準面按鈕標籤、運動軸標籤）
    this.layer = h('div', { id: 'dim3d-layer', 'aria-label': '3D 互動尺寸與基準面' });
    this.cursor = h('div', { id: 'cursor-tip', hidden: true });
    this.stage.append(this.layer, this.cursor);

    // Three.js 輔助群組（3D 基準面、3D 運動軸線、尺寸引線）
    this.planeGroup = new T.Group();
    this.planeGroup.visible = false;
    this.axisGroup = new T.Group();
    this.vp.scene.add(this.planeGroup, this.axisGroup);

    this.pills = [];
    this.planeCards = [];
    this.onPlanePick = null;
    this.hovPlane = null;
    this.radarFn = null;

    this._bindEvents();
  }

  toggle() {
    this.enabled = !this.enabled;
    try { localStorage.setItem('ecad_dim3d', this.enabled ? '1' : '0'); } catch { /* 忽略 */ }
    this.refresh();
    toast(this.enabled ? '已開啟 3D 模型尺寸拉桿與標籤' : '已隱藏 3D 模型尺寸拉桿');
    return this.enabled;
  }

  // ================= 1. 3D 基準面選擇器 (XY / XZ / YZ) =================
  showPlanes(onPick) {
    this.clearPlanes();
    if (!onPick) return;
    this.onPlanePick = onPick;
    const S0 = Math.max(32, Math.min(110, (this.vp.radius || 45) * 0.85));
    const specs = [
      { id: 'XY', name: 'XY 上視水平面', col: 0x5b8def, hex: '#5b8def', rot: [0, 0, 0], pos: [S0 * 0.52, S0 * 0.52, 0.05], tip: [S0 * 0.92, S0 * 0.92, 0] },
      { id: 'XZ', name: 'XZ 前視直立面', col: 0x58b368, hex: '#58b368', rot: [Math.PI / 2, 0, 0], pos: [S0 * 0.52, 0.05, S0 * 0.52], tip: [S0 * 0.92, 0, S0 * 0.92] },
      { id: 'YZ', name: 'YZ 側視直立面', col: 0xef6461, hex: '#ef6461', rot: [0, -Math.PI / 2, 0], pos: [0.05, S0 * 0.52, S0 * 0.52], tip: [0, S0 * 0.92, S0 * 0.92] },
    ];
    this.planeMeshes = [];
    for (const sp of specs) {
      const geo = new T.PlaneGeometry(S0 * 0.92, S0 * 0.92);
      const mat = new T.MeshBasicMaterial({ color: sp.col, transparent: true, opacity: 0.18, side: T.DoubleSide, depthWrite: false });
      const mesh = new T.Mesh(geo, mat);
      mesh.rotation.set(...sp.rot);
      mesh.position.set(...sp.pos);
      mesh.renderOrder = 3;
      mesh.userData.planeId = sp.id;
      mesh.userData.planeSpec = sp;
      const edges = new T.LineSegments(new T.EdgesGeometry(geo), new T.LineBasicMaterial({ color: sp.col, transparent: true, opacity: 0.75 }));
      mesh.add(edges);
      this.planeGroup.add(mesh);
      this.planeMeshes.push(mesh);

      const tag = h('button', {
        class: 'd3-plane-tag',
        style: { '--pcol': sp.hex },
        title: `點擊在「${sp.name}」建立 2D 草圖`,
        onclick: e => { e.stopPropagation(); const fn = this.onPlanePick; fn?.(sp.id); },
        onpointerenter: () => this._setHoverPlane(sp.id),
        onpointerleave: () => this._setHoverPlane(null),
      }, sp.name);
      this.layer.append(tag);
      this.planeCards.push({ sp, mesh, mat, tag, world: new T.Vector3(...sp.tip) });
    }
    this.planeGroup.visible = true;
    this.place();
    this.vp.draw();
  }

  clearPlanes() {
    this.onPlanePick = null;
    this.hovPlane = null;
    this.planeGroup.visible = false;
    for (const c of [...this.planeGroup.children]) {
      c.traverse(o => { o.geometry?.dispose?.(); o.material?.dispose?.(); });
      this.planeGroup.remove(c);
    }
    this.planeMeshes = [];
    for (const c of this.planeCards) c.tag.remove();
    this.planeCards = [];
    this.vp.draw();
  }

  _setHoverPlane(id) {
    if (this.hovPlane === id) return;
    this.hovPlane = id;
    for (const c of this.planeCards) {
      const on = c.sp.id === id;
      c.mat.opacity = on ? 0.42 : 0.18;
      c.tag.classList.toggle('on', on);
    }
    this.vp.draw();
  }

  _hitOriginPlane(e) {
    if (!this.planeGroup.visible || !this.planeMeshes?.length) return null;
    const rc = this.vp.ray(e);
    const hits = rc.intersectObjects(this.planeMeshes, false);
    if (!hits.length) return null;
    // 若游標下同時有模型上的真實平面且距離更近，優先讓使用者點選模型平面
    const modelHit = this.vp.hit(e);
    if (modelHit && modelHit.kind === 'face' && modelHit.item.d.faces[modelHit.i]?.t === 'PLANE') {
      const dModel = rc.ray.origin.distanceTo(modelHit.point);
      if (dModel < hits[0].distance - 0.5) return null;
    }
    return hits[0].object.userData.planeSpec;
  }

  // ================= 2. 游標跟隨雷達提示 (CursorRadar) =================
  setRadar(fn) {
    this.radarFn = fn;
    if (!fn) this.cursor.hidden = true;
  }

  // ================= 3. 3D 尺寸控點與運動軸線更新 =================
  refresh() {
    for (const q of this.pills) q.el.remove();
    this.pills = [];
    this._clearAxis();
    document.getElementById('d3-edit')?.remove();

    if (this.hidden()) { this.place(); return; }
    if (S.sel.length !== 1) { this.place(); return; }
    const n = node(S.sel[0].id);
    if (!n) return;

    // A. 繪製 3D 運動旋轉／滑動軸心標線（幫助使用者一眼看清軸心位置）
    if (n.motion?.kind && n.motion.kind !== 'path') {
      this._buildMotionAxis(n);
    }

    // B. 繪製 3D 模型外圍直接推拉尺寸控點
    if (!this.enabled) { this.place(); return; }
    const locArr = S.res?.nodes?.[n.id]?.loc;
    if (!locArr) { this.place(); return; }
    const M = this.chain(n.id).multiply(new T.Matrix4().fromArray(locArr));
    const list = handlesFor(n, S.res);
    for (const hnd of list) {
      const isFx = typeof hnd.raw === 'string' && isNaN(+hnd.raw);
      const valTxt = `${fmt(hnd.val, 2)} mm`;
      const el = h('div', {
        class: 'd3-pill' + (isFx ? ' fx' : ''),
        style: { '--dcol': hnd.col },
        'data-key': hnd.key,
        title: `按住左右／上下拖拉可直接調整「${hnd.label}」（Shift 微調、Ctrl 整數）；點一下可直接輸入數值或算式`,
      },
      h('span', { class: 'd3-arr' }, '↔'),
      h('b', {}, hnd.label),
      h('span', { class: 'd3-v' }, isFx ? `fx ${valTxt}` : valTxt));

      const wPos = hnd.worldPos ? new T.Vector3(...hnd.worldPos) : new T.Vector3(...hnd.pos).applyMatrix4(M);
      const wDir = hnd.worldDir ? new T.Vector3(...hnd.worldDir).normalize() : new T.Vector3(...hnd.dir).transformDirection(M).normalize();
      const wOut = new T.Vector3(...hnd.out).transformDirection(M).normalize();
      const item = { nId: n.id, hnd, el, wPos, wDir, wOut };
      el.addEventListener('pointerdown', ev => this._startDragOrEdit(ev, item));
      this.layer.append(el);
      this.pills.push(item);
    }
    this.place();
  }

  _clearAxis() {
    for (const c of [...this.axisGroup.children]) {
      c.traverse(o => { o.geometry?.dispose?.(); o.material?.dispose?.(); });
      this.axisGroup.remove(c);
    }
    this.axisTag?.remove();
    this.axisTag = null;
    this.axisTipPos = null;
    this.vp.draw();
  }

  _buildMotionAxis(n) {
    const m = n.motion, P = S.res?.params || {};
    const axIdx = { x: 0, y: 1, z: 2 }[m.axis || 'z'] ?? 2;
    const dir = new T.Vector3().setComponent(axIdx, 1);
    let c;
    if (m.kind === 'slide') {
      const b = this.vp.box([n.id]);
      if (b.isEmpty()) return;
      c = b.getCenter(new T.Vector3());
    } else {
      c = new T.Vector3(evalNum(m.cx ?? 0, P, 0), evalNum(m.cy ?? 0, P, 0), evalNum(m.cz ?? 0, P, 0));
    }
    const b = this.vp.box([n.id]);
    const span = Math.max(28, b.isEmpty() ? 36 : b.getSize(new T.Vector3()).length() * 0.75);
    const p1 = c.clone().addScaledVector(dir, -span);
    const p2 = c.clone().addScaledVector(dir, span);
    const line = this.vp.line(p1.toArray(), p2.toArray(), 0x38bdf8);
    this.axisGroup.add(line);
    // 軸心圓球標記
    const pivot = new T.Mesh(new T.SphereGeometry(Math.max(1.2, this.vp.pxSize(c) * 5), 14, 10), new T.MeshBasicMaterial({ color: 0xf08c2e, depthTest: false, transparent: true, opacity: 0.92 }));
    pivot.position.copy(c);
    pivot.renderOrder = 6;
    this.axisGroup.add(pivot);

    const kName = { rotate: '旋轉軸', swing: '擺動軸', planet: '公轉軸', slide: '滑動方向' }[m.kind] || '運動軸';
    this.axisTag = h('div', { class: 'd3-axis-tag' }, `🔄 ${kName} (${(m.axis || 'z').toUpperCase()})`);
    this.axisTipPos = p2;
    this.layer.append(this.axisTag);
    this.vp.draw();
  }

  /** 開啟選取物件第 1 個尺寸的原地編輯框（供雙擊基本體直接呼叫） */
  openFirstInlineEdit() {
    if (this.pills.length) {
      this._openInlineInput(this.pills[0]);
      return true;
    }
    return false;
  }

  _startDragOrEdit(e, item) {
    if (e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    const { nId, hnd, el, wPos, wDir } = item;
    const x0 = e.clientX, y0 = e.clientY;
    // 計算 3D 軸向在螢幕上的 2D 單位向量
    const r = this.vp.el.getBoundingClientRect();
    const toScr = v => {
      const p = v.clone().project(this.vp.cam);
      return [(p.x + 1) / 2 * r.width, (1 - p.y) / 2 * r.height];
    };
    const px = this.vp.pxSize(wPos) || 0.25;
    const s0 = toScr(wPos), s1 = toScr(wPos.clone().addScaledVector(wDir, Math.max(5, px * 40)));
    let ux = s1[0] - s0[0], uy = s1[1] - s0[1];
    const uLen = Math.hypot(ux, uy) || 1;
    ux /= uLen; uy /= uLen;

    const v0 = hnd.val;
    const raw0 = node(nId)?.p?.[hnd.key] ?? hnd.raw;
    const isFx = typeof raw0 === 'string' && isNaN(+raw0);
    let dragged = false;

    const onMove = ev => {
      const dx = ev.clientX - x0, dy = ev.clientY - y0;
      if (!dragged && Math.hypot(dx, dy) < 4) return;
      dragged = true;
      document.body.classList.add('scrubbing');
      const projPx = dx * ux + dy * uy;
      let delta = projPx * px * hnd.scale * (ev.shiftKey ? 0.2 : 1);
      let next = v0 + delta;
      if (ev.ctrlKey) next = Math.round(next / 5) * 5;
      else next = Math.round(next * 10) / 10;
      next = Math.max(hnd.min, r3(next));
      const actualDelta = r3(next - v0);
      el.querySelector('.d3-v').textContent = `${fmt(next, 2)} mm`;
      commit(() => {
        const q = node(nId);
        if (!q) return;
        q.p[hnd.key] = isFx ? shift(raw0, actualDelta) : next;
      }, 'd3_' + nId + '_' + hnd.key);
      this.renderProps?.();
    };
    const onUp = () => {
      removeEventListener('pointermove', onMove);
      removeEventListener('pointerup', onUp);
      removeEventListener('pointercancel', onUp);
      document.body.classList.remove('scrubbing');
      if (!dragged) this._openInlineInput(item);
      else this.refresh();
    };
    addEventListener('pointermove', onMove);
    addEventListener('pointerup', onUp);
    addEventListener('pointercancel', onUp);
  }

  _openInlineInput(item) {
    document.getElementById('d3-edit')?.remove();
    const q = node(item.nId);
    if (!q) return;
    const cur = q.p[item.hnd.key] ?? item.hnd.raw;
    const rc = item.el.getBoundingClientRect(), sr = this.stage.getBoundingClientRect();
    let live = true;
    const apply = ok => {
      if (!live) return;
      live = false;
      const t = inp.value.trim();
      box.remove();
      if (!ok || !t || t === String(cur)) return;
      const m = t.match(/^([+\-])=\s*(.+)$/);
      commit(() => {
        const target = node(item.nId);
        if (!target) return;
        if (m && !isNaN(+m[2])) target.p[item.hnd.key] = shift(cur, (m[1] === '-' ? -1 : 1) * +m[2]);
        else target.p[item.hnd.key] = isNaN(+t) ? t : Math.max(item.hnd.min, +t);
      });
      this.renderProps?.();
    };
    const inp = h('input', {
      type: 'text', value: String(cur), 'aria-label': `修改 ${item.hnd.label}`,
      title: '可輸入數字、變數算式，或 +=5 / -=2 相對增減（Enter 確定，Esc 取消）',
      onkeydown: e => {
        e.stopPropagation();
        if (e.key === 'Enter') { e.preventDefault(); apply(true); }
        if (e.key === 'Escape') { e.preventDefault(); apply(false); }
      },
      onblur: () => apply(true),
    });
    const box = h('div', {
      id: 'd3-edit',
      style: {
        left: Math.max(60, Math.min(sr.width - 80, rc.left - sr.left + rc.width / 2)) + 'px',
        top: Math.max(24, Math.min(sr.height - 24, rc.top - sr.top + rc.height / 2)) + 'px',
      },
    }, h('small', {}, item.hnd.label), inp);
    this.stage.append(box);
    inp.focus();
    inp.select();
  }

  // ================= 4. 鏡頭變動時同步投影座標 =================
  place() {
    const w = this.vp.el.clientWidth, H = this.vp.el.clientHeight;
    if (!w || !H) return;
    const proj = (vec, el, padPx = 0, outVec = null) => {
      const p = vec.clone();
      if (outVec && padPx) p.addScaledVector(outVec, Math.max(9, this.vp.pxSize(vec) * padPx));
      p.project(this.vp.cam);
      const out = p.z > 1 || Math.abs(p.x) > 1.05 || Math.abs(p.y) > 1.05;
      el.style.display = out ? 'none' : '';
      if (!out) {
        const sx = Math.max(46, Math.min(w - 46, (p.x + 1) / 2 * w));
        const sy = Math.max(22, Math.min(H - 22, (1 - p.y) / 2 * H));
        el.style.transform = `translate(${sx.toFixed(1)}px, ${sy.toFixed(1)}px) translate(-50%, -50%)`;
      }
    };
    const hidePills = this.hidden() || !this.enabled;
    for (const q of this.pills) {
      if (hidePills) q.el.style.display = 'none';
      else proj(q.wPos, q.el, 36, q.wOut);
    }
    for (const c of this.planeCards) {
      if (!this.planeGroup.visible) c.tag.style.display = 'none';
      else proj(c.world, c.tag, 0, null);
    }
    if (this.axisTag && this.axisTipPos) {
      if (this.hidden()) this.axisTag.style.display = 'none';
      else proj(this.axisTipPos, this.axisTag, 14, null);
    }
  }

  // ================= 5. 事件綁定（基準面點選與游標雷達） =================
  _bindEvents() {
    const dom = this.vp.renderer.domElement;
    let down = null;
    dom.addEventListener('pointerdown', e => {
      if (e.button === 0 && this.planeGroup.visible) down = [e.clientX, e.clientY];
    }, true);
    dom.addEventListener('pointerup', e => {
      if (!down || e.button !== 0 || !this.planeGroup.visible) { down = null; return; }
      const moved = Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4;
      down = null;
      if (moved) return;
      const sp = this._hitOriginPlane(e);
      if (sp && this.onPlanePick) {
        e.stopPropagation();
        const fn = this.onPlanePick;
        fn(sp.id);
      }
    }, true);

    this.stage.addEventListener('pointermove', e => {
      // 1. 基準面 hover 高亮
      if (this.planeGroup.visible) {
        const sp = e.target === dom ? this._hitOriginPlane(e) : null;
        if (e.target === dom) this._setHoverPlane(sp ? sp.id : null);
      }
      // 2. 游標跟隨雷達提示
      if (!this.radarFn) { this.cursor.hidden = true; return; }
      if (e.target !== dom) { this.cursor.hidden = true; return; }
      const sp = this.planeGroup.visible ? this._hitOriginPlane(e) : null;
      const hit = sp ? { originPlane: sp } : this.vp.hit(e);
      const info = this.radarFn(hit);
      if (!info) { this.cursor.hidden = true; return; }
      this.cursor.hidden = false;
      this.cursor.className = 'ctip ' + (info.ok === true ? 'ok' : info.ok === false ? 'bad' : '');
      this.cursor.textContent = info.text;
      const sr = this.stage.getBoundingClientRect();
      const lx = Math.min(sr.width - 230, Math.max(8, e.clientX - sr.left + 16));
      const ly = Math.min(sr.height - 44, Math.max(8, e.clientY - sr.top + 18));
      this.cursor.style.transform = `translate(${lx}px, ${ly}px)`;
    });
    this.stage.addEventListener('pointerleave', () => {
      this.cursor.hidden = true;
      if (this.planeGroup.visible) this._setHoverPlane(null);
    });
  }
}
