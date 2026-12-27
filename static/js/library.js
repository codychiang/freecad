import { h, ic, modal, toast, fmt } from './ui.js';
import { apiJson } from './store.js';
import { T, getMesh, material, makeEnv, lights } from './viewport.js';
import { OrbitControls } from '../vendor/three/OrbitControls.js';
import { partGuide } from './wizards.js';

let cat = null, last = { cat: '全部', id: null };
export const catalog = async () => cat ||= await apiJson('library');
export const partSpec = id => cat?.parts.find(p => p.id === id);
export const partDefaults = s => Object.fromEntries(s.params.map(p => [p.key, p.default]));

/** 參數表單：零件庫與屬性面板共用 */
export function partFields(spec, values, onchange) {
  return spec.params.map(q => {
    const v = values[q.key] ?? q.default, id = 'lp-' + q.key;
    if (q.type === 'bool') return h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: !!v, onchange: e => onchange(q.key, e.target.checked) }), q.label);
    if (q.type === 'sel') return h('div', { class: 'fld' }, h('label', { for: id }, q.label), h('select', { id, onchange: e => onchange(q.key, e.target.value) }, q.options.map(o => h('option', { value: o, selected: o === v }, o))));
    const txt = typeof v === 'string' && isNaN(+v);
    return h('div', { class: 'fld' }, h('label', { for: id }, q.label), h('div', { class: 'u' + (txt ? ' fx' : ''), 'data-u': q.int ? '' : 'mm' }, h('input', { type: 'text', id, value: v, title: `範圍 ${q.min}～${q.max}，可輸入變數或算式`, onchange: e => { const t = e.target.value.trim(); if (t) onchange(q.key, isNaN(+t) ? t : +t); else e.target.value = v; } })));
  });
}

