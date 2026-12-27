import * as T from 'three';
import { OrbitControls } from '../vendor/three/OrbitControls.js';
import { TransformControls } from '../vendor/three/TransformControls.js';
import { RoomEnvironment } from '../vendor/three/RoomEnvironment.js';
import { LineSegments2 } from '../vendor/three/lines/LineSegments2.js';
import { LineSegmentsGeometry } from '../vendor/three/lines/LineSegmentsGeometry.js';
import { LineMaterial } from '../vendor/three/lines/LineMaterial.js';
import { MATERIALS } from './schema.js';
export { T };

const dec = (s, C) => { const b = atob(s), u = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i); return new C(u.buffer); };
const cache = new Map();
/** 由網格雜湊取得幾何（含面/邊範圍）。 */
export async function getMesh(h) {
  if (cache.has(h)) { const v = cache.get(h); cache.delete(h); cache.set(h, v); return v; }
  const p = (async () => {
    const r = await fetch('api/mesh/' + h);
    if (!r.ok) throw new Error('網格載入失敗');
    const d = await r.json(), g = new T.BufferGeometry();
    g.setAttribute('position', new T.BufferAttribute(dec(d.pos, Float32Array), 3));
    g.setAttribute('normal', new T.BufferAttribute(dec(d.nor, Float32Array), 3));
    g.setIndex(new T.BufferAttribute(dec(d.idx, Uint32Array), 1));
    let o = 0; for (const f of d.faces) { f.o = o; o += f.n; }
    const ep = dec(d.epos, Float32Array), seg = []; let v = 0, s = 0;
    for (const e of d.edges) {
      e.o = s;
      for (let i = 0; i < e.n - 1; i++) for (let k = 0; k < 6; k++) seg.push(ep[(v + i) * 3 + k]);
      e.segs = Math.max(0, e.n - 1); s += e.segs; v += e.n;
    }
    const eg = new T.BufferGeometry();
    eg.setAttribute('position', new T.BufferAttribute(new Float32Array(seg), 3));
    if (d.faces.length) g.computeBoundingSphere();
    if (seg.length) eg.computeBoundingSphere();
    return { h, g, eg, faces: d.faces, edges: d.edges, bbox: d.bbox, volume: d.volume, area: d.area, center: d.center };
  })();
  cache.set(h, p);
  p.catch(() => cache.delete(h));
  if (cache.size > 500) cache.delete(cache.keys().next().value);
  return p;
}
const find = (arr, i, len) => { let a = 0, b = arr.length - 1; while (a < b) { const m = (a + b + 1) >> 1; if (arr[m].o <= i) a = m; else b = m - 1; } while (a > 0 && !arr[a][len]) a--; return a; };

export function makeEnv(renderer) { const p = new T.PMREMGenerator(renderer); const t = p.fromScene(new RoomEnvironment(), 0.04).texture; p.dispose(); return t; }
export function material(color, mat, extra = {}) {
  const m = MATERIALS[mat || ''] || MATERIALS[''];
  const c = new T.Color(color || '#9aa7b8'), hsl = {};
  c.getHSL(hsl);
  const grey = !mat && hsl.s < 0.16 && hsl.l > 0.62;
  return new T.MeshStandardMaterial({ color: c, metalness: grey ? 0.6 : m.m, roughness: grey ? 0.38 : m.r, side: T.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, ...extra });
}
export function lights(scene) {
  const k = new T.DirectionalLight(0xffffff, 1.6); k.position.set(4, -6, 9);
  const f = new T.DirectionalLight(0xdfe8ff, 0.5); f.position.set(-6, 3, 2);
  scene.add(k, f, new T.HemisphereLight(0xffffff, 0x8a8f98, 0.5));
}

const GRID_V = 'varying vec3 w;void main(){vec4 p=modelMatrix*vec4(position,1.);w=p.xyz;gl_Position=projectionMatrix*viewMatrix*p;}';
const GRID_F = `varying vec3 w;uniform float s,r;uniform vec2 c;uniform vec3 col;
float g(float k){vec2 q=w.xy/k;vec2 d=fwidth(q);vec2 a=abs(fract(q-.5)-.5)/d;float m=1.-min(min(a.x,a.y),1.);return m*(1.-smoothstep(.25,.6,max(d.x,d.y)));}
void main(){float f=1.-smoothstep(.3,1.,distance(w.xy,c)/r);float a=max(g(s)*.22,g(s*10.)*.5)*f;
vec3 k=col;vec2 d=fwidth(w.xy);if(abs(w.y)<d.y*.8){k=vec3(.9,.35,.33);a=.75*f;}else if(abs(w.x)<d.x*.8){k=vec3(.35,.7,.4);a=.75*f;}
if(a<.01)discard;gl_FragColor=vec4(k,a);}`;

/** 角度收在 -180° 到 180° */
const wrap = a => { const r = a % (2 * Math.PI); return r > Math.PI ? r - 2 * Math.PI : r <= -Math.PI ? r + 2 * Math.PI : r; };

