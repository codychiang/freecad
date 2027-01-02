// 全功能引導系統：特徵屬性即時引導卡、停用工具點擊引導、2D草圖即時步驟提示、面板小幫手、AI提示詞範本與8步聚光燈互動導覽
import { h, ic, toast, modal } from './ui.js';
import { S, commit } from './store.js';
import { partGuide } from './wizards.js';

// ================= 1. 每一種特徵與狀態的右側面板即時操作引導 =================
export const FEATURE_GUIDES = {
  project: {
    title: '專案與列印方式引導',
    tip: '未選取任何物件時，這裡設定整份專案的說明與「列印方式」：要分開印再組裝選「拆件獨立排版」；多頭印表機一次印出免組裝可動機構選「一體原位列印」。',
    act: { label: '🧭 8 步介面導覽', run: ctx => startTour(ctx) },
  },
  multi: {
    title: '多物件布林與對齊引導',
    tip: '已按住 Ctrl 複選多個物件！點「聯集」合併成一體；點「差集」會以第 1 個選取的為主體、減去其餘物件；下方可一鍵對齊、等距分佈或批次改共同尺寸。',
  },
  box: { title: '方塊建模提示', tip: '底面中心預設在 Z=0 往上長。所有尺寸欄都能填變數或算式（如 寬/2 + 5），也可在欄位標籤上左右拖曳即時調值！' },
  cylinder: { title: '圓柱建模提示', tip: '底面中心在 Z=0；將「角度」設為小於 360°（如 180° 或 90°）可直接做出半圓柱或扇形塊。' },
  tube: { title: '圓管建模提示', tip: '「外徑」必須大於「內徑」。適合做套筒、襯套、管道或圓環外殼。' },
  cone: { title: '圓錐／圓台提示', tip: '「頂部直徑」填 0 為尖頂圓錐；填大於 0 則為平頂圓台（如漏斗、轉接頭）。' },
  sphere: { title: '球體提示', tip: '球心預設在原點 (0,0,0)（下半球在 Z<0），需要貼齊地面可點下方「放到地面」。' },
  torus: { title: '圓環提示', tip: '「環徑」為中心圓直徑、「管徑」為截面粗細，適合做 O 型環、握把外圈或吊環。' },
  prism: { title: '多角柱提示', tip: '「邊數」填 3 為三角柱、6 為六角柱（螺帽／扳手孔）、8 為八角柱。' },
  wedge: { title: '楔形提示', tip: '適合做斜坡、門擋、補強三角肋或導風斜面。' },
  text: {
    title: '立體文字提示',
    tip: '可選微軟正黑體輸出中文！若想自動置中貼在某個零件頂面做凸字或凹刻，建議點右側「文字浮雕精靈」。',
    act: { label: '🔤 文字浮雕精靈', wiz: 'text' },
  },
  sketch: {
    title: '2D 草圖引導',
    tip: '草圖是 3D 造型的地基：點「編輯草圖」畫出封閉輪廓後，點上方「擠出（E）」長出厚度，或點「旋轉」繞軸轉成圓筒／花瓶。',
  },
  extrude: {
    title: '擠出特徵引導',
    tip: '將「運算」改為「切除」並把「範圍」設為「完全貫穿」，即可用草圖在目標實體上挖出任意形狀的孔槽！「拔模角」可做出斜壁方便脫模。',
  },
  revolve: {
    title: '旋轉特徵引導',
    tip: '將 2D 輪廓繞草圖 X 軸、Y 軸或指定線段旋轉成形（適合杯子、輪子、皮帶輪）。注意草圖輪廓不可跨越旋轉軸線！也可用精靈一鍵建立半剖面草圖＋旋轉體。',
    act: { label: '🔺 旋轉車削精靈', wiz: 'revolve' },
  },
  loft: {
    title: '放樣（Loft）引導',
    tip: '在兩個以上不同高度的草圖輪廓之間平滑過渡（例如方口轉圓口）。可在「來源」調整草圖順序，或用「放樣精靈」自動建雙草圖！',
    act: { label: '🌪️ 放樣精靈', wiz: 'loft' },
  },
  sweep: {
    title: '掃掠（Sweep）引導',
    tip: '第 1 個來源為「截面草圖」、第 2 個來源為「連續路徑草圖」。勾選「自動對齊路徑起點」即可輕鬆掃出彎管或把手！',
    act: { label: '〰️ 掃掠精靈', wiz: 'sweep' },
  },
  fillet: {
    title: '圓角引導',
    tip: '柔化銳利邊緣並提升 3D 列印強度。可把「套用邊線」改為「垂直邊」或「頂面外緣」免手動點選；若出現錯誤代表半徑超過邊長一半，請調小半徑。',
  },
  chamfer: {
    title: '倒角引導',
    tip: '切出 45° 斜角。底面外緣加 0.6～1 mm 倒角可消除 3D 列印第一層「象腳效應」，頂孔加倒角方便螺絲或插銷導入！',
  },
  shell: {
    title: '薄殼挖空引導',
    tip: '點「開口面 → 點選…」再點 3D 模型的頂面（可複選多個面做穿通管），即可把實心塊挖空並保留均勻壁厚！',
  },
  hole: {
    title: '標準鑽孔引導',
    tip: '自動依 M2～M20 螺絲規格鑽出通過孔、沉頭孔或攻牙底孔。點「在面上點選」可直接在平面上連點多個孔位，或用精靈自動排矩形／圓周孔並配螺絲！',
    act: { label: '🔩 螺絲開孔精靈', wiz: 'bolt' },
  },
  split: {
    title: '平面分割引導',
    tip: '沿 XY / XZ / YZ 平面把太大的零件切開，方便平放免支撐列印。「保留」可切換要留正向側或負向側（Ctrl+D 複製一份再切換即可得到上下兩半）。',
  },
  scale: { title: '縮放引導', tip: '可三軸等比或單軸拉伸縮放（例如把 Z 比例設 1.5 拉高模型）。' },
  mirror: { title: '鏡射引導', tip: '勾選「保留原件」即可一次做出左右或前後對稱的雙邊結構（如左右履帶、雙耳支架）。' },
  linear: { title: '線性陣列引導', tip: '沿 X / Y / Z 方向等距複製多份；若陣列單元彼此重疊，勾選「合併相交實體」會自動融合成單一零件。' },
  polar: { title: '環形陣列引導', tip: '繞中心軸旋轉複製（如輪輻、法蘭螺絲孔、行星齒輪組）。' },
  fuse: { title: '布林聯集（合併）引導', tip: '把多個相交的實體融合成單一零件。若要單一無縫實體，兩物件之間建議重疊至少 0.1 mm。' },
  cut: {
    title: '布林差集（切除）引導',
    tip: '「來源」清單的第 1 項是保留的「主體」，後面各項都是被減掉的「刀具」。若切反了，點下方來源清單旁的箭頭即可交換主體與刀具！',
    act: { label: '🧱 散熱開孔精靈', wiz: 'vent' },
  },
  common: { title: '布林交集引導', tip: '只保留兩個實體互相重疊的共同區域，適合快速裁切出複合輪廓。' },
  group: { title: '群組組件引導', tip: '把多個零件打包成一個群組方便一起移動、旋轉或設定運動，且各自仍保留原本顏色與獨立實體（雙擊 3D 畫面可深入選取子零件）。' },
  import: { title: '外部模型匯入引導', tip: '已匯入外部網格／STEP 實體！你仍可對它做移動、縮放、平面分割，或用方塊／圓柱對它做「差集」開孔與「聯集」加底座。' },
};

