// 每種特徵的參數欄位。[鍵, 標籤, 型態, 預設, 額外]
const num = (k, l, d, u = 'mm') => ({ k, l, t: 'num', d, u });
const sel = (k, l, d, o) => ({ k, l, t: 'sel', d, o });
const chk = (k, l, d = false) => ({ k, l, t: 'chk', d });
const when = (f, w) => ({ ...f, w });
const AX = [['XY', 'XY'], ['XZ', 'XZ'], ['YZ', 'YZ']];
const OP = sel('op', '運算', 'new', [['new', '新實體'], ['join', '接合'], ['cut', '切除'], ['intersect', '交集']]);
const EDGES = sel('edges', '套用邊線', 'pick', [['pick', '手動點選'], ['all', '全部'], ['top', '頂面外緣'], ['bottom', '底面外緣'], ['ends', '頂面與底面'], ['vertical', '垂直邊'], ['circle', '圓形邊']]);
export const HOLE_SIZES = ['M2', 'M2.5', 'M3', 'M4', 'M5', 'M6', 'M8', 'M10', 'M12', 'M16', 'M20'];

export const TYPES = {
  box: { n: '方塊', f: [num('l', '長 X', 40), num('w', '寬 Y', 30), num('h', '高 Z', 20)] },
  cylinder: { n: '圓柱', f: [num('d', '直徑', 20), num('h', '高度', 30), num('angle', '角度', 360, '°')] },
  tube: { n: '圓管', f: [num('do', '外徑', 24), num('di', '內徑', 16), num('h', '高度', 30)] },
  cone: { n: '圓錐', f: [num('d1', '底部直徑', 30), num('d2', '頂部直徑', 12), num('h', '高度', 30)] },
  sphere: { n: '球體', f: [num('d', '直徑', 30)] },
  torus: { n: '圓環', f: [num('d1', '環徑', 40), num('d2', '管徑', 8)] },
  prism: { n: '多角柱', f: [num('n', '邊數', 6, ''), num('d', '外接圓直徑', 30), num('h', '高度', 15)] },
  wedge: { n: '楔形', f: [num('l', '底部長', 40), num('t', '頂部長', 0), num('w', '寬度', 20), num('h', '高度', 25)] },
  text: { n: '立體文字', f: [{ k: 'text', l: '文字', t: 'text', d: 'EasyCAD' }, num('size', '字高', 12), num('h', '厚度', 2),
    sel('font', '字型', 'Microsoft JhengHei', [['Microsoft JhengHei', '微軟正黑體'], ['Arial', 'Arial'], ['Consolas', 'Consolas'], ['Times New Roman', 'Times'], ['Impact', 'Impact']])] },
  part: { n: '標準件', f: [] },
  import: { n: '匯入模型', f: [] },
  sketch: { n: '草圖', noPlace: true, f: [sel('plane', '平面', 'XY', [...AX, ['face', '模型表面']]), num('offset', '偏移', 0)] },
  extrude: { n: '擠出', feat: 1, f: [OP, when(sel('extent', '範圍', 'blind', [['blind', '指定高度'], ['through', '完全貫穿']]), p => (p.op || 'new') !== 'new'), when(num('height', '高度', 10), p => !(p.extent === 'through' && (p.op || 'new') !== 'new')),
    num('taper', '拔模角', 0, '°'), chk('reverse', '反向'), when(chk('both', '對稱兩側'), p => p.extent !== 'through')] },
  revolve: { n: '旋轉', feat: 1, f: [OP, sel('axis', '旋轉軸', 'y', [['y', '草圖 Y 軸'], ['x', '草圖 X 軸'], ['line', '草圖線段']]), when({ k: 'line', l: '線段', t: 'skline' }, p => p.axis === 'line'), num('angle', '角度', 360, '°')] },
  loft: { n: '放樣', f: [chk('ruled', '直紋面（不平滑）')] },
  sweep: { n: '掃掠', f: [chk('align', '輪廓自動對齊路徑起點', true)] },
  fillet: { n: '圓角', feat: 1, f: [num('r', '半徑', 2), EDGES, when({ k: 'refs', l: '邊線', t: 'pick', kind: 'edge', multi: true }, p => (p.edges || 'pick') === 'pick')] },
  chamfer: { n: '倒角', feat: 1, f: [num('dist', '距離', 1), EDGES, when({ k: 'refs', l: '邊線', t: 'pick', kind: 'edge', multi: true }, p => (p.edges || 'pick') === 'pick')] },
  shell: { n: '薄殼', feat: 1, f: [num('thickness', '厚度', 2), { k: 'refs', l: '開口面', t: 'pick', kind: 'face', multi: true }, chk('outward', '向外加厚')] },
  hole: { n: '鑽孔', feat: 1, f: [sel('kind', '型式', 'simple', [['simple', '通過孔'], ['cbore', '沉頭孔（圓柱頭）'], ['csink', '皿頭孔（沉頭）'], ['tapped', '攻牙底孔']]), sel('size', '螺絲規格', 'M5', [...HOLE_SIZES.map(s => [s, s]), ['custom', '自訂直徑']]),
    when(num('d', '直徑', 5), p => p.size === 'custom'), sel('extent', '深度', 'through', [['through', '貫穿'], ['blind', '指定深度']]), when(num('depth', '孔深', 10), p => p.extent === 'blind'),
    { k: 'ref', l: '鑽孔面', t: 'pick', kind: 'face' }, { k: 'points', l: '孔位', t: 'points' }] },
  split: { n: '分割', feat: 1, f: [sel('plane', '切割平面', 'XY', AX), num('offset', '位置', 0), sel('keep', '保留', 'pos', [['pos', '正向側'], ['neg', '負向側']])] },
  scale: { n: '縮放', feat: 1, f: [num('sx', 'X 比例', 1, '×'), num('sy', 'Y 比例', 1, '×'), num('sz', 'Z 比例', 1, '×')] },
  mirror: { n: '鏡射', feat: 1, f: [sel('plane', '鏡射平面', 'YZ', AX), num('offset', '平面位置', 0), chk('copy', '保留原件', true)] },
  linear: { n: '線性陣列', feat: 1, f: [num('nx', 'X 數量', 3, ''), num('dx', 'X 間距', 30), num('ny', 'Y 數量', 1, ''), num('dy', 'Y 間距', 30), num('nz', 'Z 數量', 1, ''), num('dz', 'Z 間距', 30), chk('center', '以原件為中心'), chk('merge', '合併相交實體', true)] },
  polar: { n: '環形陣列', feat: 1, f: [num('count', '數量', 6, ''), num('angle', '總角度', 360, '°'), sel('axis', '旋轉軸', 'z', [['z', 'Z 軸'], ['x', 'X 軸'], ['y', 'Y 軸']]), num('cx', '中心 X', 0), num('cy', '中心 Y', 0), num('cz', '中心 Z', 0), chk('merge', '合併相交實體', true)] },
  fuse: { n: '聯集', f: [] }, cut: { n: '差集', f: [] }, common: { n: '交集', f: [] }, group: { n: '群組', f: [] },
};