export class Viewport {
  constructor(el, cb) {
    this.el = el; this.cb = cb; this.items = []; this.mode = 'shaded'; this.showEdges = true; this.pick = null; this.clip = null;
    const r = this.renderer = new T.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    r.setPixelRatio(Math.min(devicePixelRatio, 2)); r.toneMapping = T.NeutralToneMapping; r.localClippingEnabled = true;
    el.append(r.domElement); r.domElement.tabIndex = 0; r.domElement.setAttribute('aria-label', '3D 視圖');
    const s = this.scene = new T.Scene(); s.environment = makeEnv(r); s.environmentIntensity = 0.75; lights(s);
    this.persp = new T.PerspectiveCamera(35, 1, 0.1, 1e5); this.ortho = new T.OrthographicCamera(-1, 1, 1, -1, -1e5, 1e5);
    for (const c of [this.persp, this.ortho]) { c.up.set(0, 0, 1); c.position.set(120, -150, 100); }
    // 平面旋轉：對準目標後再繞視線轉 roll（弧度，正值為畫面順時針）；OrbitControls 每次更新都會呼叫 lookAt，其餘功能不必各自處理
    this.roll = this.rollEnd = 0;
    for (const c of [this.persp, this.ortho]) { const at = c.lookAt; c.lookAt = (...a) => { at.apply(c, a); if (this.roll) c.rotateZ(this.roll); }; }
    this.cam = this.persp;
    const o = this.orbit = new OrbitControls(this.cam, r.domElement);
    // 拖曳量先從螢幕方向換算回未旋轉的方向
    o._rotateLeft = a => { o._sphericalDelta.theta -= a * Math.cos(this.roll); o._sphericalDelta.phi += a * Math.sin(this.roll); };
    o._rotateUp = a => { o._sphericalDelta.theta -= a * Math.sin(this.roll); o._sphericalDelta.phi -= a * Math.cos(this.roll); };
    o.mouseButtons = { LEFT: T.MOUSE.ROTATE, MIDDLE: T.MOUSE.ROTATE, RIGHT: T.MOUSE.PAN }; o.zoomToCursor = true; o.rotateSpeed = 0.9; o.zoomSpeed = 1.4;
    o.addEventListener('change', () => this.draw());
    this.grid = new T.Mesh(new T.PlaneGeometry(1, 1), new T.ShaderMaterial({ vertexShader: GRID_V, fragmentShader: GRID_F, transparent: true, depthWrite: false, side: T.DoubleSide, uniforms: { s: { value: 1 }, r: { value: 100 }, c: { value: new T.Vector2() }, col: { value: new T.Color('#8b95a3') } } }));
    this.grid.renderOrder = -1; s.add(this.grid);
    this.root = new T.Group(); this.hi = new T.Group(); this.ann = new T.Group(); s.add(this.root, this.hi, this.ann);
    this.proxy = new T.Object3D(); s.add(this.proxy);
    const g = this.gizmo = new TransformControls(this.cam, r.domElement); g.setSize(0.85); s.add(g.getHelper()); g.enabled = false; g.getHelper().visible = false;
    g.addEventListener('dragging-changed', e => { o.enabled = !e.value; if (e.value) { this.gz0 = this.proxy.matrixWorld.clone(); this.cb.gizmoStart?.(); } else { this.justDragged = true; this.cb.gizmoEnd?.(this.proxy); } });
    g.addEventListener('objectChange', () => { this.proxy.updateMatrixWorld(); this.moveLive(); if (g.dragging) this.cb.gizmoMove?.(this.proxy); });
    g.addEventListener('change', () => this.draw());
    new ResizeObserver(() => this.resize()).observe(el);
    let down = null; this.boxInit(r.domElement); this.tipInit(r.domElement); this.partInit(r.domElement);
    const c = r.domElement; o.addEventListener('change', () => { this.deep = null; });
    c.addEventListener('pointermove', e => { this.last = e; }); c.addEventListener('pointerleave', () => { this.last = this.deep = null; });
    c.addEventListener('pointerdown', e => { c.focus({ preventScroll: true }); down = [e.clientX, e.clientY, e.button]; this.justDragged = false; });
    c.addEventListener('pointerup', e => {
      if (!down || this.justDragged || e.button !== 0 || down[2] !== 0 || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
      const q = this.hit(e); this.deep = null; this.cb.click?.(q, e);
    });
    c.addEventListener('dblclick', e => this.cb.dbl?.(this.hit(e), e));
    c.addEventListener('contextmenu', e => { e.preventDefault(); if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 4) this.cb.context?.(this.hit(e), e); });
    let raf = 0;
    c.addEventListener('pointermove', e => { if (e.buttons || raf || this.still) return; raf = requestAnimationFrame(() => { raf = 0; if (!g.dragging && !this.still) this.hover(this.hit(e)); }); });
    c.addEventListener('pointerleave', () => this.hover(null));
    // 選取外框：把選取的零件畫成遮罩，再描出整件的輪廓（被擋住的部分也看得到）
    this.outl = []; this.rt = new T.WebGLRenderTarget(1, 1); this.maskScene = new T.Scene(); this.maskScene.matrixWorldAutoUpdate = false;
    this.edge = new T.Scene(); this.edgeCam = new T.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    this.edgeMat = new T.ShaderMaterial({ transparent: true, depthTest: false, depthWrite: false, uniforms: { m: { value: this.rt.texture }, px: { value: new T.Vector2() }, w: { value: 2.5 } }, vertexShader: 'varying vec2 u;void main(){u=uv;gl_Position=vec4(position.xy,0.,1.);}',
      fragmentShader: 'varying vec2 u;uniform sampler2D m;uniform vec2 px;uniform float w;void main(){vec2 c=texture2D(m,u).rg,a=vec2(0.);for(int i=0;i<16;i++){float t=float(i)*.3927;vec2 d=vec2(cos(t),sin(t))*px;a=max(a,max(texture2D(m,u+d*w).rg,texture2D(m,u+d*w*.5).rg));}vec2 e=a*(1.-c);if(e.r>.4)gl_FragColor=vec4(1.,.62,.18,1.);else if(e.g>.4&&c.r<.5)gl_FragColor=vec4(.36,.68,1.,.95);else discard;}' });
    this.edge.add(new T.Mesh(new T.PlaneGeometry(2, 2), this.edgeMat));
    this.resize();
  }
  /** main、rel：要描橘色與藍色外框的頂層物件 */
  outline(main, rel) {
    for (const o of this.maskScene.children) o.material.dispose(); this.maskScene.clear(); this.outl = [];
    for (const x of this.items) {
      const a = main.includes(x.id), b = !a && rel.includes(x.id); if (!x.mesh || !(a || b)) continue;
      const o = new T.Mesh(x.d.g, new T.MeshBasicMaterial({ color: a ? 0xff0000 : 0x00ff00, side: T.DoubleSide, toneMapped: false, clippingPlanes: this.clip ? [this.clip] : null })); o.matrixAutoUpdate = false; o.matrix = x.g.matrix; this.maskScene.add(o); this.outl.push(o);
    }
  }
  drawOutline() {
    const R = this.renderer, s = R.getDrawingBufferSize(new T.Vector2()); if (this.rt.width !== s.x || this.rt.height !== s.y) this.rt.setSize(s.x, s.y);
    this.edgeMat.uniforms.px.value.set(1 / s.x, 1 / s.y); this.edgeMat.uniforms.w.value = 2.6 * R.getPixelRatio();
    for (const o of this.outl) o.matrixWorld.copy(o.matrix);
    R.setRenderTarget(this.rt); R.setClearColor(0, 1); R.clear(); R.render(this.maskScene, this.cam); R.setRenderTarget(null); R.setClearColor(0, 0);
    R.autoClear = false; R.render(this.edge, this.edgeCam); R.autoClear = true;
  }
  resize() {
    const w = this.el.clientWidth || 1, h = this.el.clientHeight || 1;
    this.renderer.setSize(w, h); this.persp.aspect = w / h; this.persp.updateProjectionMatrix();
    this.syncOrtho(); this.draw();
  }
  syncOrtho() {
    const d = this.cam.position.distanceTo(this.orbit.target), hh = this.cam === this.ortho ? this.ortho.top : d * Math.tan(this.persp.fov * Math.PI / 360), a = this.persp.aspect;
    Object.assign(this.ortho, { top: hh, bottom: -hh, left: -hh * a, right: hh * a }); this.ortho.updateProjectionMatrix();
  }
  setOrtho(on) {
    const from = this.cam, to = on ? this.ortho : this.persp; if (from === to) return;
    if (on) { this.syncOrtho(); this.ortho.zoom = 1; to.position.copy(from.position); }
    else { const d = this.ortho.top / this.ortho.zoom / Math.tan(this.persp.fov * Math.PI / 360); to.position.copy(this.orbit.target).add(from.position.clone().sub(this.orbit.target).setLength(d)); }
    to.updateProjectionMatrix(); this.cam = this.orbit.object = this.gizmo.camera = to; this.orbit.update(); this.draw();
  }
  draw() { if (!this.raf) this.raf = requestAnimationFrame(() => { this.raf = 0; this.render(); }); }
  render() {
    const d = this.pxSize() * 60, k = 10 ** Math.floor(Math.log10(d)), t = this.orbit.target, u = this.grid.material.uniforms;
    const R = Math.max(this.pxSize() * 3500, (this.radius || 50) * 6);
    u.s.value = Math.max(k, 1); u.r.value = R; u.c.value.set(t.x, t.y); this.grid.scale.set(R * 2, R * 2, 1); this.grid.position.set(t.x, t.y, -0.01);
    if (this.cam === this.persp) { const q = this.cam.position.distanceTo(t); this.persp.near = Math.max(q / 500, 0.01); this.persp.far = q * 60 + (this.radius || 0) * 20; this.persp.updateProjectionMatrix(); }
    this.renderer.render(this.scene, this.cam); if (this.outl.length) this.drawOutline(); this.cb.camera?.(this.cam);
  }
  /** 目標點處一個像素對應的長度 */
  pxSize(at) {
    const h = this.el.clientHeight || 1;
    if (this.cam === this.ortho) return 2 * this.ortho.top / this.ortho.zoom / h;
    return 2 * this.cam.position.distanceTo(at || this.orbit.target) * Math.tan(this.persp.fov * Math.PI / 360) / h;
  }

