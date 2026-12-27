// 直接拖拉（操作方式比照 Blender）：G 移動、R 旋轉，X／Y／Z 鎖定軸向，可輸入數字；也可以按住按鈕拖曳
import { h, toast } from './ui.js';
import { S, node, rootOf, building } from './store.js';
import { T } from './viewport.js';

const AX = { x: 0, y: 1, z: 2 }, COL = [0xe0605a, 0x6fb35a, 0x5a8be0], r2 = v => Math.round(v * 100) / 100;
export class Grab {
  /** ctx: {vp, adjust, hint, ids():選取的頂層零件, pick(id), last():沒選取時改用的零件, before(), after(), moving(on)} */
  constructor(ctx) {
    Object.assign(this, ctx, { on: null, at: [innerWidth / 2, innerHeight / 2] });
    addEventListener('pointermove', e => { this.at = [e.clientX, e.clientY]; if (this.on) { this.keys = e; this.move(); } }, true);
    const stop = e => { e.preventDefault(); e.stopPropagation(); };
    addEventListener('pointerdown', e => { if (!this.on || e.button === 1 || this.hint.contains(e.target)) return; stop(e); if (e.button === 2) this.end(false); else if (this.on.held !== 'mouse') this.end(true); this.eat = true; }, true);
    for (const t of ['click', 'contextmenu']) addEventListener(t, e => { if (this.eat) { this.eat = false; if (!this.hint.contains(e.target)) stop(e); } }, true);
    addEventListener('pointerup', e => { if (this.on?.held === 'mouse' && e.button === 0) { this.end(true); this.eat = true; setTimeout(() => { this.eat = false; }, 60); } }, true);
    addEventListener('keydown', e => this.key(e), true);
    addEventListener('keyup', e => { const o = this.on; if (o?.held !== e.key.toLowerCase()) return; if (performance.now() - o.t0 > 300 && o.used && o.num === '') this.end(true); else o.held = null; }, true);
    addEventListener('blur', () => this.end(false));
    addEventListener('pointermove', e => { const p = this.press; if (!p || this.on) return; if (!(e.buttons & 1)) this.press = null; else if (Math.hypot(e.clientX - p.x, e.clientY - p.y) > 4) { this.press = null; this.start(p.mode, 'mouse'); } });
    addEventListener('pointerup', () => { this.press = null; });
  }
  /** 讓按鈕可以「按住拖曳」；只點一下則維持原本的功能 */
  holdable(btn, mode) {
    btn.title += (btn.title ? '；' : '') + '按住拖曳可直接' + (mode === 'move' ? '移動' : '旋轉');
    btn.addEventListener('pointerdown', e => { if (e.button === 0) this.press = { x: e.clientX, y: e.clientY, mode }; }); return btn;
  }
  /** 在 3D 畫面按住零件拖曳：只在水平面移動，抓住的那一點跟著滑鼠 */
  part(p, e) {
    this.at = [p.x, p.y]; this.start('move', 'mouse', p.q.point.clone()); if (!this.on) return;
    this.at = [e.clientX, e.clientY]; this.keys = e; this.move();
  }
  start(mode, held = null, grip = null) {
    if (this.on) { if (this.on.mode !== mode) { const k = this.on.held; this.end(false); this.start(mode, k); } return; }
    let ids = this.ids();
    if (!ids.length && held !== 'mouse') { const q = this.vp.hit({ clientX: this.at[0], clientY: this.at[1] }); if (q && q.item.kind !== 'sketch') { ids = [rootOf(q.item.id)]; this.pick(ids[0]); } }
    if (!ids.length) ids = this.last(); // 沒選也沒指到：用上一次選的，或最後一個顯示的
    if (!ids.length) { toast(`請先選取零件，或把滑鼠移到零件上再按 ${mode === 'move' ? 'G' : 'R'}`); return; }
    if (building()) return; this.before();
    const all = this.adjust.own(ids), b = this.vp.box(all), l = this.adjust.loc(ids[0]); if (b.isEmpty() || !l) return;
    const c = mode === 'rotate' && ids.length === 1 ? new T.Vector3().setFromMatrixPosition(l) : mode === 'rotate' ? this.adjust.pivot(ids) : b.getCenter(new T.Vector3());
    this.on = { mode, held, grip, ids, all, c, p0: [...this.at], axis: mode === 'rotate' ? 2 : null, num: '', D: new T.Matrix4(), t0: performance.now(), used: false, doc: S.doc }; this.keys = {}; this.vp.still = true; this.vp.hover(null); if (mode === 'move') this.adjust.begin(ids, all, { clientX: this.at[0], clientY: this.at[1] }, () => this.on === o && this.move()); const o = this.on; this.moving(true); this.guide(); this.move(true);
  }
  ray(p) { const r = this.vp.ray({ clientX: p[0], clientY: p[1] }).ray; return r; }
  /** 滑鼠位置對應的空間點：鎖軸時沿該軸；否則從上方看沿水平面、從側面看沿垂直面 */
  point(p) {
    const { axis, grip } = this.on, c = grip || this.on.c, r = this.ray(p);
    if (axis !== null) {
      const d = new T.Vector3().setComponent(axis, 1), w = r.origin.clone().sub(c), b = d.dot(r.direction), k = 1 - b * b; if (k < 1e-4) return null;
      return c.clone().addScaledVector(d, (d.dot(w) - b * r.direction.dot(w)) / k);
    }
    const f = this.vp.cam.getWorldDirection(new T.Vector3()), n = Math.abs(f.z) > 0.35 ? new T.Vector3(0, 0, 1) : Math.abs(f.x) > Math.abs(f.y) ? new T.Vector3(1, 0, 0) : new T.Vector3(0, 1, 0);
    return r.intersectPlane(new T.Plane().setFromNormalAndCoplanarPoint(n, c), new T.Vector3());
  }
  move(first) {
    const o = this.on; if (!o) return; if (!first && Math.hypot(this.at[0] - o.p0[0], this.at[1] - o.p0[1]) > 3) o.used = true;
    const step = this.keys.ctrlKey, fine = this.keys.shiftKey ? 0.1 : 1, num = o.num !== '' && !isNaN(+o.num) ? +o.num : null; let text;
    if (o.mode === 'move') {
      const v = new T.Vector3();
      if (num !== null) v.setComponent(o.axis ?? 0, num);
      else { const a = this.point(o.p0), b = this.point(this.at); if (a && b) v.copy(b).sub(a).multiplyScalar(fine); if (o.grip && o.axis === null) v.z = 0; // 直接拖零件時不改高度
        for (let k = 0; k < 3; k++) v.setComponent(k, step ? Math.round(v.getComponent(k)) : r2(v.getComponent(k))); }
      o.D = this.adjust.stick(new T.Matrix4().makeTranslation(v), { clientX: this.at[0], clientY: this.at[1] }, o.axis === null ? [1, 1, 1] : [0, 1, 2].map(k => +(k === o.axis)), !o.used || num !== null || !!this.keys.altKey || !!this.keys.shiftKey || !!step, !!this.keys.altKey); v.setFromMatrixPosition(o.D); text = o.axis === null && num === null ? `移動 X ${r2(v.x)}　Y ${r2(v.y)}　Z ${r2(v.z)} mm` : `移動 ${'XYZ'[o.axis ?? 0]} ${r2(v.getComponent(o.axis ?? 0))} mm`;
    } else {
      const s = o.c.clone().project(this.vp.cam), r = this.vp.renderer.domElement.getBoundingClientRect(), q = [r.left + (s.x + 1) / 2 * r.width, r.top + (1 - s.y) / 2 * r.height], an = p => Math.atan2(-(p[1] - q[1]), p[0] - q[0]);
      const d = new T.Vector3().setComponent(o.axis, 1), face = d.dot(this.vp.cam.position.clone().sub(o.c)) < 0 ? -1 : 1; let a = (an(this.at) - an(o.p1 || o.p0)) * 180 / Math.PI; a = ((a + 540) % 360) - 180;
      o.sum = (o.sum || 0) + a * face * fine; o.p1 = [...this.at]; const deg = num ?? (step ? Math.round(o.sum / 15) * 15 : Math.round(o.sum));
      o.D.makeTranslation(o.c).multiply(new T.Matrix4().makeRotationAxis(d, deg * Math.PI / 180)).multiply(new T.Matrix4().makeTranslation(o.c.clone().negate())); text = `旋轉 ${'XYZ'[o.axis]} ${r2(deg)}°`;
    }
    this.vp.pose(x => o.all.includes(x.id) ? o.D : null); if (this.out) this.out.textContent = text;
  }
  guide() {
    const o = this.on; this.out = h('b', { class: 'num' }); const lock = k => h('button', { class: 'btn sm ax' + (o.axis === k ? ' on' : ''), title: `鎖定 ${'XYZ'[k]} 軸`, onclick: () => this.axis(k) }, 'XYZ'[k]);
    this.hint.replaceChildren(this.out, h('span', { class: 'axs' }, [0, 1, 2].map(lock)), h('small', {}, o.held === 'mouse' ? '放開完成，Esc 取消' : '左鍵確定，右鍵或 Esc 取消；可直接輸入數字', o.mode === 'move' ? '；按住 Alt 可自由穿過、不吸附' : ''), h('p', { class: 'say', role: 'status' }));
    const L = this.vp.radius * 20 || 1000; this.vp.annotate(o.axis === null ? [] : [this.vp.line(o.c.clone().setComponent(o.axis, -L).toArray(), o.c.clone().setComponent(o.axis, L).toArray(), COL[o.axis])]);
  }
  axis(k) { const o = this.on; o.axis = o.axis === k && o.mode === 'move' ? null : k; o.sum = 0; o.p1 = null; if (o.mode === 'rotate') o.p0 = [...this.at]; this.guide(); this.move(); }
  key(e) {
    const o = this.on; if (!o) return; const k = e.key.toLowerCase(); if (e.key === 'Shift' || e.key === 'Control') return; if (e.key === 'Alt') { e.preventDefault(); return; } e.preventDefault(); e.stopImmediatePropagation(); if (e.repeat) return;
    if (k === 'escape') return this.end(false); if (k === 'enter' || k === ' ') return this.end(true); if (k in AX) return this.axis(AX[k]); if (k === 'g' || k === 'r') return this.start(k === 'g' ? 'move' : 'rotate');
    if (/^[0-9.]$/.test(k)) o.num += k; else if (k === '-') o.num = o.num.startsWith('-') ? o.num.slice(1) : '-' + o.num; else if (k === 'backspace') o.num = o.num.slice(0, -1); else return;
    o.used = true; this.move();
  }
  end(ok) {
    const o = this.on; if (!o) return; this.on = null; this.vp.annotate([]); this.hint.replaceChildren(); this.out = null; this.vp.still = false; this.moving(false);
    const still = o.D.elements.every((v, i) => Math.abs(v - (i % 5 ? 0 : 1)) < 1e-6);
    if (!ok || still || S.doc !== o.doc || o.ids.some(i => !node(i))) { this.adjust.stop(); this.vp.pose(() => null); this.after(); return; }
    if (o.mode === 'move') this.adjust.finish().then(() => this.after()); else { this.adjust.moveBy(o.D, o.all, o.ids[0]); this.after(); }
  }
}
