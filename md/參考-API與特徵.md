<!-- 由 scripts/make_docs.py 產生，請勿手動修改 -->

# 參考：API 與特徵

## API

請求與回應都是 JSON。錯誤回應為 `{"error": "訊息"}`，狀態碼 400 為使用者可修正的錯誤。

| 方法 | 路徑 | 函式 | 參數 | 說明 |
|---|---|---|---|---|
| GET | `/api/info` | `info` |  |  |
| POST | `/api/rebuild` | `rebuild` | `body: dict` |  |
| POST | `/api/interference` | `interference` | `body: dict` | 顯示中的零件兩兩是否重疊（組裝狀態）。 |
| POST | `/api/automate` | `automate_plan` | `body: dict` | 自動組裝建議：只計算，不存檔。 |
| POST | `/api/automate/stop` | `automate_stop` |  |  |
| POST | `/api/snap` | `automate_snap` | `body: dict` | 拖曳中的物件附近可吸附的位置。 |
| POST | `/api/joints/check` | `joints_check` | `body: dict` | 接合狀況；內部逐對取鎖，不會卡住編輯。 |
| POST | `/api/joints/stop` | `joints_stop` |  |  |
| POST | `/api/joints/fix` | `joints_fix` | `body: dict` |  |
| POST | `/api/joints/mate` | `joints_mate` | `body: dict` |  |
| POST | `/api/joints/attach` | `joints_attach` | `body: dict` |  |
| POST | `/api/joints/apart` | `joints_apart` | `body: dict` |  |
| POST | `/api/joints/solve` | `joints_solve` | `body: dict` |  |
| POST | `/api/print` | `print_layout` | `body: dict` | 列印排版：各零件在列印床上的位置與外購清單。 |
| GET | `/api/progress` | `progress` |  | 目前計算到哪一步；不取鎖，計算中也能回應。 |
| GET | `/api/mesh/{h}` | `mesh` | `h: str` |  |
| POST | `/api/sketch/solve` | `solve` | `body: dict` |  |
| POST | `/api/measure` | `measure` | `body: dict` |  |
| POST | `/api/ref` | `make_ref` | `body: dict` | 把點選的面/邊轉成可在尺寸變更後重新找回的參照。 |
| POST | `/api/match` | `match` | `body: dict` | 參照 → 目前的 (零件序, 面/邊序)，供畫面標示。 |
| GET | `/api/library` | `lib` |  |  |
| POST | `/api/usage` | `usage_add` | `body: dict` | 記錄開啟過的範例／專案與類別次數，只存在本機。body 可含 name、example、cat、clear。 |
| GET | `/api/projects` | `projects` |  |  |
| GET | `/api/thumb/{name}` | `thumb` | `name: str, example: bool = False, gen: bool = False` |  |
| GET | `/api/projects/{name}` | `project_open` | `name: str, example: bool = False, gen: bool = False` |  |
| PUT | `/api/projects/{name}` | `project_save` | `name: str, doc: dict, overwrite: bool = True` |  |
| GET | `/api/history/{name}` | `history` | `name: str, v: str = ""` | 專案的舊版本清單；指定 v 時回傳該版內容。 |
| DELETE | `/api/projects/{name}` | `project_delete` | `name: str` |  |
| GET | `/api/startup-file` | `startup_file` |  | 由檔案總管雙擊 .ecad 啟動時要開啟的專案。 |
| POST | `/api/pack` | `api_pack` | `doc: dict` |  |
| POST | `/api/unpack` | `api_unpack` | `doc: dict` |  |
| GET | `/api/autosave` | `autosave_get` |  |  |
| PUT | `/api/autosave` | `autosave_put` | `doc: dict` |  |
| POST | `/api/import` | `import_file` | `file: UploadFile = File(...)` |  |
| POST | `/api/export` | `export` | `body: dict` |  |
| GET | `/api/ai/config` | `ai_get_config` |  |  |
| PUT | `/api/ai/config` | `ai_put_config` | `body: dict` |  |
| POST | `/api/ai/login` | `ai_login` | `body: dict \| None = None` |  |
| POST | `/api/ai/install` | `ai_install` |  |  |
| GET | `/api/ai/recheck` | `ai_recheck` |  |  |
| POST | `/api/ai/cancel` | `ai_cancel` | `body: dict \| None = None` |  |
| GET | `/api/ai/jobs` | `ai_jobs` |  | 各來源背景生成目前的步驟；不取鎖 |
| POST | `/api/ai/generate` | `ai_generate` | `body: dict): # 設計要數分鐘，不佔用計算鎖；驗證時才各自上鎖 return ai.generate( cat=body.get("cat") or "random", prompt=body.get("prompt") or "", complexity=body.get("complexity") or "high", whole=bool(body.get("whole")), save_example=bool(body.get("save_example")), model=body.get("model"), provider=body.get("provider"), ) @app.post("/api/ai/modify") def ai_modify(body: dict` |  |
| POST | `/api/ai/generate_dual` | `ai_generate_dual` | `body: dict` |  |
| POST | `/api/ai/modify_dual` | `ai_modify_dual` | `body: dict` |  |
| POST | `/api/ai/save_example` | `ai_save_example` | `body: dict` |  |
| POST | `/api/ai/generated/{name}/keep` | `ai_gen_keep` | `name: str` | 把未列入的新生成列入範例 |
| PUT | `/api/ai/generated/{name}/thumb` | `ai_gen_thumb` | `name: str, body: dict, example: bool = False` | 由前端補上縮圖；example 表示生成時已直接列入範例，只補缺少的 |
| DELETE | `/api/ai/generated/{name}` | `ai_gen_delete` | `name: str` |  |

## 特徵類型

後端支援的類型：`box`、`cylinder`、`tube`、`cone`、`sphere`、`torus`、`prism`、`wedge`、`text`、`part`、`import`、`sketch`、`extrude`、`revolve`、`loft`、`sweep`、`fillet`、`chamfer`、`shell`、`hole`、`scale`、`mirror`、`split`、`linear`、`polar`、`fuse`、`cut`、`common`、`group`。

欄位、預設值與顯示條件（`schema.js`）：

```javascript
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
```

## 螺絲孔尺寸

| 規格 | 通孔 | 沉頭孔徑 | 沉頭孔深 | 皿頭孔徑 | 攻牙底孔 |
|---|---|---|---|---|---|
| M2 | 2.4 | 4.4 | 2.2 | 4.4 | 1.6 |
| M2.5 | 2.9 | 5.5 | 2.7 | 5.5 | 2.05 |
| M3 | 3.4 | 6.5 | 3.3 | 6.5 | 2.5 |
| M4 | 4.5 | 8 | 4.4 | 9 | 3.3 |
| M5 | 5.5 | 10 | 5.4 | 11 | 4.2 |
| M6 | 6.6 | 11 | 6.5 | 13 | 5.0 |
| M8 | 9 | 15 | 8.6 | 17 | 6.8 |
| M10 | 11 | 18 | 10.8 | 21 | 8.5 |
| M12 | 13.5 | 20 | 13 | 25 | 10.2 |
| M16 | 17.5 | 26 | 17.5 | 32 | 14.0 |
| M20 | 22 | 33 | 21.5 | 39 | 17.5 |

## 算式函式

`sin`、`cos`、`tan`、`asin`、`acos`、`atan`、`atan2`、`sqrt`、`abs`、`min`、`max`、`round`、`floor`、`ceil`，常數 `pi`。三角函數使用角度。