  /** items: [{id, h, m, color, mat, ghost, kind}] */
  async setItems(items) {
    const my = this.ver = (this.ver || 0) + 1;
    const ms = await Promise.all(items.map(i => getMesh(i.h)));
    if (my !== this.ver) return false;
    for (const o of [...this.root.children]) { o.traverse(c => c.material?.dispose()); this.root.remove(o); }
    this.items = items.map((it, i) => {
      const d = ms[i], g = new T.Group(); g.matrixAutoUpdate = false; g.matrix.copy(it.m);
      const x = { ...it, d, g };
      if (d.faces.length) { x.mesh = new T.Mesh(d.g, material(it.color, it.mat)); x.mesh.userData.item = x; g.add(x.mesh); x.cap = new T.Mesh(d.g, new T.MeshBasicMaterial({ color: new T.Color(it.color || '#9aa7b8').lerp(new T.Color('#e07a2a'), 0.45), side: T.BackSide })); x.cap.visible = false; g.add(x.cap); }
      if (d.eg.attributes.position.count) { x.line = new T.LineSegments(d.eg, new T.LineBasicMaterial({ color: it.kind === 'sketch' ? 0xf08c2e : 0x15181c, transparent: true, opacity: it.kind === 'sketch' ? 1 : 0.6 })); x.line.userData.item = x; g.add(x.line); }
      this.root.add(g); return x;
    });
    this.root.updateMatrixWorld(true);
    const b = this.box(); this.radius = b.isEmpty() ? 50 : b.getSize(new T.Vector3()).length() / 2;
    if (this.deep) { // 只是重新整理畫面時，保留 Tab 選到的面
      const L = this.deep.list.map(q => { const x = this.items.find(i => i.id === q.item.id && i.k === q.item.k && i.h === q.item.h && i.m.equals(q.item.m)); return x && { ...q, item: x }; });
      if (L.every(Boolean)) this.deep.list = L; else this.deep = null;
    }
    this.hover(null); if (this.deep) this.hover(this.deep.list[this.deep.n]); this.style(); return true;
  }
  style() {
    this.grid.material.uniforms.col.value.set(document.documentElement.dataset.theme === 'light' ? '#808b99' : '#8b95a3');
    for (const x of this.items) {
      if (x.mesh) {
        const m = x.mesh.material, ghost = x.ghost, xr = this.mode === 'xray' || ghost;
        m.transparent = xr; m.opacity = ghost ? 0.28 : xr ? 0.35 : 1; m.depthWrite = !xr; x.mesh.visible = this.mode !== 'wire' || ghost;
        if (ghost) m.color.set('#f08c2e');
        const cl = this.clip ? [this.clip] : null;
        m.clippingPlanes = cl; m.side = this.clip && !xr ? T.FrontSide : T.DoubleSide; x.cap.material.clippingPlanes = cl; x.cap.visible = !!this.clip && !xr && this.mode !== 'wire'; m.needsUpdate = true;
      }
      if (x.line) { x.line.visible = this.showEdges || this.mode === 'wire' || x.kind === 'sketch'; x.line.material.clippingPlanes = this.clip && x.kind !== 'sketch' ? [this.clip] : null; if (this.mode === 'wire' && x.kind !== 'sketch') { x.line.material.color.set(getComputedStyle(document.documentElement).getPropertyValue('--mute').trim()); x.line.material.opacity = 1; } else if (x.kind !== 'sketch') { x.line.material.color.set(0x15181c); x.line.material.opacity = 0.6; } }
    }
    this.draw();
  }
  box(ids) {
    const b = new T.Box3();
    for (const x of this.items) if ((!ids || ids.includes(x.id)) && x.d.bbox) { const q = new T.Box3(new T.Vector3(...x.d.bbox[0]), new T.Vector3(...x.d.bbox[1])); b.union(q.applyMatrix4(x.g.matrixWorld)); }
    return b;
  }
  fit(ids, dir, instant) {
    let b = this.box(ids); if (b.isEmpty()) b = new T.Box3(new T.Vector3(-40, -40, 0), new T.Vector3(40, 40, 30));
    const c = b.getCenter(new T.Vector3()), r = Math.max(b.getSize(new T.Vector3()).length() / 2, 0.5);
    this.look(c, r, dir || this.cam.position.clone().sub(this.orbit.target), instant);
  }
  look(c, r, dir, instant) {
    const a = Math.min(1, this.persp.aspect), d = r / Math.sin(this.persp.fov * Math.PI / 360) / a * 1.06;
    const p1 = c.clone().add(dir.clone().normalize().multiplyScalar(d)), p0 = this.cam.position.clone(), t0 = this.orbit.target.clone(), h0 = this.ortho.top / this.ortho.zoom, h1 = d * Math.tan(this.persp.fov * Math.PI / 360);
    const v0 = p0.clone().sub(t0), v1 = p1.clone().sub(c), n0 = v0.clone().normalize(), q = new T.Quaternion().setFromUnitVectors(n0, v1.clone().normalize());
    const id = this.lookId = (this.lookId || 0) + 1; this.lookDir = v1.clone();
    const st = performance.now(), dur = instant || matchMedia('(prefers-reduced-motion:reduce)').matches ? 0 : 320;
    const step = () => {
      if (id !== this.lookId) return;
      const k = dur ? Math.min(1, (performance.now() - st) / dur) : 1, e = 1 - (1 - k) ** 3;
      this.orbit.target.lerpVectors(t0, c, e);
      const v = k < 1 ? n0.clone().applyQuaternion(new T.Quaternion().slerp(q, e)).multiplyScalar(v0.length() + (v1.length() - v0.length()) * e) : v1;
      this.cam.position.copy(this.orbit.target).add(v);
      if (this.cam === this.ortho) { this.ortho.top = h0 + (h1 - h0) * e; this.ortho.zoom = 1; this.syncOrtho(); }
      this.orbit.update(); this.draw(); if (k < 1) requestAnimationFrame(step); else this.lookDir = null;
    };
    step();
  }
  view(dir) { this.setRoll(0); const v = new T.Vector3(...dir); if (!v.x && !v.y) v.y = -1e-4; this.look(this.box().isEmpty() ? new T.Vector3() : this.box().getCenter(new T.Vector3()), this.radius || 50, v); }