let hideGuide = false;
try { hideGuide = localStorage.getItem('ecad_hide_fguide') === '1'; } catch { /* 忽略 */ }

export function featureGuideBox(key, ctx, partSpecObj = null) {
  let g = FEATURE_GUIDES[key];
  if (key === 'part' && partSpecObj) {
    const pg = partGuide(partSpecObj);
    g = {
      title: `零件引導：${partSpecObj.name}`,
      tip: pg.tip,
      act: pg.wizard ? { label: '✨ 開啟對應精靈', wiz: pg.wizard } : null,
    };
  }
  if (!g) return null;
  const box = h('div', { class: 'fguide' + (hideGuide ? ' fold' : '') });
  const paint = () => {
    if (hideGuide) {
      box.className = 'fguide fold';
      box.replaceChildren(
        h('button', { class: 'fg-toggle', onclick: () => { hideGuide = false; try { localStorage.setItem('ecad_hide_fguide', '0'); } catch {} paint(); } }, '💡 顯示操作引導：' + g.title),
      );
      return;
    }
    box.className = 'fguide';
    box.replaceChildren(...[
      h('div', { class: 'fg-head' },
        h('b', {}, '💡 ' + g.title),
        h('button', { class: 'lnk', title: '收合引導提示', onclick: () => { hideGuide = true; try { localStorage.setItem('ecad_hide_fguide', '1'); } catch {} paint(); } }, '收合'),
      ),
      h('div', { class: 'fg-body' }, g.tip),
      g.act && h('div', { class: 'acts', style: { marginTop: '6px', marginBottom: 0 } },
        h('button', { class: 'btn sm', onclick: () => g.act.wiz ? ctx.openWizard(g.act.wiz) : g.act.run(ctx) }, g.act.label)),
    ].filter(Boolean));
  };
  paint();
  return box;
}