export async function openLibrary({ params, onInsert, onWizard }) {
  try { await catalog(); } catch (e) { toast(e.message, 'err'); return; }
  let q = '', spec = null, vals = {}, seq = 0;
  const cats = h('div', { class: 'cats' }), grid = h('div', { class: 'grid' }), pv = h('div', { class: 'pv' }), cap = h('span'), form = h('div', { class: 'form' });
  const ins = h('button', { class: 'btn pri', disabled: true, onclick: () => put(spec) }, ic('plus'), '加入模型');
  const put = s => { if (spec !== s) pick(s); onInsert(spec, vals); m.close(); }; // 點兩下不必等預覽產生
  const search = h('input', { type: 'search', placeholder: '搜尋名稱、規格或標準號', autofocus: true, 'aria-label': '搜尋零件', oninput: e => { q = e.target.value.trim().toLowerCase(); if (q) last.cat = '全部'; draw(); } });
  const m = modal({ title: '標準零件庫', cls: 'lib', head: h('div', { class: 'search' }, ic('search'), search), body: h('div', { class: 'cols' }, cats, grid, h('div', { class: 'det' }, pv, form, h('footer', {}, h('small', { class: 'note' }, '點兩下零件可直接插入'), ins))), onclose: () => { seq++; ctl.dispose(); R.dispose(); R.forceContextLoss(); } });
  const R = new T.WebGLRenderer({ antialias: true, alpha: true }); R.setPixelRatio(Math.min(devicePixelRatio, 2)); R.toneMapping = T.NeutralToneMapping; R.setSize(pv.clientWidth, pv.clientHeight); pv.append(R.domElement, cap);
  const sc = new T.Scene(); sc.environment = makeEnv(R); sc.environmentIntensity = 0.75; lights(sc);
  const cam = new T.PerspectiveCamera(30, pv.clientWidth / pv.clientHeight, 0.1, 1e5); cam.up.set(0, 0, 1); cam.position.set(1, -1.4, 0.9); const ctl = new OrbitControls(cam, R.domElement), g = new T.Group(); sc.add(g); const paint = () => R.render(sc, cam); ctl.addEventListener('change', paint);

  async function preview(refit) {
    const my = ++seq; ins.disabled = true; cap.textContent = '產生中…';
    try {
      const r = await apiJson('rebuild', { doc: { params, nodes: [{ id: 'x', type: 'part', name: 'x', p: { part: spec.id, ...vals } }] }, show: ['x'] }); if (my !== seq) return; const n = r.nodes.x; if (n.error) throw new Error(n.error);
      const ms = await Promise.all(n.parts.map(p => getMesh(p.h))); if (my !== seq) return; g.clear(); const b = new T.Box3();
      ms.forEach((d, i) => { g.add(new T.Mesh(d.g, material(n.parts[i].c)), new T.LineSegments(d.eg, new T.LineBasicMaterial({ color: 0x15181c, transparent: true, opacity: 0.45 }))); b.union(new T.Box3(new T.Vector3(...d.bbox[0]), new T.Vector3(...d.bbox[1]))); });
      const s = b.getSize(new T.Vector3()), c = b.getCenter(new T.Vector3()), dist = s.length() / 2 / Math.sin(cam.fov * Math.PI / 360) * 1.05, dir = refit ? new T.Vector3(1, -1.4, 0.9) : cam.position.clone().sub(ctl.target); ctl.target.copy(c); cam.position.copy(c).add(dir.setLength(dist)); cam.near = dist / 100; cam.far = dist * 20; cam.updateProjectionMatrix(); ctl.update(); paint();
      cap.textContent = `${fmt(s.x, 1)} × ${fmt(s.y, 1)} × ${fmt(s.z, 1)} mm`; ins.disabled = false;
    } catch (e) { if (my === seq) { cap.textContent = ''; g.clear(); paint(); showErr(e.message); } }
  }
  const showErr = t => { form.querySelector('.errbox')?.remove(); if (t) form.prepend(h('div', { class: 'errbox' }, t)); };
  function pick(s) {
    spec = s; last.id = s.id; vals = partDefaults(s); grid.querySelectorAll('.card').forEach(c => c.classList.toggle('on', c.dataset.id === s.id)); fill(); preview(true);
  }
  function fill() {
    const g = partGuide(spec);
    const tipBox = h('div', { class: 'wiz-tip' },
      h('div', {}, h('div', {}, '💡 ' + g.tip), g.catTip && h('div', { style: { marginTop: '4px', opacity: 0.82 } }, g.catTip)),
      g.wizard && onWizard && h('button', { class: 'btn sm', onclick: () => { m.close(); onWizard(g.wizard); } }, ic('spark'), '開啟精靈'),
    );
    form.replaceChildren(h('div', { class: 'sec' }, spec.name, h('div', { class: 'note', style: { fontWeight: 400 } }, [spec.std, spec.cat].filter(Boolean).join('，'))), tipBox, ...partFields(spec, vals, (k, v) => { vals[k] = v; showErr(); preview(false); }));
    if (!spec.params.length) form.append(h('p', { class: 'note' }, '固定尺寸，無可調參數。'));
  }
  function draw() {
    const all = cat.parts.filter(p => !q || q.split(/\s+/).every(w => `${p.name} ${p.std} ${p.tags} ${p.cat} ${p.id} ${p.params.flatMap(x => x.options || []).join(' ')}`.toLowerCase().includes(w)));
    cats.replaceChildren(...['全部', ...cat.categories].map(c => h('button', { class: c === last.cat ? 'on' : '', onclick: () => { last.cat = c; draw(); } }, c, h('span', {}, String(c === '全部' ? all.length : all.filter(p => p.cat === c).length)))));
    const list = all.filter(p => last.cat === '全部' || p.cat === last.cat);
    grid.replaceChildren(...list.map(p => h('button', { class: 'card' + (p.id === spec?.id ? ' on' : ''), 'data-id': p.id, title: `${p.name}：點兩下直接插入模型`, onclick: e => { if (e.detail < 2 || spec !== p) pick(p); }, ondblclick: () => put(p) }, h('img', { src: `thumbs/${p.id}.webp`, alt: '', loading: 'lazy' }), h('b', {}, p.name), h('small', {}, p.std || '\u00a0'))));
    if (!list.length) grid.append(h('p', { class: 'none', style: { gridColumn: '1/-1' } }, `找不到「${q}」。試試螺紋規格（M5）、標準號（ISO 4762）或英文名稱。`));
  }
  draw(); pick(partSpec(last.id) || cat.parts[0]);
}