  /** 平面旋轉到指定角度（弧度），走最短方向 */
  setRoll(a, instant) { this.rollTo(this.roll + wrap(a - this.roll), instant); }
  /** 再轉一個角度；連續呼叫會從上一次的目標接著算 */
  turn(a) { this.rollTo(this.rollEnd + a); }
  rollTo(end, instant) {
    const id = this.rollId = (this.rollId || 0) + 1, from = this.roll, st = performance.now(), dur = instant || matchMedia('(prefers-reduced-motion:reduce)').matches ? 0 : 320; this.rollEnd = end;
    const step = () => {
      if (id !== this.rollId) return;
      const k = dur ? Math.min(1, (performance.now() - st) / dur) : 1;
      if (k < 1) this.roll = from + (end - from) * (1 - (1 - k) ** 3); else { const r = wrap(end); this.roll = this.rollEnd = Math.abs(r) < 1e-6 ? 0 : r; }
      this.orbit.update(); this.draw(); if (k < 1) requestAnimationFrame(step);
    };
    step();
  }
  /** 是否已正對某面（1° 內；移動中以目的地判斷）。上、下視圖還要方位沒有轉歪 */
  facing(dir) {
    const v = (this.lookDir || this.cam.position.clone().sub(this.orbit.target)).clone().normalize(), d = new T.Vector3(...dir), t = Math.cos(Math.PI / 180);
    return v.dot(d) > t && (!d.z || -v.y > t * Math.hypot(v.x, v.y));
  }

  /** 繞目前中心旋轉視角（弧度，螢幕方向） */
  spin(dx, dy) {
    const cs = Math.cos(this.roll), sn = Math.sin(this.roll), az = dx * cs + dy * sn, pol = dy * cs - dx * sn;
    const t = this.orbit.target, v = this.cam.position.clone().sub(t), r = v.length(), a = Math.atan2(v.y, v.x) - az, p = Math.min(Math.PI - 1e-3, Math.max(1e-3, Math.acos(v.z / r) - pol));
    this.cam.position.set(t.x + r * Math.sin(p) * Math.cos(a), t.y + r * Math.sin(p) * Math.sin(a), t.z + r * Math.cos(p)); this.orbit.update(); this.draw();
  }

  ray(e) {
    const r = this.renderer.domElement.getBoundingClientRect(), rc = new T.Raycaster();
    rc.setFromCamera(new T.Vector2((e.clientX - r.left) / r.width * 2 - 1, -(e.clientY - r.top) / r.height * 2 + 1), this.cam); return rc;
  }
  /** 游標下的面或邊；按 Tab 換到後面的面時，停在原地都算那一面 */
  hit(e) {
    if (this.deep && Math.hypot(e.clientX - this.deep.x, e.clientY - this.deep.y) <= 4) return this.deep.list[this.deep.n];
    this.deep = null; return this.front(e);
  }
  /** 游標下最前面的平面或曲面，略過 skip 這些零件 */
  under(e, skip) {
    const h = this.ray(e).intersectObjects(this.items.filter(x => x.mesh && !x.ghost && x.kind !== 'sketch' && !skip.includes(x.id)).map(x => x.mesh), false).find(q => !this.clip || this.clip.distanceToPoint(q.point) >= -1e-6); if (!h) return null;
    const item = h.object.userData.item; return { item, kind: 'face', i: find(item.d.faces, h.faceIndex * 3, 'n'), point: h.point };
  }