// ================= 2. 工具列無法直接執行時的智慧引導 =================
export function explainUnavailableTool(id, ctx) {
  const MSG = {
    fillet: ['「圓角」需要先有一個 3D 實體：先放一個方塊／圓柱（或畫草圖擠出），再點圓角。', '方塊示範', () => ctx.cmd.box()],
    chamfer: ['「倒角」需要先有一個 3D 實體：先建立一個零件，再點倒角消除銳邊。', '方塊示範', () => ctx.cmd.box()],
    shell: ['「薄殼」可將實心塊挖空成盒子：請先建立一個方塊或圓柱，再點薄殼並點選頂面。', '外殼盒精靈', () => ctx.openWizard('enclosure')],
    hole: ['「鑽孔」需要在現有實體平面上打孔：請先建立一個實體，或直接開啟「螺絲開孔精靈」。', '螺絲開孔精靈', () => ctx.openWizard('bolt')],
    split: ['「分割」可把現有實體沿平面切開：請先建立或開啟一個模型。', null, null],
    scale: ['「縮放」用於調整現有實體的比例：請先建立或選取一個實體。', null, null],
    linear: ['「線性陣列」可把現有實體排成一排或矩陣：請先建立一個實體。', null, null],
    polar: ['「環形陣列」可把現有實體繞軸旋轉複製一圈：請先建立一個實體。', null, null],
    mirror: ['「鏡射」可複製出左右／前後對稱件：請先建立一個實體。', null, null],
    group: ['「群組」可把多個零件打包在一起移動或設定運動：請先建立實體。', null, null],
    fuse: ['「聯集」需要至少 2 個獨立實體：請按住 Ctrl 點選兩個相交的零件再合併。', null, null],
    cut: ['「差集」需要至少 2 個獨立實體：按住 Ctrl 先選「要保留的主體」、再選「要切掉的刀具」。', '散熱開孔精靈', () => ctx.openWizard('vent')],
    common: ['「交集」需要至少 2 個重疊的獨立實體：按住 Ctrl 複選兩個物件後保留重疊區。', null, null],
    common2: ['「組裝檢查（C）」需要先有零件，會標出已接合、沒貼平、互相穿入與超出列印床的地方。', '齒輪精靈示範', () => ctx.openWizard('gear')],
    attach: ['「貼附」可把零件精準貼到另一個零件的面或圓孔上：請先建立並選取一個零件。', '開啟零件庫', () => ctx.cmd.library()],
    measure: ['「量測（M）」需要先有模型，依序點選兩個面或邊即可測最短距離、圓心距與夾角。', null, null],
    section: ['「剖面」需要先有模型，可沿 X / Y / Z 切開檢查內部卡扣與防脫間隙。', null, null],
    loft: ['「放樣」需要選取 2 個不同高度的草圖輪廓平滑過渡；也可以直接用「放樣精靈」一鍵自動建立！', '放樣精靈', () => ctx.openWizard('loft')],
    sweep: ['「掃掠」需要選取 2 個草圖（第 1 個截面、第 2 個路徑）；也可以直接用「掃掠精靈」一鍵建立彎管／把手！', '掃掠精靈', () => ctx.openWizard('sweep')],
  };
  const m = MSG[id];
  if (!m) return;
  toast(m[0], undefined, m[1] ? { label: m[1], run: m[2] } : undefined);
}

// ================= 3. 2D 草圖編輯器即時步驟引導 =================
const SK_TOOL_TIPS = {
  select: '【選取／拖曳 (V)】點選線或點（按住 Shift 複選）後可套用上方幾何約束；直接拖曳端點可測試自由度，雙擊尺寸數字可改算式。',
  line: '【連續線 (L)】點擊起點後可直接敲數字鍵輸入「長度（Tab 切角度）」！點回起點自動封閉；Esc 或雙擊結束折線。',
  rect: '【矩形 (R)】點第一個角點後，移動滑鼠可直接敲數字鍵輸入「寬（Tab 切高）＋Enter」自動畫出並標好尺寸！',
  crect: '【中心矩形】先點中心點，移動滑鼠可直接敲數字鍵輸入「寬（Tab 切高）＋Enter」畫出對稱矩形！',
  circle: '【圓 (C)】先點圓心，移動滑鼠可直接敲數字鍵輸入「直徑 ø ＋Enter」自動畫圓並上尺寸約束！',
  arc: '【三點弧 (A)】依序點擊「起點 → 終點 → 弧上經過點」畫出圓弧。',
  slot: '【長圓孔】依序點擊「左圓心 → 右圓心 → 外擴寬度」一次畫出腰型滑槽孔！',
  polygon: '【正多邊形】上方可改邊數（如 6＝六角形），點中心後可直接敲數字鍵輸入「外接半徑＋Enter」。',
  corner: '【草圖圓角 (F)】上方設定半徑後，直接點擊兩條線相交的「頂點」即可倒出相切圓弧角。',
  dim: '【標註尺寸 (D)】點一條線標長度、點圓標直徑、依序點兩點標距離（可選斜距／水平／垂直）、點兩條斜線標夾角！尺寸支援設計變數算式。',
};