export const MATERIALS = {
  '': { n: '未指定', rho: 1, m: 0.15, r: 0.5 },
  pla: { n: 'PLA', rho: 1.24, m: 0, r: 0.55 }, petg: { n: 'PETG', rho: 1.27, m: 0, r: 0.35 }, abs: { n: 'ABS', rho: 1.04, m: 0, r: 0.6 }, nylon: { n: '尼龍 PA12', rho: 1.01, m: 0, r: 0.7 }, tpu: { n: 'TPU', rho: 1.21, m: 0, r: 0.75 }, pom: { n: 'POM', rho: 1.41, m: 0, r: 0.4 },
  aluminum: { n: '鋁 6061', rho: 2.7, m: 0.85, r: 0.38 }, steel: { n: '碳鋼', rho: 7.85, m: 0.9, r: 0.42 }, stainless: { n: '不鏽鋼 304', rho: 8.0, m: 0.95, r: 0.28 }, brass: { n: '黃銅', rho: 8.5, m: 0.95, r: 0.3 }, copper: { n: '紅銅', rho: 8.96, m: 0.95, r: 0.3 }, titanium: { n: '鈦', rho: 4.43, m: 0.9, r: 0.45 },
  wood: { n: '木材', rho: 0.65, m: 0, r: 0.85 },
};
export const SWATCHES = ['#9aa7b8', '#d3d8de', '#2b3038', '#d2453c', '#ee7b30', '#e8b93a', '#4f9d69', '#2a9d9a', '#2f6fdb', '#7a5cc7', '#cfa64a', '#f2efe8'];
export const defaults = type => Object.fromEntries(TYPES[type].f.filter(f => f.d !== undefined).map(f => [f.k, f.d]));