  // ---------- 圈選 ----------
  /** 游標是否在座標軸尖端的箭頭上：回傳軸與方向 */
  tipAt(e) {
    const g = this.gizmo; if (!this.gz || !g.enabled || g.mode !== 'translate' || g.dragging || !this.cb.canStep?.()) return null;
    const c = this.proxy.position, r = this.renderer.domElement.getBoundingClientRect(), L = this.pxSize(c) * 86, at = p => { p.project(this.cam); return [r.left + (p.x + 1) / 2 * r.width, r.top + (1 - p.y) / 2 * r.height]; }, o = at(c.clone()); let best = null;
    for (let k = 0; k < 3; k++) for (const s of [1, -1]) { const q = at(c.clone().setComponent(k, c.getComponent(k) + s * L)), d = Math.hypot(e.clientX - q[0], e.clientY - q[1]); if (Math.hypot(q[0] - o[0], q[1] - o[1]) > 24 && d < 14 && (!best || d < best.d)) best = { k, s, d }; }
    return best;
  }
  /** 座標軸箭頭：點一下走一格、按住連續走；拖曳超過 4 px 才交給原本的拖曳 */
  tipInit(c) {
    let p = null, spot = null, over = false; const near = (a, e, r) => Math.hypot(e.clientX - a.x, e.clientY - a.y) <= r, stop = () => { if (p) clearTimeout(p.t); p = null; };
    c.addEventListener('pointerdown', e => {
      if (e.button || this.boxing) return; const q = spot && near(spot, e, 6) && this.cb.canStep?.() ? spot : this.tipAt(e); if (!q) return; // 零件走開後，停在原處仍可連點
      e.stopImmediatePropagation(); e.preventDefault(); c.focus({ preventScroll: true }); c.setPointerCapture(e.pointerId); stop();
      const o = p = { k: q.k, s: q.s, x: e.clientX, y: e.clientY, e, held: false }; spot = o; const tick = () => { if (p !== o) return; this.cb.gizmoStep(o.k, o.s, o.held); o.held = true; o.t = setTimeout(tick, 120); }; o.t = setTimeout(tick, 350);
    }, true);
    c.addEventListener('pointermove', e => {
      if (!p) { if (spot && !near(spot, e, 6)) spot = null; const on = !e.buttons && !!(spot || this.tipAt(e)); if (on !== over) { over = on; c.style.cursor = on ? 'pointer' : ''; c.title = on ? '點一下移動 1 格，按住連續移動，拖曳可自由移動' : ''; } return; }
      e.stopImmediatePropagation(); if (p.held || near(p, e, 4)) return; const d = p.e; stop(); spot = null; this.last = e; this.gizmo._onPointerDown(d); this.gizmo._onPointerMove(e);
    }, true);
    c.addEventListener('pointerup', e => { if (!p || e.button) return; e.stopImmediatePropagation(); const { k, s, held } = p; stop(); try { c.releasePointerCapture(e.pointerId); } catch { /* 已放開 */ } if (!held) this.cb.gizmoStep(k, s); }, true);
    c.addEventListener('pointercancel', stop, true); addEventListener('blur', stop);
  }
  /** 按住零件拖曳就移動；沒拖動則照常當成點選。其他情況留給轉視角 */
  partInit(c) {
    let p = null;
    c.addEventListener('pointerdown', e => {
      p = null; if (e.button || e.ctrlKey || e.metaKey || e.pointerType === 'touch' || this.gizmo.enabled && this.gizmo.axis) return; const q = this.hit(e); if (!q || !this.cb.canDrag?.(q)) return;
      e.stopImmediatePropagation(); e.preventDefault(); c.focus({ preventScroll: true }); c.setPointerCapture(e.pointerId); p = { x: e.clientX, y: e.clientY, q, on: false };
    }, true);
    c.addEventListener('pointermove', e => {
      if (!p) return; e.stopImmediatePropagation(); this.last = e; if (!(e.buttons & 1)) { p = null; return; } if (p.on || Math.hypot(e.clientX - p.x, e.clientY - p.y) <= 4) return;
      p.on = true; this.cb.dragPart(p, e);
    }, true);
    c.addEventListener('pointerup', e => { if (!p || e.button) return; e.stopImmediatePropagation(); const o = p; p = null; if (o.on) return; const q = this.hit(e); this.deep = null; this.cb.click?.(q, e); }, true);
    c.addEventListener('pointercancel', () => { if (p?.on) this.cb.dragCancel?.(); p = null; }, true); addEventListener('blur', () => { p = null; });
  }
  /** Shift＋左鍵拖曳，或 boxing 為真時左鍵拖曳；要搶在轉視角之前處理 */
  boxInit(c) {
    this.boxing = false; let raf = 0;
    const rect = b => ({ x0: Math.min(b.x, b.e.clientX), x1: Math.max(b.x, b.e.clientX), y0: Math.min(b.y, b.e.clientY), y1: Math.max(b.y, b.e.clientY) });
    c.addEventListener('pointerdown', e => {
      if (e.button || this.bx || !(e.shiftKey || this.boxing) || !this.cb.canBox?.() || this.gizmo?.enabled && this.gizmo.axis) return;
      e.stopImmediatePropagation(); e.preventDefault(); c.focus({ preventScroll: true }); c.setPointerCapture(e.pointerId); this.lookId = (this.lookId || 0) + 1;
      this.bx = { x: e.clientX, y: e.clientY, e, id: e.pointerId, on: false, cache: new Map(), el: null };
    }, true);
    c.addEventListener('pointermove', e => {
      const b = this.bx; if (!b) return; e.stopImmediatePropagation(); b.e = e; if (!b.on && Math.hypot(e.clientX - b.x, e.clientY - b.y) <= 4) return;
      if (!b.on) { b.on = true; this.hover(null); b.el = document.createElement('div'); b.el.className = 'boxsel'; this.el.append(b.el); }
      const r = rect(b), o = this.el.getBoundingClientRect(); Object.assign(b.el.style, { left: r.x0 - o.left + 'px', top: r.y0 - o.top + 'px', width: r.x1 - r.x0 + 'px', height: r.y1 - r.y0 + 'px' });
      if (!raf) raf = requestAnimationFrame(() => { raf = 0; if (this.bx === b) this.cb.boxMove?.(this.inRect(rect(b), b.cache), b.e); });
    }, true);
    c.addEventListener('pointerup', e => {
      const b = this.bx; if (!b || e.button) return; e.stopImmediatePropagation(); b.e = e; this.boxEnd();
      if (b.on) this.cb.boxDone?.(this.inRect(rect(b), b.cache), e); else this.cb.click?.(this.hit(e), e);
    }, true);
    c.addEventListener('pointercancel', () => this.boxCancel(), true); addEventListener('blur', () => this.boxCancel());
  }
  boxEnd() { const b = this.bx; this.bx = null; b.el?.remove(); try { this.renderer.domElement.releasePointerCapture(b.id); } catch { /* 已放開 */ } }
  boxCancel() { if (!this.bx) return false; this.boxEnd(); this.cb.boxDone?.(null); return true; }
  /** 畫面上的方框碰到的零件（被擋住的也算）。cache 記住同一次拖曳的投影結果 */
  inRect(r, cache = new Map()) {
    const o = this.renderer.domElement.getBoundingClientRect(), L = (r.x0 - o.left) / o.width * 2 - 1, R = (r.x1 - o.left) / o.width * 2 - 1, B = 1 - (r.y1 - o.top) / o.height * 2, U = 1 - (r.y0 - o.top) / o.height * 2;
    // 每個頂點的齊次座標與剖面距離；三角形依序以各邊裁切，還有剩就是碰到
    const side = [p => p[0] - L * p[3], p => R * p[3] - p[0], p => p[1] - B * p[3], p => U * p[3] - p[1], p => p[3] - 1e-6, p => p[4]], hit = [];
    const VP = new T.Matrix4().multiplyMatrices(this.cam.projectionMatrix, this.cam.matrixWorldInverse);
    for (const x of this.items) {
      if (!x.mesh || x.ghost || x.kind === 'sketch' || hit.includes(x.id)) continue;
      let q = cache.get(x); if (!q) {
        const a = x.d.g.attributes.position.array, n = a.length / 3, m = VP.clone().multiply(x.g.matrixWorld).elements, w = x.g.matrixWorld.elements, c = this.clip; q = { v: new Float32Array(n * 5), lo: [Infinity, Infinity], hi: [-Infinity, -Infinity] };
        for (let i = 0; i < n; i++) {
          const X = a[i * 3], Y = a[i * 3 + 1], Z = a[i * 3 + 2], k = i * 5; for (let j = 0; j < 4; j++) q.v[k + j] = m[j] * X + m[j + 4] * Y + m[j + 8] * Z + m[j + 12];
          q.v[k + 4] = c ? c.normal.x * (w[0] * X + w[4] * Y + w[8] * Z + w[12]) + c.normal.y * (w[1] * X + w[5] * Y + w[9] * Z + w[13]) + c.normal.z * (w[2] * X + w[6] * Y + w[10] * Z + w[14]) + c.constant : 1;
          if (q.v[k + 3] <= 1e-6) { q.lo = [-Infinity, -Infinity]; q.hi = [Infinity, Infinity]; } else for (let j = 0; j < 2; j++) { const s = q.v[k + j] / q.v[k + 3]; if (s < q.lo[j]) q.lo[j] = s; if (s > q.hi[j]) q.hi[j] = s; }
        }
        cache.set(x, q);
      }
      if (q.lo[0] > R || q.hi[0] < L || q.lo[1] > U || q.hi[1] < B) continue;
      const v = q.v, I = x.d.g.index?.array, n = I ? I.length : v.length / 5, at = i => { const k = (I ? I[i] : i) * 5; return [v[k], v[k + 1], v[k + 2], v[k + 3], v[k + 4]]; };
      tri: for (let i = 0; i < n; i += 3) {
        let P = [at(i), at(i + 1), at(i + 2)];
        for (const f of side) if (P.every(p => f(p) < 0)) continue tri;
        for (const f of side) { const N = []; P.forEach((p, k) => { const g = P[(k + 1) % P.length], a = f(p), b = f(g); if (a >= 0) N.push(p); if (a >= 0 !== b >= 0) { const t = a / (a - b); N.push(p.map((s, j) => s + (g[j] - s) * t)); } }); P = N; if (!P.length) continue tri; }
        hit.push(x.id); break;
      }
    }
    return hit;
  }
  /** 游標處和 hit 這件佔到同一塊空間的零件，各附上最前面的面；第一個是 hit 本身。只是前後擋住或剛好貼著的不算 */
  shared(e, hit) {
    const ms = this.items.filter(x => x.mesh?.visible && !x.ghost && !x.print).map(x => x.mesh), was = ms.map(m => m.material.side), by = new Map(); ms.forEach(m => { m.material.side = T.DoubleSide; }); const hs = this.ray(e).intersectObjects(ms, false); ms.forEach((m, i) => { m.material.side = was[i]; });
    for (const h of hs) { const x = h.object.userData.item; if (!by.has(x)) by.set(x, []); const l = by.get(x); if (!l.length || h.distance - l.at(-1).distance > 1e-3) l.push(h); } // 剛好打在三角形交界會重複算到
    const all = [...by].filter(([, l]) => l.length % 2 === 0).map(([x, l]) => ({ x, l })), group = all.filter(q => q.x.id === hit.item.id), seen = new Set([hit.item.id]), out = [hit];
    const meet = (p, q) => { for (let i = 0; i < p.l.length; i += 2) for (let j = 0; j < q.l.length; j += 2) if (Math.min(p.l[i + 1].distance, q.l[j + 1].distance) - Math.max(p.l[i].distance, q.l[j].distance) > 0.15) return true; return false; };
    for (let i = 0; i < group.length; i++) for (const q of all) if (!group.includes(q) && meet(group[i], q)) { group.push(q); const h = q.l.find(h => !this.clip || this.clip.distanceToPoint(h.point) >= -1e-6); if (h && !seen.has(q.x.id)) { seen.add(q.x.id); out.push({ item: q.x, kind: 'face', i: find(q.x.d.faces, h.faceIndex * 3, 'n'), point: h.point }); } }
    return out;
  }
  /** 游標下由近到遠的所有面（含背面與被擋住的），或所有邊 */
  through(e) {
    const rc = this.ray(e), want = this.pick?.kind, only = this.pick?.id, first = this.front(e), out = first ? [first] : [], seen = new Set(), key = h => `${h.item.id}/${h.item.k}/${h.kind}/${h.i}`;
    const its = this.items.filter(x => (!only || x.id === only) && (!x.ghost || only)), ok = h => !this.clip || this.clip.distanceToPoint(h.point) >= -1e-6; let hs;
    if (want === 'edge') { rc.params.Line.threshold = this.pxSize() * 9; hs = rc.intersectObjects(its.filter(x => x.line?.visible).map(x => x.line), false).filter(ok).map(h => { const it = h.object.userData.item; return { item: it, kind: 'edge', i: find(it.d.edges, h.index / 2, 'segs'), point: h.point }; }); }
    else {
      const ms = its.filter(x => x.mesh?.visible).map(x => x.mesh), was = ms.map(m => m.material.side); ms.forEach(m => { m.material.side = T.DoubleSide; });
      hs = rc.intersectObjects(ms, false).filter(ok).map(h => { const it = h.object.userData.item, i = find(it.d.faces, h.faceIndex * 3, 'n'), p = it.g.worldToLocal(h.point.clone()); return { item: it, kind: 'face', i, point: h.point, hole: it.d.faces[i].t === 'CYLINDER' && h.face.normal.dot(p.sub(new T.Vector3(...it.d.faces[i].c))) < 0 }; });
      ms.forEach((m, i) => { m.material.side = was[i]; });
    }
    if (first) { const same = hs.find(h => key(h) === key(first)); if (same) first.hole = same.hole; seen.add(key(first)); }
    for (const h of hs) if (!seen.has(key(h))) { seen.add(key(h)); out.push(h); }
    return out;
  }
  /** 換成游標下的下一個面；回傳 [第幾個, 共幾個] */
  cycle(step) {
    const e = this.last; if (!e) return null;
    if (!this.deep) { const list = this.through(e); if (!list.length) return null; this.deep = { x: e.clientX, y: e.clientY, list, n: 0 }; }
    const d = this.deep; d.n = (d.n + step + d.list.length) % d.list.length; this.hover(d.list[d.n], true); return [d.n + 1, d.list.length];
  }
  /** 回傳 {item, kind:'face'|'edge', i, point} */
  front(e) {
    const rc = this.ray(e), want = this.pick?.kind, only = this.pick?.id;
    const its = this.items.filter(x => !only || x.id === only), ok = h => !this.clip || this.clip.distanceToPoint(h.point) >= -1e-6;
    const fh = rc.intersectObjects(its.filter(x => x.mesh?.visible && (!x.ghost || only)).map(x => x.mesh), false).find(ok);
    if (want !== 'face') {
      const px = this.pxSize(fh?.point); rc.params.Line.threshold = px * (want === 'edge' ? 9 : 5);
      const lim = (fh ? fh.distance : Infinity) + px * 12;
      const lh = rc.intersectObjects(its.filter(x => x.line?.visible && (!x.ghost || only)).map(x => x.line), false).filter(h => ok(h) && h.distance <= lim);
      // 取離游標最近的邊
      lh.sort((a, b) => rc.ray.distanceSqToPoint(a.point) - rc.ray.distanceSqToPoint(b.point));
      if (lh[0]) { const it = lh[0].object.userData.item; return { item: it, kind: 'edge', i: find(it.d.edges, lh[0].index / 2, 'segs'), point: lh[0].point }; }
      if (want === 'edge') return null;
    }
    if (!fh) return null;
    const it = fh.object.userData.item;
    return { item: it, kind: 'face', i: find(it.d.faces, fh.faceIndex * 3, 'n'), point: fh.point };
  }
  subMesh(x, kind, i, color, opacity = 0.55, width = 4) {
    const m = x.g.matrix; // 共用同一矩陣，運動時標示會跟著走
    if (kind === 'edge') {
      const e = x.d.edges[i], a = x.d.eg.attributes.position.array.slice(e.o * 6, (e.o + e.segs) * 6); if (!a.length) return new T.Group();
      const lm = new LineMaterial({ color, linewidth: width, depthTest: false, transparent: true }); lm.resolution.set(this.el.clientWidth, this.el.clientHeight);
      const l = new LineSegments2(new LineSegmentsGeometry().setPositions(a), lm); l.matrixAutoUpdate = false; l.matrix = m; l.renderOrder = 5; return l;
    }
    const g = new T.BufferGeometry(); g.setAttribute('position', x.d.g.attributes.position); g.setIndex(x.d.g.index); if (kind === 'face') g.setDrawRange(x.d.faces[i].o, x.d.faces[i].n);
    const o = new T.Mesh(g, new T.MeshBasicMaterial({ color, transparent: true, opacity, side: T.DoubleSide, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1, clippingPlanes: this.clip ? [this.clip] : null }));
    o.matrixAutoUpdate = false; o.matrix = m; o.renderOrder = 4; return o;
  }
  /** sels: [{id, sub}]；sub 以 h+i 對應 */
  highlight(sels) {
    this.sels = sels; const main = sels.filter(s => !s.only).map(s => s.id); this.outline(main, main.length ? this.related || [] : []); this.hi.traverse(o => { o.material?.dispose?.(); }); this.hi.clear();
    for (const s of sels) {
      for (const x of this.items) if (x.id === s.id && x.mesh && !s.only) {
        this.hi.add(this.subMesh(x, 'body', 0, 0xf08c2e, 0.2));
        if (x.line) { const l = new T.LineSegments(x.d.eg, new T.LineBasicMaterial({ color: 0xff9a3c, clippingPlanes: this.clip ? [this.clip] : null })); l.matrixAutoUpdate = false; l.matrix = x.g.matrix; l.renderOrder = 4; this.hi.add(l); }
      }
      else if (x.id === s.id && x.kind === 'sketch') x.d.edges.forEach((_, i) => this.hi.add(this.subMesh(x, 'edge', i, 0xffc27d, 1, 3)));
      if (s.sub) { const x = this.items.find(q => q.id === s.id && q.h === s.sub.h) || null; if (x) this.hi.add(this.subMesh(x, s.sub.kind, s.sub.i, 0xff9d3c, 0.6)); }
    }
    this.draw();
  }
  hover(h, thru = !!this.deep) {
    const k = h ? h.item.id + h.item.h + h.kind + h.i + thru : '', cur = !h ? '' : this.cb.canDrag?.(h) ? 'move' : 'pointer'; if (k === this.hoverKey && cur === this.cur) return; this.cur = cur; this.renderer.domElement.style.cursor = cur; if (k === this.hoverKey) return; this.hoverKey = k;
    if (this.hovered) { this.scene.remove(this.hovered); this.hovered.material?.dispose?.(); this.hovered = null; }
    if (h && h.item.kind !== 'sketch') { this.hovered = this.subMesh(h.item, h.kind, h.i, 0x6fb6ff, thru ? 0.6 : 0.32, 3); if (thru) { this.hovered.material.depthTest = false; this.hovered.renderOrder = 8; } this.scene.add(this.hovered); }
    this.cb.hover?.(h); this.draw();
  }
  setGizmo(mode, matrix, ids) {
    this.gz = mode ? ids : null; const g = this.gizmo;
    if (!mode) { g.detach(); g.enabled = false; g.getHelper().visible = false; this.draw(); return; }
    if (g.dragging) return;
    matrix.decompose(this.proxy.position, this.proxy.quaternion, this.proxy.scale); this.proxy.scale.set(1, 1, 1); this.proxy.updateMatrixWorld(true);
    g.setMode(mode); g.setSpace('world'); g.setTranslationSnap(null); g.setRotationSnap(Math.PI / 36); g.attach(this.proxy); g.enabled = true; g.getHelper().visible = true; this.draw();
  }
  moveLive() {
    if (!this.gz0) return; const d = this.proxy.matrixWorld.clone().multiply(this.gz0.clone().invert());
    for (const x of this.items) if (this.gz?.includes(x.id)) { x.g.matrix.copy(d.clone().multiply(x.m)); }
    this.root.updateMatrixWorld(true); this.highlight(this.sels || []);
  }
  /** 運動姿態：fn(item) 回傳附加的世界變換，或 null 表示原位 */
  pose(fn) {
    for (const x of this.items) { const m = fn(x); m ? x.g.matrix.multiplyMatrices(m, x.m) : x.g.matrix.copy(x.m); x.g.matrixWorldNeedsUpdate = true; }
    this.root.updateMatrixWorld(true); for (const o of [...this.hi.children, this.hovered]) if (o) o.matrixWorldNeedsUpdate = true; this.draw();
  }
  annotate(objs) { this.ann.clear(); objs.forEach(o => this.ann.add(o)); this.draw(); }
  /** 移動時的對齊線；segs 為 [[起點, 終點]...]，空的就清除 */
  guides(segs) {
    if (!segs.length && !this.gl) return; if (this.gl) { this.scene.remove(this.gl); this.gl.geometry.dispose(); this.gl.material.dispose(); this.gl = null; }
    if (segs.length) { this.gl = new LineSegments2(new LineSegmentsGeometry().setPositions(segs.flat(2)), new LineMaterial({ color: 0xff3d9a, linewidth: 2, depthTest: false, transparent: true })); this.gl.material.resolution.set(this.el.clientWidth, this.el.clientHeight); this.gl.renderOrder = 10; this.scene.add(this.gl); }
    this.draw();
  }
  line(a, b, color = 0xf08c2e) {
    const l = new LineSegments2(new LineSegmentsGeometry().setPositions([...a, ...b]), new LineMaterial({ color, linewidth: 2.5, depthTest: false, transparent: true })); l.material.resolution.set(this.el.clientWidth, this.el.clientHeight); l.renderOrder = 9; return l;
  }
  /** 正對著每個面看的平面縮圖（橘色為該面）；q: {item, kind, i, n:朝外的方向, point}。回傳 canvas 陣列 */
  faceShots(list, w = 96, h = 72) {
    if (!list.length) return []; const R = this.renderer, pr = R.getPixelRatio(), k = 2, out = [], done = [], scenes = new Map(); R.setPixelRatio(1); R.setSize(w * k, h * k, false);
    const cam = new T.OrthographicCamera(-1, 1, 1, -1, 0.01, 10), v = new T.Vector3();
    for (const q of list) {
      const own = this.items.filter(x => x.id === q.item.id && x.mesh); let sc = scenes.get(q.item.id);
      if (!sc) {
        sc = new T.Scene(); scenes.set(q.item.id, sc); sc.environment = this.scene.environment; sc.environmentIntensity = this.scene.environmentIntensity; const s = sc.userData.sun = new T.DirectionalLight(0xffffff, 1.6); sc.add(s, s.target);
        for (const x of own) { const g = new T.Group(), m = material(x.color, x.mat), l = new T.LineBasicMaterial({ color: 0x15181c }); g.matrixAutoUpdate = false; g.matrix.copy(x.m); g.add(new T.Mesh(x.d.g, m), new T.LineSegments(x.d.eg, l)); sc.add(g); done.push(m, l); }
      }
      const n = q.n, up = Math.abs(n.z) > 0.9 ? new T.Vector3(0, 1, 0) : new T.Vector3(0, 0, 1), X = new T.Vector3().crossVectors(up, n).normalize(), Y = new T.Vector3().crossVectors(n, X);
      const span = pts => { const b = [Infinity, -Infinity, Infinity, -Infinity]; for (const p of pts) { const a = p.dot(X), c = p.dot(Y); b[0] = Math.min(b[0], a); b[1] = Math.max(b[1], a); b[2] = Math.min(b[2], c); b[3] = Math.max(b[3], c); } return { x: (b[0] + b[1]) / 2, y: (b[2] + b[3]) / 2, s: Math.max((b[1] - b[0]) / 2 * h / w, (b[3] - b[2]) / 2, 0.05) }; };
      const f = q.kind === 'face' ? q.item.d.faces[q.i] : q.item.d.edges[q.i], pts = [], pos = q.kind === 'face' ? q.item.d.g.attributes.position : q.item.d.eg.attributes.position, I = q.kind === 'face' && q.item.d.g.index;
      for (let j = 0, m = q.kind === 'face' ? f.n : f.segs * 2; j < m; j++) { const a = (q.kind === 'face' ? f.o : f.o * 2) + j; pts.push(new T.Vector3().fromBufferAttribute(pos, I ? I.getX(a) : a).applyMatrix4(q.item.m)); }
      const body = []; for (const x of own) if (x.d.bbox) for (let j = 0; j < 8; j++) body.push(new T.Vector3(x.d.bbox[j & 1][0], x.d.bbox[j >> 1 & 1][1], x.d.bbox[j >> 2][2]).applyMatrix4(x.m));
      const a = span(pts), b = span(body), whole = b.s <= a.s * 3.5, c = whole ? b : a, s = (whole ? b.s : a.s * 3.5) * 1.1, top = q.point.dot(n), depth = Math.max(...body.map(p => top - p.dot(n)), 1);
      // 鏡頭就在該面外側一點點，前面擋住的部分不會畫出來
      Object.assign(cam, { left: -s * w / h, right: s * w / h, top: s, bottom: -s, near: 1 - Math.max(0.02, s * 0.01), far: depth * 1.5 + 2 }); cam.up.copy(up); cam.position.copy(X).multiplyScalar(c.x).addScaledVector(Y, c.y).addScaledVector(n, top + 1); cam.lookAt(v.copy(cam.position).sub(n)); cam.updateProjectionMatrix(); cam.updateMatrixWorld(true);
      const sun = sc.userData.sun; sun.position.copy(cam.position).addScaledVector(X, -0.6).addScaledVector(Y, 0.8).addScaledVector(n, 1.5); sun.target.position.copy(cam.position).sub(n); sun.target.updateMatrixWorld();
      const tint = this.subMesh({ ...q.item, g: { matrix: q.item.m } }, q.kind, q.i, 0xff8a1f, q.kind === 'face' ? 0.72 : 1, 6); if (tint.material) { if (tint.material.resolution) tint.material.resolution.set(w * k, h * k); tint.material.clippingPlanes = null; done.push(tint.material); } sc.add(tint);
      R.render(sc, cam); sc.remove(tint); const o = document.createElement('canvas'); o.width = w * k; o.height = h * k; o.getContext('2d').drawImage(R.domElement, 0, 0, w * k, h * k); out.push(o);
    }
    done.forEach(m => m.dispose()); R.setPixelRatio(pr); this.resize(); this.render(); return out;
  }
  /** 不動目前畫面，另外替一組零件拍縮圖，並依實際佔比拉近 */
  async shotOf(items, w = 480, h = 320) {
    const ms = await Promise.all(items.map(i => getMesh(i.h))), sc = new T.Scene(), box = new T.Box3(), pts = [], mats = [];
    sc.environment = this.scene.environment; sc.environmentIntensity = this.scene.environmentIntensity; lights(sc);
    items.forEach((it, i) => {
      const d = ms[i], g = new T.Group(); g.matrixAutoUpdate = false; g.matrix.copy(it.m); sc.add(g);
      if (d.faces.length) { const m = material(it.color, it.mat); mats.push(m); g.add(new T.Mesh(d.g, m)); }
      if (d.eg.attributes.position.count) { const m = new T.LineBasicMaterial({ color: 0x15181c, transparent: true, opacity: 0.6 }); mats.push(m); g.add(new T.LineSegments(d.eg, m)); }
      if (d.bbox) for (let k = 0; k < 8; k++) { const p = new T.Vector3(d.bbox[k & 1][0], d.bbox[k >> 1 & 1][1], d.bbox[k >> 2][2]).applyMatrix4(it.m); pts.push(p); box.expandByPoint(p); }
    });
    if (box.isEmpty()) throw new Error('沒有可顯示的零件');
    const cam = new T.PerspectiveCamera(35, w / h, 0.1, 1e5), c = box.getCenter(new T.Vector3()), r = Math.max(box.getSize(new T.Vector3()).length() / 2, 0.5), dir = new T.Vector3(1, -1.25, 0.85).normalize(); cam.up.set(0, 0, 1);
    const put = d => { cam.position.copy(c).addScaledVector(dir, d); cam.near = d / 100; cam.far = d * 10; cam.lookAt(c); cam.updateProjectionMatrix(); cam.updateMatrixWorld(true); };
    const d0 = r / Math.sin(cam.fov * Math.PI / 360); put(d0);
    put(d0 * Math.min(1, 1.12 * Math.max(...pts.map(p => { const q = p.clone().project(cam); return Math.max(Math.abs(q.x), Math.abs(q.y)); }))));
    const R = this.renderer, pr = R.getPixelRatio(); R.setPixelRatio(1); R.setSize(w, h, false); R.render(sc, cam);
    const url = R.domElement.toDataURL('image/webp', 0.85); R.setPixelRatio(pr); this.resize(); this.render(); mats.forEach(m => m.dispose()); return url;
  }
  shot(w = 480, h = 320, zoom = 1) {
    const hid = [this.grid, this.hi, this.ann, this.gizmo.getHelper()], vis = hid.map(o => o.visible); hid.forEach(o => o.visible = false); if (this.hovered) this.hovered.visible = false;
    const cam = this.persp.clone(), b = this.box(), c = b.isEmpty() ? new T.Vector3() : b.getCenter(new T.Vector3()), r = b.isEmpty() ? 40 : b.getSize(new T.Vector3()).length() / 2;
    cam.aspect = w / h; const d = r / Math.sin(cam.fov * Math.PI / 360) * zoom, dir = this.cam.position.clone().sub(this.orbit.target).normalize(); cam.position.copy(c).add(dir.multiplyScalar(d)); cam.near = d / 100; cam.far = d * 10; cam.lookAt(c); cam.updateProjectionMatrix();
    const R = this.renderer, pr = R.getPixelRatio(); R.setPixelRatio(1); R.setSize(w, h, false); R.render(this.scene, cam);
    const url = R.domElement.toDataURL('image/webp', 0.85); R.setPixelRatio(pr); hid.forEach((o, i) => o.visible = vis[i]); if (this.hovered) this.hovered.visible = true; this.resize(); this.render(); return url;
  }
}