export function sketchLiveGuide(tool, sel, entities) {
  if (tool === 'select' && sel.length > 0) {
    const es = sel.filter(s => s.t === 'e').map(s => entities.find(e => e.id === s.id)).filter(Boolean);
    const ps = sel.filter(s => s.t === 'p');
    if (es.length === 1 && !ps.length) {
      if (es[0].type === 'line') return '💡 已選 1 條線段：可點上方「水平 (H)」、「垂直 (I)」、「切換輔助線 (X)」，或按 D 標註長度。';
      if (es[0].type === 'circle' || es[0].type === 'arc') return '💡 已選圓／弧：按 D 可標註直徑或半徑，或按住 Shift 再選一個圓設「同心 ◎」／「等徑 =」。';
    }
    if (es.length === 2 && !ps.length) {
      const types = es.map(e => e.type).sort().join('+');
      if (types === 'line+line') return '💡 已選 2 條線段：可點「平行 ∥」、「互相垂直 ⊥」、「等長 =」，或按 D 標註兩線夾角／平行間距！';
      if (types.includes('circle') || types.includes('arc')) return '💡 已選 2 個物件：可點上方「相切 (T)」、「同心 ◎」或「等徑 =」！';
    }
    if (ps.length === 2 && !es.length) return '💡 已選 2 個端點：可點「重合 ●」接起來、「水平 (H)」、「垂直 (I)」，或按 D 標註距離！';
    if (ps.length === 1 && es.length === 1) return '💡 已選 1 點＋1 線：可點「點在線上 ✕」或「中點 M」對齊到線段正中央！';
  }
  return '💡 ' + (SK_TOOL_TIPS[tool] || SK_TOOL_TIPS.select);
}

export function sketchHelpModal() {
  modal({
    title: '✏️ 2D 草圖快速上手指南',
    cls: 'help',
    body: h('div', { class: 'body guide' },
      h('div', { class: 'gsec' }, h('h4', {}, '1. 畫出封閉輪廓才能長出 3D 實體'), h('ul', {},
        h('li', {}, '用「矩形 (R)」、「圓 (C)」、「長圓孔」或頭尾相接的「連續線 (L)」圍出封閉區域（右下角顯示「輪廓封閉」）。'),
        h('li', {}, '在大輪廓裡面再畫小圓（例如矩形內畫 4 個圓），擠出時會自動變成「帶 4 個孔的板子」！'),
        h('li', {}, '不想參與擠出的對齊參考線，選取後按 X 切換為「虛線輔助線」。'))),
      h('div', { class: 'gsec' }, h('h4', {}, '2. 幾何約束與參數化尺寸（D）'), h('ul', {},
        h('li', {}, '按住 Shift 點選兩個圖元，上方會自動亮起可用的約束（水平、垂直、平行、相切、同心、等長、中點）。'),
        h('li', {}, '按 D 進入標註尺寸：點線標長度、點圓標直徑、點兩線標夾角；數值可填設計變數（如 寬度 - 10）。'))),
      h('div', { class: 'gsec' }, h('h4', {}, '3. 完成後下一步'), h('ul', {},
        h('li', {}, '按右上角「完成草圖（或 Enter）」，再點工具列「擠出 (E)」長出厚度／挖孔，或點「旋轉」繞軸成形！')))),
  });
}

