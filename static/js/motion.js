// 運動播放：以主動件的圈數 t 推算每個零件的姿態
import { T } from './viewport.js';
import { h, ic, ibtn, toast } from './ui.js';

const AX = { x: new T.Vector3(1, 0, 0), y: new T.Vector3(0, 1, 0), z: new T.Vector3(0, 0, 1) };
const move = (v, s = 1) => new T.Matrix4().makeTranslation(v.x * s, v.y * s, v.z * s);
/** 零件 k 在 t 圈時的世界變換；定義與 easycad/motion.py 相同 */
export function poseAt(m, k, t) {
  const ax = AX[m.axis], c = new T.Vector3(...m.c), turn = r => new T.Matrix4().makeRotationAxis(ax, (r * t % 1) * 2 * Math.PI);
  if (m.kind === 'slide') return move(ax, m.stroke * (1 - Math.cos(2 * Math.PI * m.ratio * t)) / 2);
  if (m.kind === 'rotate') return move(c).multiply(turn(m.ratio)).multiply(move(c, -1));
  const p = new T.Vector3(...(m.pivots[k] || m.pivots[0])), q = p.clone().sub(c).applyMatrix4(turn(m.ratio)).add(c);
  return move(q).multiply(turn(m.spin)).multiply(move(p, -1));
}

export class Motion {
  constructor(vp, box, cb) {
    Object.assign(this, { vp, box, cb, t: 0, rpm: 15, playing: false, map: {}, turns: 1 });
    this.btn = h('button', { class: 'btn sm pri', onclick: () => this.toggle() });
    this.bar = h('input', { type: 'range', min: 0, step: 'any', value: '0', 'aria-label': '主動件角度', oninput: e => { this.pause(); this.cb.before(); this.t = +e.target.value; this.apply(); } });
    this.out = h('output');
    box.append(this.btn, this.bar, this.out, h('select', { 'aria-label': '主動件轉速', onchange: e => { this.rpm = +e.target.value; } }, [2, 5, 15, 30, 60, 120].map(r => h('option', { value: r, selected: r === this.rpm }, `${r} rpm`))), ibtn('x', '關閉並回到原位', () => this.close()));
    this.paint();
  }
  get any() { return Object.keys(this.map).length > 0; }
  /** 模型重建後更新；fresh 表示剛開啟專案 */
  refresh(res, fresh) {
    this.map = res.motion || {}; this.turns = res.turns || 0; this.bar.max = this.turns || 10;
    if (fresh) { this.pause(); this.t = 0; this.box.hidden = !this.any; }
    if (!this.any) this.close(); else if (!this.box.hidden) this.apply();
  }
  toggle() {
    if (this.playing) return this.pause();
    if (!this.any) return toast('還沒有會動的零件。先選取一個實體，在右側「運動」選擇旋轉或滑動');
    this.cb.before(); this.box.hidden = false; this.playing = true; this.last = performance.now(); this.label(); requestAnimationFrame(n => this.tick(n));
  }
  tick(now) {
    if (!this.playing) return;
    this.t += Math.max(0, Math.min(now - this.last, 100)) / 60000 * this.rpm; this.last = now;
    if (this.turns) this.t %= this.turns; this.apply(); requestAnimationFrame(n => this.tick(n));
  }
  pause() { if (this.playing) { this.playing = false; this.label(); } }
  close() { this.pause(); if (this.box.hidden && !this.t) return; this.t = 0; this.box.hidden = true; this.vp.pose(() => null); }
  apply() {
    this.vp.pose(x => { const m = this.map[x.id] || this.map[this.cb.rootOf(x.id)]; return m ? poseAt(m, x.k, this.t) : null; });
    this.bar.value = this.t % (this.turns || 10); this.out.textContent = `第 ${Math.floor(this.t) + 1} 圈 ${Math.floor(this.t % 1 * 360)}°`;
  }
  label() { this.paint(); this.cb.changed(); }
  paint() { this.btn.replaceChildren(ic(this.playing ? 'pause' : 'play'), this.playing ? '暫停' : '播放'); }
}
