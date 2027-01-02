// 運動播放：以主動件的圈數 t 推算每個零件的姿態
import { T } from './viewport.js';
import { h, ic, ibtn, menu, toast } from './ui.js';

const AX = { x: new T.Vector3(1, 0, 0), y: new T.Vector3(0, 1, 0), z: new T.Vector3(0, 0, 1) };
const move = (v, s = 1) => new T.Matrix4().makeTranslation(v.x * s, v.y * s, v.z * s);
const mod = (a, b) => ((a % b) + b) % b;
/** 零件 k 在 t 圈時的世界變換；定義與 easycad/motion.py 相同 */
export function poseAt(m, k, t) {
  const ax = AX[m.axis], c = new T.Vector3(...m.c), turn = r => new T.Matrix4().makeRotationAxis(ax, (r * t % 1) * 2 * Math.PI);
  const f = x => (1 - Math.cos(2 * Math.PI * x)) / 2, wave = () => f(m.ratio * t + m.phase) - f(m.phase);
  if (m.kind === 'path') {
    const x = mod(t, m.turns) * (m.s.length - 1) / m.turns, i = Math.min(Math.floor(x), m.s.length - 2), [dx, dy, dz, a, a2] = m.s[i].map((v, j) => v + (m.s[i + 1][j] - v) * (x - i));
    const R = new T.Matrix4().makeTranslation(dx, dy, dz).multiply(move(c)).multiply(new T.Matrix4().makeRotationAxis(ax, a * Math.PI / 180));
    if (m.axis2 && a2 !== undefined) R.multiply(new T.Matrix4().makeRotationAxis(AX[m.axis2], a2 * Math.PI / 180));
    return R.multiply(move(c, -1));
  }
  if (m.kind === 'slide') return move(ax, m.stroke * wave());
  if (m.kind === 'swing') return move(c).multiply(new T.Matrix4().makeRotationAxis(ax, m.angle * Math.PI / 180 * wave())).multiply(move(c, -1));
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
    const PRESETS = [2, 5, 15, 30, 60, 120];
    const setRpm = (raw, commit) => {
      const s = String(raw).trim(), v = Number(s);
      if (s !== '' && Number.isFinite(v)) {
        this.rpm = v; this.rpmInput.classList.remove('bad-input');
        if (commit) this.rpmInput.value = String(v);
      } else if (commit) {
        this.rpmInput.value = String(this.rpm); this.rpmInput.classList.remove('bad-input');
      } else if (s !== '' && s !== '-' && s !== '.') {
        this.rpmInput.classList.add('bad-input');
      }
    };
    this.rpmInput = h('input', {
      type: 'text', value: String(this.rpm), inputMode: 'decimal',
      'aria-label': '主動件轉速', title: '輸入任意轉速（rpm），支援小數、科學記號與負數反轉',
      oninput: e => setRpm(e.target.value, false),
      onchange: e => setRpm(e.target.value, true),
      onkeydown: e => {
        if (e.key === 'Enter') { setRpm(e.target.value, true); e.target.select(); }
        if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
          const cur = Number(e.target.value);
          if (Number.isFinite(cur)) {
            e.preventDefault();
            const step = e.shiftKey ? 10 : e.altKey ? 0.1 : 1;
            const next = +(cur + (e.key === 'ArrowUp' ? step : -step)).toFixed(4);
            e.target.value = String(next); setRpm(next, false);
          }
        }
      },
    });
    const pick = h('button', {
      type: 'button', class: 'pick', title: '選擇常用轉速', 'aria-label': '選擇常用轉速',
      onclick: () => {
        const r = rpmBox.getBoundingClientRect();
        menu({ x: r.left, y: 0 }, PRESETS.map(v => ({ label: `${v} rpm`, run: () => setRpm(v, true) })));
        const m = document.querySelector('.menu');
        if (m) m.style.top = Math.max(4, r.top - m.offsetHeight - 4) + 'px';
      },
    }, '▾');
    const rpmBox = h('div', { class: 'rpm', 'data-u': 'rpm' }, this.rpmInput, pick);
    box.append(this.btn, this.bar, this.out, rpmBox, ibtn('x', '關閉並回到原位', () => this.close()));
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
    if (this.turns) this.t = mod(this.t, this.turns); this.apply(); requestAnimationFrame(n => this.tick(n));
  }
  show() { if (this.any) this.box.hidden = false; }
  pause() { if (this.playing) { this.playing = false; this.label(); } }
  close() { this.pause(); if (this.box.hidden && !this.t) return; this.t = 0; this.box.hidden = true; this.vp.pose(() => null); }
  apply() {
    this.vp.pose(x => { const m = this.map[x.id] || this.map[this.cb.rootOf(x.id)]; return m ? poseAt(m, x.k, this.t) : null; });
    this.bar.value = mod(this.t, this.turns || 10);
    this.out.textContent = `第 ${(Math.floor(this.t) + 1).toLocaleString('en-US')} 圈 ${Math.floor(mod(this.t, 1) * 360)}°`;
  }
  label() { this.paint(); this.cb.changed(); }
  paint() { this.btn.replaceChildren(ic(this.playing ? 'pause' : 'play'), this.playing ? '暫停' : '播放'); }
}