// ================= 4. 左側面板（模型樹／圖層／設計變數）小幫手 =================
export function panelGuideModal(which) {
  if (which === 'vars') {
    const m = modal({
      title: '📐 設計變數與算式引導',
      cls: 'help',
      body: h('div', { class: 'body guide' },
        h('p', { class: 'note', style: { marginTop: 0 } }, '把常用尺寸（如「長度」、「壁厚」、「間隙」）設成變數後，任何零件的尺寸、位置、轉速比都能寫算式連動！'),
        h('div', { class: 'gsec' }, h('h4', {}, '常用算式寫法範例'), h('ul', {},
          h('li', {}, '四則運算：外長 - 2*壁厚、軸徑 + 2*間隙'),
          h('li', {}, '齒輪中心距：模數 * (主動齒 + 從動齒) / 2、轉速比：-主動齒 / 從動齒'),
          h('li', {}, '角度制三角函數：cos(30)*半徑、sin(45)*斜邊、sqrt(a*a + b*b)'))),
        h('div', { class: 'gsec' }, h('h4', {}, '小技巧'), h('ul', {},
          h('li', {}, '在變數右側數值上「按住滑鼠左右拖曳」可即時看到 3D 模型跟著縮放！'),
          h('li', {}, '修改變數名稱時，專案內所有引用它的算式都會自動同步改名。'),
          h('li', {}, '點「尺寸方案」圖示可儲存多組規格（例如 S 號／M 號／L 號）一鍵切換。'))),
        h('div', { class: 'acts', style: { justifyContent: 'flex-end' } },
          h('button', { class: 'btn pri', onclick: () => {
            commit(d => {
              for (const [n, v] of [['長度', 60], ['寬度', 40], ['壁厚', 2.4], ['間隙', 0.3]]) {
                if (!d.params.some(p => p.name === n)) d.params.push({ name: n, expr: v });
              }
            });
            m.close();
            toast('已加入「長度、寬度、壁厚、間隙」4 個常用設計變數！', 'ok');
          } }, ic('plus'), '一鍵加入常用示範變數'))),
    });
    return;
  }
  if (which === 'layers') {
    modal({
      title: '🗂️ 圖層（Layers）分類管理引導',
      cls: 'help',
      body: h('div', { class: 'body guide' },
        h('ul', {},
          h('li', {}, '按 + 新增圖層（如「底盤」、「外殼上蓋」、「內部齒輪」），雙擊名稱可改名、點色塊可換代表色。'),
          h('li', {}, '點選某個圖層列設為「作用中」，接下來新建的零件都會自動歸入該層；也可在右側屬性隨時改圖層。'),
          h('li', {}, '點「眼睛」一鍵隱藏外殼檢查內部機構；點「鎖頭」鎖定底盤防止誤選；右鍵圖層可「隔離（只顯示此層）」。'),
          h('li', {}, '懶得手動分？打開上方「精靈工具 → 一鍵分色＋自動建圖層」就能瞬間幫所有零件分好圖層！'))),
    });
    return;
  }
  modal({
    title: '🌳 模型樹操作引導',
    cls: 'help',
    body: h('div', { class: 'body guide' },
      h('ul', {},
        h('li', {}, '最外層（未縮排）的是畫面上實際顯示與列印的「頂層零件」；點最外層零件即可在右側最下方設定「運動」動畫！'),
        h('li', {}, '點左側小箭頭 ▸ 可展開聯集／差集／圓角裡面的歷史子特徵與草圖，點選子特徵會在 3D 畫面以半透明顯示，隨時可回頭改尺寸！'),
        h('li', {}, '雙擊名稱（或按 F2）可重新命名；按住 Ctrl 點多列可複選做聯集／差集／對齊；右鍵有複製、隔離與刪除選單。'))),
  });
}

// ================= 5. AI 設計靈感快速填入晶片 =================
export const AI_GEN_TEMPLATES = [
  ['⚙️ 雙級行星減速機', '齒輪機構', '設計一個含太陽輪、3顆行星輪、行星架與固定外齒環的展示座，附完整公自轉運動動畫'],
  ['🦾 可動機械夾爪', '可動玩具', '設計一個由旋鈕齒輪同步驅動左右雙指開合的平行機械夾爪，附開合擺動動畫'],
  ['📦 樹莓派散熱外殼', '電子創客', '設計含四角螺絲柱、蜂巢散熱頂蓋、側面連接埠開口與壁掛安裝耳的分層外殼'],
  ['🚜 一體列印工程車', '可動玩具', '設計有4顆可轉動車輪與可上下擺動前鏟斗的迷你推土機，關節保留 0.35mm 防脫間隙'],
];

export const AI_MOD_TEMPLATES = [
  '幫所有會咬合或活動的零件加上正確的旋轉／往復運動（motion）',
  '在底部加上一塊厚 4mm、四角有 M4 安裝孔的圓角固定底座',
  '把所有外露銳利垂直邊加上圓角美化，並幫不同零件分色與建立圖層',
  '調整所有活動關節間隙為 0.35mm，方便一體原位列印不黏死',
];

// ================= 7. 輸出格式挑選引導與錯誤智慧排錯建議 =================
export const EXPORT_FORMAT_TIPS = {
  '3mf': '💡 3D 列印首選（Bambu Studio / OrcaSlicer）：完整保留多色耗材配方、零件名稱與 P3C 第 7 卷 PETG 零間隙支撐設定。',
  blend: '💡 Blender 動畫專案：自動把 EasyCAD 設定的「運動」轉成 24 fps 關鍵影格動畫，並附材質、燈光與攝影機！',
  step: '💡 工業 CAD 精確曲面（FreeCAD / Fusion / SolidWorks / CNC 加工）：保留真實圓弧與 NURBS 幾何，非三角網格近似。',
  stl: '💡 通用單色切片網格：相容所有切片軟體；選「列印排版」且有多顆零件時會自動打包成 .zip。',
  glb: '💡 網頁 3D 與簡報展示（PowerPoint / Web / AR）：單檔內嵌色彩與材質，自動轉為公尺單位與 Y 軸朝上。',
  obj: '💡 傳統多邊形網格交換：附材質顏色資訊，適合匯入一般 3D 繪圖或渲染軟體。',
};

export function diagnoseError(err, nodeType) {
  if (!err) return '';
  const s = String(err);
  if (/尚未選取/.test(s)) return '💡 排錯建議：請點下方「點選…」在 3D 模型上點擊目標邊或面，或將「套用邊線」改為「垂直邊／頂面外緣」即可免手動點選。';
  if (/圓角|fillet/i.test(s) || nodeType === 'fillet') return '💡 排錯建議：圓角半徑不可大於或等於相鄰邊厚的一半；請把「半徑」調小（例如 0.8 或 1.5），或將「套用邊線」改為「垂直邊」。';
  if (/倒角|chamfer/i.test(s) || nodeType === 'chamfer') return '💡 排錯建議：倒角距離過大導致面消失，請調小「距離」（例如 0.5～1 mm）。';
  if (/薄殼|shell|開口/i.test(s) || nodeType === 'shell') return '💡 排錯建議：請點「開口面 → 點選…」在 3D 模型上點選要挖開的平面，並確認「厚度」小於零件最小寬度的一半。';
  if (/切除後|沒有產生實體|完全切|empty/i.test(s) || nodeType === 'cut') return '💡 排錯建議：刀具可能把主體完全切光，或主體／刀具順序反了！請檢查下方「主體與刀具」第 1 項是否為要保留的主體。';
  if (/草圖|封閉|開放|輪廓/i.test(s) || nodeType === 'extrude') return '💡 排錯建議：擠出／旋轉需要「封閉輪廓」草圖；請點「編輯草圖」確認右下角顯示「輪廓封閉」，並將參考線按 X 設為輔助線。';
  if (/旋轉軸|跨越/i.test(s) || nodeType === 'revolve') return '💡 排錯建議：旋轉草圖的所有線段都必須位在旋轉軸的同一側（例如 X >= 0），不可穿過旋轉軸線。';
  if (/未知變數|算式|名稱|語法|Expr/i.test(s)) return '💡 排錯建議：算式中引用了不存在的變數名稱或括號未閉合；請核對左下角「設計變數」清單的名稱拼寫。';
  if (/回到起點|幾圈重複/i.test(s)) return '💡 排錯建議：公式運動（path）在最後一圈結束時位置與角度必須回到 t=0 起點，請調整「幾圈重複」為公倍數圈數。';
  return '💡 排錯建議：可嘗試微調數值避免邊界剛好重疊（加減 0.1 mm），或按 Ctrl+Z 復原上一步。';
}

// ================= 6. 8 步聚光燈互動式功能導覽（Guided Tour）=================
export function startTour(ctx) {
  const open = document.getElementById('ecad-tour'); if (open) { open.shut(); return; }  // 再按一次就關閉
  const STEPS = [
    ['#ribbon', '1/8 建模工具列', '從左到右依序是「2D 草圖→3D 成形」、「基本體」、「240 種標準零件庫與 54 項精靈工具」、「圓角／薄殼／鑽孔」、「聯集／差集」與「接合／貼附／量測／檢查／剖面」。即使點到目前還不能用的按鈕，也會跳出步驟引導！'],
    ['#ribbon .tool.hero', '2/8 2D 草圖與精靈工具', '新手最快上手的兩條路：點「草圖 (K)」畫平面輪廓再按「擠出 (E)」；或直接點「精靈工具 (W)」一步步自動生成齒輪組、連桿、外殼盒、Gridfinity 收納盒、放樣與掃掠彎管！'],
    ['#tree', '3/8 模型樹（特徵歷史）', '這裡列出所有頂層零件，展開箭頭可隨時回頭修改被聯集／差集包住的舊特徵或草圖。想設定零件運動動畫時，點這裡最外層的零件名稱最準確！'],
    ['#layers-panel', '4/8 圖層管理', '複雜機構可依部位分圖層（如底盤、外殼、齒輪），一鍵隱藏外殼檢查內部，或鎖定防誤點。'],
    ['#vars-panel', '5/8 參數化設計變數', '把關鍵尺寸（如「間隙 = 0.35」）建在這裡，任何數值欄都能寫算式（如 軸徑 + 2*間隙），在數值上左右拖曳就能即時看到整台機構同步變形！'],
    ['#props', '6/8 右側屬性與運動面板', '點選任何特徵時，最上方都有「💡 操作引導卡」提示用法；選取頂層零件往下滑到底，就能設定旋轉、滑動、擺動或用「運動精靈」一鍵播放動畫！'],
    ['#stage', '7/8 3D 檢視、組裝／分解／列印', '左鍵拖曳空白處旋轉、按住零件拖曳可移動、右鍵平移、滾輪縮放。建立實體後左上角會出現「組裝／分解／列印」切換鈕：一鍵拉開爆炸圖，或自動最佳方向落床排版（自動排除外購螺絲軸承）！'],
    ['#right-actions', '8/8 AI 雙引擎生成與多格式輸出', '右上角「AI 生成」支援免 API Key 的 Antigravity (agy)、Claude 與「雙 AI 並排比較」；「輸出」支援 Bambu Lab P3C 多色 3MF、Blender 動畫檔、STEP、STL 等 6 種格式！'],
  ];
  let idx = 0;
  const wrap = h('div', { id: 'ecad-tour', class: 'tour-wrap' });
  const ring = h('div', { class: 'tour-ring' });
  const card = h('div', { class: 'tour-card' });
  wrap.append(ring, card);
  document.body.appendChild(wrap);

  const btn = document.querySelector("#right-actions button[aria-label='8 步互動式介面導覽']"), lit = on => { btn?.classList.toggle('on', on); btn?.setAttribute('aria-pressed', on); };
  const close = () => { removeEventListener('resize', place); removeEventListener('keydown', key, true); wrap.remove(); lit(false); };
  wrap.shut = close; lit(true);
  const key = e => { if (e.key !== 'Escape') return; e.preventDefault(); e.stopPropagation(); close(); };
  const place = () => {
    const [sel, title, desc] = STEPS[idx];
    const el = document.querySelector(sel);
    const r = el ? el.getBoundingClientRect() : { left: innerWidth / 2 - 100, top: innerHeight / 2 - 40, width: 200, height: 80, bottom: innerHeight / 2 + 40, right: innerWidth / 2 + 100 };
    Object.assign(ring.style, {
      left: Math.max(2, r.left - 4) + 'px',
      top: Math.max(2, r.top - 4) + 'px',
      width: Math.min(innerWidth - 4, r.width + 8) + 'px',
      height: Math.min(innerHeight - 4, r.height + 8) + 'px',
    });
    card.replaceChildren(
      h('div', { class: 'fg-head' }, h('b', {}, '🧭 ' + title), h('button', { class: 'ib', title: '停止教學（Esc）', 'aria-label': '停止教學', onclick: close }, ic('x'))),
      h('p', { style: { margin: '8px 0 12px', fontSize: '12.5px', lineHeight: '1.6', color: 'var(--text)' } }, desc),
      h('div', { class: 'acts', style: { justifyContent: 'space-between', margin: 0 } },
        h('span', { class: 'note', style: { margin: 0 } }, `步驟 ${idx + 1} / ${STEPS.length}`),
        h('div', { style: { display: 'flex', gap: '6px' } },
          h('button', { class: 'btn sm', title: '隨時可停止（Esc）', onclick: close }, '停止教學'),
          idx > 0 && h('button', { class: 'btn sm', onclick: () => { idx--; place(); } }, '上一步'),
          idx < STEPS.length - 1
            ? h('button', { class: 'btn sm pri', onclick: () => { idx++; place(); } }, '下一步 →')
            : h('button', { class: 'btn sm pri', onclick: () => { close(); ctx?.openWizard?.(); } }, ic('spark'), '開始試用精靈！'))),
    );
    const cw = 360, ch = 190;
    let left = Math.min(innerWidth - cw - 16, Math.max(16, r.left));
    let top = r.bottom + 14;
    if (top + ch > innerHeight - 12) top = Math.max(14, r.top - ch - 14);
    if (sel === '#stage') { left = Math.max(16, r.left + 24); top = Math.max(60, r.top + 56); }
    Object.assign(card.style, { left: left + 'px', top: top + 'px' });
  };
  addEventListener('resize', place); addEventListener('keydown', key, true);
  place();
}

// ================= 8. 右下角不打擾式「下一步建議員（Next-Step Coach）」=================
let coachFold = false;
try { coachFold = localStorage.getItem('ecad_coach_fold') === '1'; } catch { /* 忽略 */ }

export function updateCoach(el, ctx) {
  if (!el) return;
  if (ctx.hide?.()) { el.hidden = true; return; }
  const nodes = S.doc.nodes || [];
  if (!nodes.length) { el.hidden = true; return; } // 空畫布中央已有大歡迎引導卡
  el.hidden = false;

  const setFold = v => {
    coachFold = v;
    try { localStorage.setItem('ecad_coach_fold', v ? '1' : '0'); } catch { /* 忽略 */ }
    updateCoach(el, ctx);
  };
  if (coachFold) {
    el.className = 'coach fold';
    el.replaceChildren(h('button', { class: 'coach-pill', title: '展開下一步操作建議', onclick: () => setFold(false) }, '🧭 下一步'));
    return;
  }

  const used = new Set(nodes.flatMap(n => n.in || []));
  const topNodes = nodes.filter(n => !used.has(n.id) && n.visible !== false);
  const freeSk = topNodes.filter(n => n.type === 'sketch');
  const solids = topNodes.filter(n => n.type !== 'sketch');
  const errNode = nodes.find(n => S.res?.nodes?.[n.id]?.error || S.res?.nodes?.[n.id]?.motionError);

  let text = '', acts = [];
  if (errNode) {
    text = `⚠️「${errNode.name}」需要調整參數`;
    acts = [
      ['查看排錯', () => ctx.select([{ id: errNode.id }])],
      ctx.canUndo?.() && ['復原', () => ctx.doUndo()],
    ];
  } else if (freeSk.length) {
    const sk0 = freeSk.at(-1);
    text = `✏️「${sk0.name}」已畫好！下一步長出 3D：`;
    acts = [
      ['⬆️ 擠出長厚', () => { ctx.select([{ id: sk0.id }]); ctx.cmd.extrude(); }],
      solids.length > 0 && ['✂️ 擠出挖孔', () => ctx.extrudeCut?.(sk0.id)],
      ['🔄 旋轉成形', () => { ctx.select([{ id: sk0.id }]); ctx.cmd.revolve(); }],
    ];
  } else if (solids.length === 1) {
    const s0 = solids[0];
    const isPrim = ['box', 'cylinder', 'tube', 'cone', 'sphere', 'prism', 'wedge'].includes(s0.type);
    text = isPrim
      ? '💡 可直接拉零件外圍標籤改尺寸，或點零件表面畫草圖／鑽孔：'
      : '💡 單一零件已成形！可加圓角修飾，或切到「列印」預覽排版：';
    acts = isPrim
      ? [['🕳️ 鑽孔', () => { ctx.select([{ id: s0.id }]); ctx.cmd.hole(); }], ['✨ 圓角', () => { ctx.select([{ id: s0.id }]); ctx.cmd.fillet(); }], ['🔩 加標準件', () => ctx.cmd.library()]]
      : [['✨ 圓角', () => { ctx.select([{ id: s0.id }]); ctx.cmd.fillet(); }], ['🖨️ 列印檢視', () => ctx.setMode?.('print')]];
  } else if (solids.length >= 2 && !(S.doc.joints?.length) && !solids.some(n => n.motion?.kind)) {
    text = `💡 畫面有 ${solids.length} 個零件：想挖洞、合併或組裝對位？`;
    acts = [
      ['✂️ 差集挖洞', () => ctx.cmd.cut()],
      ['➕ 聯集合併', () => ctx.cmd.fuse()],
      ['🔗 點兩下接合', () => ctx.cmd.join()],
    ];
  } else {
    text = '✅ 結構就緒！可檢查接合干涉，或切到「列印」看落床排版：';
    acts = [
      ['🔍 組裝檢查', () => ctx.cmd.check()],
      ['🖨️ 列印檢視', () => ctx.setMode?.('print')],
      ['📤 輸出', () => ctx.exportDlg?.()],
    ];
  }

  el.className = 'coach';
  el.replaceChildren(
    h('span', { class: 'coach-txt' }, text),
    h('div', { class: 'coach-acts' }, ...acts.filter(Boolean).map(([l, fn]) => h('button', { class: 'btn sm', onclick: fn }, l))),
    h('button', { class: 'ib coach-x', title: '收合建議列', 'aria-label': '收合建議列', onclick: () => setFold(true) }, '—'),
  );
}
