// 精靈引導與方便工具：齒輪嚙合、螺絲開孔、外殼盒、運動設定、3D列印關節、文字浮雕/凹刻、散熱格柵、公差試片與零件說明精靈
import { h, ic, toast, modal, menu } from './ui.js';
import { S, node, roots, consumed, commit, newId, uniqueName, select, isSolid } from './store.js';

const r3 = v => Math.round(v * 1e4) / 1e4;
const PAL = ['#ee7b30', '#2a9d9a', '#2f6fdb', '#e8b93a', '#d2453c', '#8b5cf6', '#10b981', '#ec4899'];

// ================= 零件分類與單一零件的精靈提示 =================
const CAT_TIPS = {
  '螺絲': '螺絲承面預設在 Z=0、螺桿朝 -Z。建議搭配「螺絲開孔精靈」自動挖過孔或熱熔銅螺母孔；3D 列印螺紋請勾選「真實螺紋」。',
  '螺帽': '搭配同規格螺絲使用。3D 列印埋入式六角螺帽建議把外框多留 0.2 mm 餘量，熱熔銅螺母請以直徑小 0.4 mm 的底孔壓入。',
  '墊圈': '放在螺絲頭或螺帽與塑膠件之間，可分散壓力避免 PLA 受力龜裂。',
  '銷・鍵・扣環': '定位銷用於零件對準（過盈配合留 0.1 mm、滑動配合留 0.25 mm）；扣環用於軸向防脫。',
  '軸承': '608 等標準滾珠軸承預設標記為「外購件」，切到列印排版會自動排除；軸承座孔徑建議比外徑大 0.15～0.2 mm。',
  '齒輪': '兩顆正齒輪嚙合的標準中心距 = 模數 × (齒數1 + 齒數2) / 2。建議直接用「齒輪嚙合精靈」自動算中心距並加上反轉動畫！',
  '傳動': '含 GT2 帶輪、光軸、導螺桿與萬向接頭。聯軸器與軸環孔徑建議比光軸大 0.15 mm。',
  '型材': '鋁擠型（2020/3030/4040）搭配「鋁擠型 T 型螺帽」與「鋁擠角件」可快速組裝框架。',
  '管件': '管件與法蘭適合搭配「貼附」工具點選圓形端面快速對接。',
  '馬達・致動': '步進馬達與舵機預設為外購件，可當空間佔位模型，用來確認外殼或支架安裝孔距。',
  '電子': '開發板與開關可當空間干涉參考；USB-C 模組可勾選「僅輸出開孔刀具」直接對外殼做差集開孔！',
  '結構・五金': '外殼盒、支架、導軌與磁鐵皆可即時調參數；釹磁鐵埋孔建議直徑 +0.2 mm、深度 +0.15 mm。',
  '結構・五金': '外殼盒、支架、導軌與磁鐵皆可即時調參數；釹磁鐵埋孔建議直徑 +0.2 mm、深度 +0.15 mm。',
  '機器人・支架': '涵蓋 GoPro 轉接座、Arca 快拆板、VESA 螢幕架、舵機 U 型關節架、車輪、夾爪與針筒夾座；外購件可搭配「貼附」快速組裝。',
  '流體・葉輪': '涵蓋螺旋槳、離心鼓風機／水泵葉輪、佩爾頓水輪、文丘里管、止逆閥與靜態混合芯；列印流體件建議壁數 >= 4 圈確保氣密／水密！',
  '建築・模型・光學': '涵蓋旋轉樓梯、三角桁架橋樑、圓拱門、飛簷亭頂、光學立柱座／鏡筒、求生哨與音叉，適合建築沙盤與物理光學實驗。',
  '3D列印・機構': '專為 3D 列印設計的可動關節與卡扣：拆件組裝建議間隙 0.2～0.25 mm，一體原位列印（Print-in-Place）建議 0.35 mm。',
  '居家・創客': '實用桌面收納、木工劃線治具、試管架、花盆、電池盒、繞線盤與漏斗，皆為無支撐友善設計。',
};

const PART_TIPS = {
  propeller_fan: '葉片傾角越大風量越大但阻力也越高（一般散熱扇推薦 22°～30°）；可點「開啟精靈」自動加上高速旋轉動畫預覽！',
  centrifugal_impeller: '後彎式弧形葉片適合鼓風機與離心水泵，底盤平貼 Z=0 免支撐即可直印；搭配渦殼外殼即可吹出集中高壓風流。',
  pelton_wheel: '水力發電教具經典葉輪：雙勺分水刃將噴嘴水柱向兩側 180° 反彈以取得最高動量轉換效率。',
  venturi_tube: '流體經過中間收縮喉部時流速加快、壓力降低（白努利定律），側面兩支測壓嘴可接矽膠管觀測壓差或做文丘里吸肥／抽氣器！',
  check_valve_ball: '流體由下往上推開球芯流通，逆流時球芯落回錐形閥座自動止逆；上方十字擋肋可防止球芯被沖出（一體列印請立放）。',
  static_mixer: '交替正反 90° 分流葉片，塞入圓管內即可在免動力的情況下將雙組分 AB 膠或兩種流體均勻切割混合 2^N 次。',
  spiral_stair: '每階扇形踏板與外側扶手立柱皆繞中心柱螺旋上升，可自由設定總階數、總高與旋轉角度（如 180°、270°、360°）。',
  truss_beam: '工程力學最經典的華倫正反斜撐三角桁架樑，用極少材料即可承受極大彎矩，適合橋樑模型與輕量化機械橫樑。',
  whistle_pea: '【免支撐平躺直印】內部共鳴腔與破風唇口已完全水平對齊，印完不需拆任何支撐即可直接吹響高頻哨音！',
  drill_guide: '底部附 90° V 型對中槽，不論壓在「圓管／木棒」或平面板材上都能精準置中垂直鑽出 3 / 4 / 5 / 6 / 8 mm 直孔！',
  center_finder: '木工尋心角尺：將兩側 90° 擋邊靠緊圓木棒外緣，沿著 45° 對角直尺畫兩條線，交點就是精準圓心！',
  miter_box: '將木條或鋁條放入槽內夾緊，手鋸沿著溝槽下刀即可切出精準 90° 直角或正反 45° 相框斜接角。',
  side_buckle: '標準背包織帶快拆插扣：建議使用 PETG 或尼龍列印以獲得最佳彈性卡臂壽命；可分別單獨輸出公插或母座替換斷裂舊扣！',
  reuleaux_cam: '【勒洛等寬三角形】無論轉到哪個角度，上下切線寬度永遠相等！常用於間歇推進機構、電影放映機抓片爪與方孔鑽頭導軌。',
  rod_end_bearing: '魚眼桿端關節軸承可同時承受拉壓力並容許連桿小角度偏擺，廣泛用於並聯三角洲（Delta）3D 印表機與轉向拉桿。',
  ball_plunger: '波子螺絲：頂部彈簧鋼珠可卡入對應淺凹坑提供「咔嗒」段落定位手感（如旋轉分度盤、抽屜定位）。',
  pip_bearing: '【免組裝一體列印】內外環 V 型防脫槽夾住鼓形滾子，平放於 Z=0 免支撐一次印出！建議活動間隙 0.35 mm、層高 0.16～0.2 mm。',
  hinge_box_pip: '【免組裝一體列印】左右盒身已攤平在 Z=0 同一平面，印完直接對折即可扣合！建議使用 PETG 或韌性 PLA。',
  living_hinge: '【免組裝一體列印】中心貫通銷與雙翼板一體成形，印完輕折即可順暢轉動，兩側已預留 M3 沉頭安裝孔。',
  cycloid_disc: '【高減速比精密機構】擺線齒數 Z 搭配 Z+1 根外針銷，轉速比為 -1:Z；建議直接點「開啟精靈」一鍵生成完整偏心軸＋外針輪組！',
  oldham_coupler: '【三件組偏心補償聯軸器】上下轂凹槽互相垂直，透過中間十字滑塊補償兩軸平行偏心誤差；列印時拆件平放即可。',
  gopro_mount: '標準 GoPro 3 mm 耳片規格（M5 穿釘孔）。「三耳母座」固定於底座，「雙耳公頭」接在相機殼或燈具底部。',
  tripod_plate: '標準 38 mm 45° Arca-Swiss 燕尾槽規格，可直接滑入單眼相機雲台夾座；中間預留 1/4" 相機螺絲滑槽。',
  vesa_plate: '標準 VESA 75×75 與 100×100 mm 螢幕背掛孔距（M4 螺絲），建議壁厚 >= 5 mm、填充率 >= 40% 以確保承重。',
  robot_wheel: '可切換「TT 減速馬達雙扁軸」、「N20 微型馬達 3mm D 型軸」或「6mm 圓軸」，輪胎外圈可換用黑色 TPU 柔性料列印防滑。',
  servo_bracket_u: '適用 MG996R / DS3218 標準舵機雙軸關節，兩側 Ø8.2 mm 軸孔可搭配法蘭軸承或舵盤對鎖；可點「開啟精靈」自動組裝雲台並播放擺動！',
  pan_tilt_base: '專為 SG90 9g 微型舵機設計的雲台迴轉底座，內槽 23.2 × 12.6 mm 可直接卡入 SG90 並由兩側 M2 螺絲鎖固。',
  sensor_bracket_hc: '專為 HC-SR04 超音波模組設計的雙圓孔立架（中心距 26 mm、孔徑 Ø16.5 mm），上方預留 4Pin 杜邦排針開口。',
  usbc_port: '勾選「僅輸出開孔刀具」後移到外殼側壁，選取「外殼 → 按住 Ctrl 點此模組 → 點上方『差集』」即可挖出標準 9.2×3.4 mm USB-C 圓角孔！',
  heatinsert: '熱熔銅螺母：塑膠端請預留比銅螺母外徑小 0.3～0.4 mm 的底孔，用烙鐵（200～220°C）垂直緩慢壓入齊平。',
  fidget_tri: '中心與三葉孔徑皆為 Ø22.2 mm，可直接壓入標準 608 滾珠軸承（外徑 22 × 內徑 8 × 厚 7 mm）或 M10 螺帽配重。',
  funnel_cone: '已貼心設計為「大口朝下貼齊 Z=0」，切片時完全不需要任何支撐即可平滑印出整支漏斗，側耳附掛孔方便收納。',
  end_cap_plug: '可切換方管或圓管，插入段已自動扣除兩倍管壁厚與 0.2 mm 壓配緊度，可直接塞入鋁管／鐵管防刮傷地板。',
  o_ring: '標準圓環截面密封圈，可使用 TPU 軟料列印作為防水防塵墊圈；安裝溝槽深度建議為線徑的 75%～80%。',
  drawer_divider: '搭配 3 mm 壓克力板、木夾板或列印薄板，可自由組裝抽屜十字／T 型／L 型收納格網。',
};

const PART_WIZ = {
  spur: 'gear', helical: 'gear', herringbone: 'gear', ringgear: 'gear', ratchet_pawl: 'gear', geneva_wheel: 'gear', worm_wheel: 'gear',
  double_gear: 'geartrain', cycloid_disc: 'cycloid',
  shcs: 'bolt', hexbolt: 'bolt', csunk: 'bolt', btnhead: 'bolt', hexnut: 'bolt', heatinsert: 'bolt',
  enclosure: 'enclosure',
  dovetail_rail: 'pip', living_hinge: 'pip', ball_joint: 'pip', snap_clip: 'pip', twist_lock: 'pip', compliant_flexure: 'pip', hinge_box_pip: 'pip',
  pip_bearing: 'pip_bearing',
  gridfinity_bin: 'gridfinity', gridfinity_base: 'gridfinity_set',
  corner_gusset: 'bracket', pipe_saddle: 'bracket', wall_hook: 'bracket', lbracket: 'bracket', gusset: 'bracket', weld_tab: 'bracket', slot_plate: 'bracket',
  scotch_yoke: 'yoke', fan_grill: 'fanduct', duct_elbow90: 'sweep',
  battery_tray: 'organizer', sd_holder: 'organizer', phone_stand: 'stand',
  servo_bracket_u: 'servo', pan_tilt_base: 'servo', servo_horn: 'servo',
  funnel_cone: 'funnel', round_disc: 'flange',
  propeller_fan: 'impeller', centrifugal_impeller: 'impeller', pelton_wheel: 'impeller',
  spiral_stair: 'arch', truss_beam: 'arch', arch_bridge: 'arch', pagoda_roof: 'arch',
  drill_guide: 'jig', center_finder: 'jig', miter_box: 'jig',
  side_buckle: 'buckle',
  test_tube_rack: 'labware', syringe_clamp: 'labware',
  vpulley: 'revolve',
};

export function partGuide(spec) {
  return {
    tip: PART_TIPS[spec.id] || CAT_TIPS[spec.cat] || '加入模型後可用「貼附」對齊到其他零件的面或圓孔，並在右側「運動」面板設定動畫。',
    catTip: PART_TIPS[spec.id] ? CAT_TIPS[spec.cat] : '',
    wizard: PART_WIZ[spec.id] || null,
  };
}

// ================= 共用精靈 UI 元件 =================
function ensureVar(d, name, expr) {
  if (!d.params.some(p => p.name === name)) d.params.push({ name, expr });
}

function makeNode(type, name, p = {}, extra = {}) {
  return { id: newId(), type, name: uniqueName(name), visible: true, pos: [0, 0, 0], rot: [0, 0, 0], p, in: [], ...extra };
}

function fld(label, ctrl, hint = '') {
  return h('div', { class: 'fld' }, h('label', {}, label), ctrl, hint && h('small', { class: 'note', style: { margin: '2px 0 0', gridColumn: '1/-1' } }, hint));
}

function numInp(val, onCh, min = -9999, max = 9999, step = 1) {
  return h('input', { type: 'number', value: String(val), min, max, step, oninput: e => { const v = parseFloat(e.target.value); if (Number.isFinite(v)) onCh(v); } });
}

function selInp(opts, val, onCh) {
  return h('select', { onchange: e => onCh(e.target.value) }, opts.map(([a, b]) => h('option', { value: a, selected: String(a) === String(val) }, b)));
}

function stepBar(steps, cur) {
  return h('div', { class: 'wiz-steps' }, steps.map((t, i) => h('span', { class: i === cur ? 'on' : i < cur ? 'done' : '' }, `${i + 1}. ${t}`)));
}

// ================= 1. 齒輪嚙合精靈 =================
export function gearWizard(ctx) {
  const st = { mode: 'pair', m: 2, z1: 16, z2: 32, zs: 16, zp: 12, n: 3, h: 10, bore: 6, back: 0.2, base: true, anim: true };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const isP = st.mode === 'planet';
    const zr = st.zs + 2 * st.zp;
    const validP = !isP || (st.zs + zr) % st.n === 0;
    const cd = isP ? r3(st.m * (st.zs + st.zp) / 2) : r3(st.m * (st.z1 + st.z2) / 2);
    const ratio = isP ? r3(1 + zr / st.zs) : r3(st.z2 / st.z1);
    const info = isP
      ? `內齒環自動為 ${zr} 齒 · 行星公轉半徑 ${cd} mm · 總減速比 ${ratio}:1${validP ? '' : `（⚠ (太陽+內環)=${st.zs + zr} 須可被行星數 ${st.n} 整除）`}`
      : `標準嚙合中心距 ${cd} mm · 減速比 ${ratio}:1（大齒輪反向旋轉）`;

    const build = () => {
      if (isP && !validP) { toast(`(太陽齒數 ${st.zs} + 內環齒數 ${zr}) 須可被行星數 ${st.n} 整除，請調整齒數或行星數`, 'err'); return; }
      const created = [];
      commit(d => {
        ensureVar(d, '齒輪模數', st.m);
        ensureVar(d, '齒輪厚度', st.h);
        if (!isP) {
          ensureVar(d, '主動齒數', st.z1);
          ensureVar(d, '從動齒數', st.z2);
          const g1 = makeNode('part', '主動齒輪', { part: 'spur', m: '齒輪模數', z: '主動齒數', h: '齒輪厚度', bore: st.bore, back: st.back, pa: '20' }, {
            pos: [0, 0, st.base ? 5 : 0], color: '#ee7b30',
            ...(st.anim ? { motion: { kind: 'rotate', axis: 'z', cx: 0, cy: 0, cz: 0, ratio: 1 } } : {}),
          });
          const g2 = makeNode('part', '從動齒輪', { part: 'spur', m: '齒輪模數', z: '從動齒數', h: '齒輪厚度', bore: st.bore, back: st.back, pa: '20' }, {
            pos: ['齒輪模數*(主動齒數+從動齒數)/2', 0, st.base ? 5 : 0],
            rot: [0, 0, st.z2 % 2 === 0 ? `180/從動齒數` : 0], color: '#2a9d9a',
            ...(st.anim ? { motion: { kind: 'rotate', axis: 'z', cx: '齒輪模數*(主動齒數+從動齒數)/2', cy: 0, cz: 0, ratio: '-主動齒數/從動齒數' } } : {}),
          });
          d.nodes.push(g1, g2); created.push(g1.id, g2.id);
          if (st.base) {
            const bw = r3(cd + st.m * (st.z1 + st.z2) * 0.55 + 16), bd = r3(Math.max(st.z1, st.z2) * st.m + 14);
            const pl = makeNode('box', '齒輪底板', { l: bw, w: bd, h: 4.5 }, { pos: [r3(cd / 2), 0, 0], color: '#2b3038' });
            const p1 = makeNode('cylinder', '主動軸銷', { d: Math.max(2, st.bore - 0.4), h: st.h + 5, angle: 360 }, { pos: [0, 0, 0], color: '#2b3038' });
            const p2 = makeNode('cylinder', '從動軸銷', { d: Math.max(2, st.bore - 0.4), h: st.h + 5, angle: 360 }, { pos: ['齒輪模數*(主動齒數+從動齒數)/2', 0, 0], color: '#2b3038' });
            const bf = makeNode('fuse', '齒輪支架底座', {}, { in: [pl.id, p1.id, p2.id], color: '#2b3038' });
            d.nodes.push(pl, p1, p2, bf); created.push(bf.id);
          }
        } else {
          ensureVar(d, '太陽齒數', st.zs);
          ensureVar(d, '行星齒數', st.zp);
          ensureVar(d, '內環齒數', '太陽齒數 + 2*行星齒數');
          const sun = makeNode('part', '太陽輪', { part: 'spur', m: '齒輪模數', z: '太陽齒數', h: '齒輪厚度', bore: st.bore, back: st.back, pa: '20' }, {
            pos: [0, 0, 0], color: '#ee7b30',
            ...(st.anim ? { motion: { kind: 'rotate', axis: 'z', cx: 0, cy: 0, cz: 0, ratio: 1 } } : {}),
          });
          const p0 = makeNode('part', '行星輪', { part: 'spur', m: '齒輪模數', z: '行星齒數', h: '齒輪厚度', bore: Math.max(3, st.bore - 1), back: st.back, pa: '20' }, {
            pos: ['齒輪模數*(太陽齒數+行星齒數)/2', 0, 0], rot: [0, 0, st.zp % 2 === 0 ? '180/行星齒數' : 0], color: '#2a9d9a',
          });
          const parr = makeNode('polar', `行星輪組×${st.n}`, { count: st.n, angle: 360, axis: 'z', cx: 0, cy: 0, cz: 0, merge: false }, {
            in: [p0.id], color: '#2a9d9a',
            ...(st.anim ? { motion: { kind: 'planet', axis: 'z', cx: 0, cy: 0, cz: 0, ratio: '太陽齒數/(太陽齒數+內環齒數)', spin: '-(太陽齒數/行星齒數)*(內環齒數/(太陽齒數+內環齒數))' } } : {}),
          });
          const ring = makeNode('part', '內齒環', { part: 'ringgear', m: '齒輪模數', z: '內環齒數', h: '齒輪厚度', wall: Math.max(4, st.m * 2.5), back: st.back }, {
            pos: [0, 0, 0], color: '#2b3038',
          });
          d.nodes.push(sun, p0, parr, ring); created.push(sun.id, parr.id, ring.id);
        }
      });
      S.fit = true; select(created.map(id => ({ id })));
      dlg.close();
      toast(`已建立${isP ? '行星齒輪減速組' : '雙齒輪嚙合組'}！按空白鍵可立即播放咬合動畫`, 'ok');
      if (st.anim) { const go = (n = 25) => ctx.mo.any ? ctx.mo.toggle() : n > 0 && setTimeout(() => go(n - 1), 150); setTimeout(go, 200); }
    };

    body.replaceChildren(
      stepBar(['選擇傳動類型', '調整模數與齒數', '自動生成與動畫'], 1),
      fld('機構類型', selInp([['pair', '雙正齒輪嚙合對'], ['planet', '行星齒輪減速組（太陽＋行星＋內環）']], st.mode, v => { st.mode = v; draw(); })),
      fld('模數 m (mm)', numInp(st.m, v => { st.m = v; draw(); }, 0.5, 10, 0.25)),
      ...(isP ? [
        fld('太陽輪齒數', numInp(st.zs, v => { st.zs = Math.round(v); draw(); }, 8, 60, 1)),
        fld('行星輪齒數', numInp(st.zp, v => { st.zp = Math.round(v); draw(); }, 8, 40, 1)),
        fld('行星輪數量', selInp([[3, '3 顆（最穩）'], [4, '4 顆'], [5, '5 顆']], st.n, v => { st.n = +v; draw(); })),
      ] : [
        fld('主動齒輪齒數', numInp(st.z1, v => { st.z1 = Math.round(v); draw(); }, 8, 80, 1)),
        fld('從動齒輪齒數', numInp(st.z2, v => { st.z2 = Math.round(v); draw(); }, 8, 120, 1)),
      ]),
      fld('齒寬 (mm)', numInp(st.h, v => { st.h = v; draw(); }, 3, 50, 1)),
      fld('軸孔直徑 (mm)', numInp(st.bore, v => { st.bore = v; draw(); }, 0, 40, 0.5)),
      fld('齒側間隙 (mm)', numInp(st.back, v => { st.back = v; draw(); }, 0.05, 0.6, 0.05)),
      !isP && h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.base, onchange: e => { st.base = e.target.checked; } }), '自動生成雙軸支架底板（含軸銷）'),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.anim, onchange: e => { st.anim = e.target.checked; } }), '自動設定精準嚙合運動動畫並播放'),
      h('div', { class: validP ? 'gtop' : 'errbox', style: { margin: '10px 0', fontSize: '12px' } }, info),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end' } }, h('button', { class: 'btn pri', onclick: build }, ic('play'), '一鍵建立齒輪組')),
    );
  };
  draw();
  dlg = modal({ title: '⚙️ 齒輪嚙合精靈', cls: 'help', body });
}

// ================= 2. 螺絲開孔與緊固件精靈 =================
const BOLT_SPEC = {
  M2: { clear: 2.3, tap: 1.7, insert: 3.2, hd: 4.0, hh: 2.2 },
  M2_5: { clear: 2.8, tap: 2.1, insert: 3.6, hd: 4.8, hh: 2.7 },
  M3: { clear: 3.4, tap: 2.6, insert: 4.2, hd: 5.8, hh: 3.2 },
  M4: { clear: 4.5, tap: 3.4, insert: 5.4, hd: 7.4, hh: 4.2 },
  M5: { clear: 5.5, tap: 4.3, insert: 6.4, hd: 8.9, hh: 5.2 },
  M6: { clear: 6.6, tap: 5.2, insert: 8.0, hd: 10.5, hh: 6.2 },
  M8: { clear: 8.6, tap: 6.9, insert: 10.0, hd: 13.5, hh: 8.2 },
};

export function boltWizard() {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  const selTop = tops.find(n => S.sel.some(s => s.id === n.id));
  const st = { size: 'M3', holeType: 'clear', pattern: 'rect4', dx: 40, dy: 30, pcd: 36, count: 4, L: 12, depth: 20, addBolt: true, addNut: false, targetId: selTop?.id || '' };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const sp = BOLT_SPEC[st.size], dHole = st.holeType === 'tap' ? sp.tap : st.holeType === 'insert' ? sp.insert : sp.clear;
    const sizeLabel = st.size.replace('_', '.');
    const build = () => {
      const pts = st.pattern === 'single' ? [[0, 0]]
        : st.pattern === 'rect4' ? [[-st.dx / 2, -st.dy / 2], [st.dx / 2, -st.dy / 2], [st.dx / 2, st.dy / 2], [-st.dx / 2, st.dy / 2]]
          : Array.from({ length: st.count }, (_, i) => [r3(st.pcd / 2 * Math.cos(2 * Math.PI * i / st.count)), r3(st.pcd / 2 * Math.sin(2 * Math.PI * i / st.count))]);
      const created = [];
      commit(d => {
        if (st.targetId && node(st.targetId)) {
          const cutters = pts.map(([x, y], i) => {
            const c = makeNode('cylinder', `${sizeLabel}孔刀具${i + 1}`, { d: dHole, h: st.depth + 2, angle: 360 }, { pos: [x, y, -1] });
            d.nodes.push(c);
            return c.id;
          });
          const cutN = makeNode('cut', `${node(st.targetId).name}（${sizeLabel}開孔）`, {}, { in: [st.targetId, ...cutters], color: node(st.targetId).color });
          d.nodes.push(cutN); created.push(cutN.id);
        }
        if (st.addBolt) {
          pts.forEach(([x, y], i) => {
            const b = makeNode('part', `${sizeLabel}×${st.L}螺絲${pts.length > 1 ? i + 1 : ''}`, { part: 'shcs', size: sizeLabel === 'M2.5' ? 'M3' : sizeLabel, L: st.L }, { pos: [x, y, st.depth * 0.5] });
            d.nodes.push(b); created.push(b.id);
            if (st.addNut) {
              const nu = makeNode('part', `${sizeLabel}螺帽${pts.length > 1 ? i + 1 : ''}`, { part: 'hexnut', size: sizeLabel === 'M2.5' ? 'M3' : sizeLabel }, { pos: [x, y, 0] });
              d.nodes.push(nu); created.push(nu.id);
            }
          });
        }
      });
      if (created.length) { select(created.map(id => ({ id }))); S.fit = !st.targetId; }
      dlg.close();
      toast(`已建立 ${pts.length} 組 ${sizeLabel} ${st.targetId ? '開孔' : ''}${st.addBolt ? '＋螺絲' : ''}`, 'ok');
    };

    body.replaceChildren(
      stepBar(['選擇規格與孔型', '排列與目標零件', '一鍵開孔＋配對'], 0),
      fld('螺紋規格', selInp([['M2', 'M2'], ['M2_5', 'M2.5'], ['M3', 'M3（3D列印最常用）'], ['M4', 'M4'], ['M5', 'M5'], ['M6', 'M6'], ['M8', 'M8']], st.size, v => { st.size = v; draw(); })),
      fld('孔型（自動套用 3D 列印公差）', selInp([['clear', `過孔（通孔 Ø${sp.clear} mm）`], ['tap', `自攻／攻牙底孔（Ø${sp.tap} mm）`], ['insert', `熱熔銅螺母預留孔（Ø${sp.insert} mm）`]], st.holeType, v => { st.holeType = v; draw(); })),
      fld('排列方式', selInp([['single', '單孔（中心）'], ['rect4', '矩形 4 孔（外殼／支架）'], ['circle', '圓周均佈（法蘭／馬達座）']], st.pattern, v => { st.pattern = v; draw(); })),
      ...(st.pattern === 'rect4' ? [fld('X 孔距 (mm)', numInp(st.dx, v => { st.dx = v; }, 4, 400, 1)), fld('Y 孔距 (mm)', numInp(st.dy, v => { st.dy = v; }, 4, 400, 1))] : []),
      ...(st.pattern === 'circle' ? [fld('分度圓直徑 PCD (mm)', numInp(st.pcd, v => { st.pcd = v; }, 6, 400, 1)), fld('孔數', numInp(st.count, v => { st.count = Math.max(2, Math.round(v)); }, 2, 24, 1))] : []),
      fld('打孔目標零件', selInp([['', '不打孔（只放螺絲／螺帽）'], ...tops.map(n => [n.id, n.name])], st.targetId, v => { st.targetId = v; draw(); })),
      st.targetId && fld('貫穿深度 (mm)', numInp(st.depth, v => { st.depth = v; }, 2, 200, 1)),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.addBolt, onchange: e => { st.addBolt = e.target.checked; draw(); } }), '同時放入內六角螺絲（長度：' + st.L + ' mm）'),
      st.addBolt && fld('螺絲長度 (mm)', numInp(st.L, v => { st.L = v; draw(); }, 4, 100, 2)),
      st.addBolt && h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.addNut, onchange: e => { st.addNut = e.target.checked; } }), '同步配對六角螺帽'),
      h('div', { class: 'gtop', style: { margin: '10px 0', fontSize: '12px' } }, `建議孔徑 Ø${dHole} mm · 沉頭空間參考 Ø${sp.hd} × 深 ${sp.hh} mm`),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end' } }, h('button', { class: 'btn pri', onclick: build }, ic('hole'), '執行開孔與配對')),
    );
  };
  draw();
  dlg = modal({ title: '🔩 螺絲開孔與緊固件精靈', cls: 'help', body });
}

// ================= 3. 客製外殼盒精靈 =================
export function enclosureWizard() {
  const st = { l: 90, w: 60, h: 35, t: 2.4, r: 5, posts: true, lid: true, ears: true, vents: true, usbc: false };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      const created = [];
      commit(d => {
        ensureVar(d, '外殼長', st.l); ensureVar(d, '外殼寬', st.w); ensureVar(d, '外殼高', st.h); ensureVar(d, '外殼壁厚', st.t);
        const l1 = 'L_box_' + Math.random().toString(36).slice(2, 5), l2 = 'L_lid_' + Math.random().toString(36).slice(2, 5);
        d.layers ||= [];
        d.layers.push({ id: l1, name: '外殼盒身', color: '#4a5568', visible: true, locked: false });
        if (st.lid) d.layers.push({ id: l2, name: '外殼上蓋', color: '#e2e8f0', visible: true, locked: false });

        let boxId;
        const base = makeNode('part', '外殼主體', { part: 'enclosure', l: '外殼長', w: '外殼寬', h: '外殼高', t: '外殼壁厚', r: st.r, posts: st.posts, lid: false }, { color: '#4a5568', layer: l1 });
        d.nodes.push(base); boxId = base.id;

        if (st.ears) {
          const e1 = makeNode('box', '左固定耳', { l: 12, w: 18, h: 3.5 }, { pos: ['-(外殼長/2 + 5)', 0, 0], color: '#4a5568' });
          const e2 = makeNode('box', '右固定耳', { l: 12, w: 18, h: 3.5 }, { pos: ['外殼長/2 + 5', 0, 0], color: '#4a5568' });
          const f = makeNode('fuse', '含固定耳盒身', {}, { in: [boxId, e1.id, e2.id], color: '#4a5568', layer: l1 });
          const h1 = makeNode('cylinder', '左耳孔', { d: 4.4, h: 6, angle: 360 }, { pos: ['-(外殼長/2 + 6)', 0, -1] });
          const h2 = makeNode('cylinder', '右耳孔', { d: 4.4, h: 6, angle: 360 }, { pos: ['外殼長/2 + 6', 0, -1] });
          const c = makeNode('cut', '外殼盒身', {}, { in: [f.id, h1.id, h2.id], color: '#4a5568', layer: l1 });
          d.nodes.push(e1, e2, f, h1, h2, c); boxId = c.id;
        }
        if (st.vents) {
          const slot = makeNode('box', '散熱槽', { l: 2.5, w: '外殼寬 + 4', h: '外殼高 * 0.45' }, { pos: [-16, 0, '外殼高 * 0.3'] });
          const arr = makeNode('linear', '散熱槽陣列', { nx: 7, dx: 5.3, ny: 1, dy: 0, nz: 1, dz: 0, center: false, merge: false }, { in: [slot.id] });
          const c = makeNode('cut', '外殼盒身（含散熱）', {}, { in: [boxId, arr.id], color: '#4a5568', layer: l1 });
          d.nodes.push(slot, arr, c); boxId = c.id;
        }
        if (st.usbc) {
          const usb = makeNode('box', 'USB-C開孔', { l: '外殼壁厚 + 6', w: 9.6, h: 3.8 }, { pos: ['外殼長/2', 0, '外殼壁厚 + 5'] });
          const c = makeNode('cut', '外殼盒身（含USB-C）', {}, { in: [boxId, usb.id], color: '#4a5568', layer: l1 });
          d.nodes.push(usb, c); boxId = c.id;
        }
        created.push(boxId);

        if (st.lid) {
          const lid = makeNode('box', '外殼上蓋', { l: '外殼長', w: '外殼寬', h: '外殼壁厚' }, { pos: [0, 0, '外殼高 + 0.2'], color: '#e2e8f0', layer: l2 });
          const lip = makeNode('box', '上蓋內止口', { l: '外殼長 - 2*外殼壁厚 - 0.5', w: '外殼寬 - 2*外殼壁厚 - 0.5', h: 2.5 }, { pos: [0, 0, '外殼高 - 2.3'], color: '#e2e8f0' });
          const lf = makeNode('fuse', '完整上蓋', {}, { in: [lid.id, lip.id], color: '#e2e8f0', layer: l2 });
          d.nodes.push(lid, lip, lf); created.push(lf.id);
        }
      });
      S.fit = true; select(created.map(id => ({ id })));
      dlg.close();
      toast('已建立參數化外殼盒！在左下角「設計變數」改長寬高會自動連動', 'ok');
    };

    body.replaceChildren(
      stepBar(['輸入外觀尺寸', '選擇附加機能', '自動分層生成'], 0),
      fld('外長 X (mm)', numInp(st.l, v => { st.l = v; }, 25, 240, 5)),
      fld('外寬 Y (mm)', numInp(st.w, v => { st.w = v; }, 25, 240, 5)),
      fld('外高 Z (mm)', numInp(st.h, v => { st.h = v; }, 12, 160, 5)),
      fld('壁厚 (mm)', numInp(st.t, v => { st.t = v; }, 1.2, 6, 0.2)),
      fld('外圓角 (mm)', numInp(st.r, v => { st.r = v; }, 0, 20, 1)),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.posts, onchange: e => { st.posts = e.target.checked; } }), '四角內部螺絲鎖固柱'),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.lid, onchange: e => { st.lid = e.target.checked; } }), '自動配對上蓋（獨立圖層，方便開關隱藏）'),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.ears, onchange: e => { st.ears = e.target.checked; } }), '左右壁掛安裝耳（附 M4 孔）'),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.vents, onchange: e => { st.vents = e.target.checked; } }), '兩側散熱通風格柵'),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.usbc, onchange: e => { st.usbc = e.target.checked; } }), '側面預開 USB-C 電源孔（9.6 × 3.8 mm）'),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('box'), '一鍵建立外殼盒')),
    );
  };
  draw();
  dlg = modal({ title: '📦 客製外殼盒精靈', cls: 'help', body });
}

// ================= 4. 運動動畫設定精靈 =================
export function motionWizard(ctx) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  if (!tops.length) { toast('目前沒有任何實體，請先建立或開啟一個模型'); return; }
  const first = tops.find(n => S.sel.some(s => s.id === n.id)) || tops[0];
  const m0 = first.motion || {};
  const st = {
    id: first.id,
    kind: m0.kind || 'rotate',
    axis: m0.axis || 'z',
    ratio: m0.ratio ?? 1,
    stroke: m0.stroke ?? 25,
    angle: m0.angle ?? 45,
    phase: m0.phase ?? 0,
    cx: m0.cx ?? (first.pos?.[0] ?? 0),
    cy: m0.cy ?? (first.pos?.[1] ?? 0),
    cz: m0.cz ?? (first.pos?.[2] ?? 0),
  };
  const body = h('div', { class: 'body' });
  let dlg;
  const pickNode = id => {
    st.id = id;
    const n = node(id), m = n?.motion || {};
    st.kind = m.kind || st.kind;
    st.axis = m.axis || 'z';
    st.cx = m.cx ?? (n?.pos?.[0] ?? 0);
    st.cy = m.cy ?? (n?.pos?.[1] ?? 0);
    st.cz = m.cz ?? (n?.pos?.[2] ?? 0);
    draw();
  };
  const draw = () => {
    const apply = (play) => {
      commit(() => {
        const q = node(st.id);
        if (!q) return;
        if (st.kind === 'none') { delete q.motion; return; }
        q.motion = {
          kind: st.kind, axis: st.axis,
          cx: st.cx, cy: st.cy, cz: st.cz, ratio: st.ratio,
          ...(st.kind === 'slide' ? { stroke: st.stroke, phase: st.phase } : {}),
          ...(st.kind === 'swing' ? { angle: st.angle, phase: st.phase } : {}),
        };
      });
      select([{ id: st.id }]);
      dlg.close();
      toast(`已設定「${node(st.id)?.name}」的運動規則`, 'ok');
      if (play && st.kind !== 'none' && !ctx.mo.playing) { const go = (n = 25) => ctx.mo.any ? ctx.mo.toggle() : n > 0 && setTimeout(() => go(n - 1), 150); setTimeout(go, 150); }
    };
    body.replaceChildren(
      stepBar(['選擇整顆零件', '選擇運動方式與方向', '套用並播放'], 0),
      h('p', { class: 'note', style: { marginTop: 0 } }, '直接從下方挑選「頂層零件」，不用擔心在 3D 畫面只點到其中一個面！'),
      fld('要動的零件', selInp(tops.map(n => [n.id, `${n.name}${n.motion?.kind ? '（已有運動）' : ''}`]), st.id, pickNode)),
      fld('運動方式', selInp([['rotate', '旋轉（齒輪、輪子、風扇）'], ['slide', '往復直線滑動（滑塊、活塞、抽屜）'], ['swing', '來回擺動（搖臂、門蓋、翅膀）'], ['none', '清除運動（改回固定不動）']], st.kind, v => { st.kind = v; draw(); })),
      st.kind !== 'none' && fld('運動軸向', selInp([['x', 'X 軸（左右）'], ['y', 'Y 軸（前後）'], ['z', 'Z 軸（上下）']], st.axis, v => { st.axis = v; draw(); })),
      st.kind === 'rotate' && fld('轉速比（負數＝反轉）', numInp(st.ratio, v => { st.ratio = v; }, -100, 100, 0.5), '主動件填 1；咬合從動齒輪填 -主動齒/從動齒'),
      st.kind === 'slide' && fld('滑動行程 (mm)', numInp(st.stroke, v => { st.stroke = v; }, -500, 500, 5)),
      st.kind === 'swing' && fld('擺動角度 (°)', numInp(st.angle, v => { st.angle = v; }, -360, 360, 5)),
      (st.kind === 'slide' || st.kind === 'swing') && fld('每圈往復次數', numInp(st.ratio, v => { st.ratio = v; }, 0.1, 20, 0.5)),
      (st.kind === 'rotate' || st.kind === 'swing') && h('div', {},
        h('div', { class: 'note', style: { margin: '8px 0 4px' } }, '旋轉軸心座標 (mm)（已自動帶入零件目前位置）'),
        h('div', { class: 'tri' },
          numInp(st.cx, v => { st.cx = v; }), numInp(st.cy, v => { st.cy = v; }), numInp(st.cz, v => { st.cz = v; }))),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '14px' } },
        h('button', { class: 'btn', onclick: () => apply(false) }, '只套用'),
        h('button', { class: 'btn pri', onclick: () => apply(true) }, ic('play'), '套用並播放')),
    );
  };
  draw();
  dlg = modal({ title: '🔄 運動動畫設定精靈', cls: 'help', body });
}

// ================= 5. 3D 列印關節與卡扣精靈 =================
export function pipWizard() {
  const st = { kind: 'living_hinge', tol: 0.35, size: 'std' };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      const k = st.size === 's' ? 0.75 : st.size === 'l' ? 1.35 : 1;
      const created = [];
      commit(d => {
        ensureVar(d, '列印間隙', st.tol);
        if (st.kind === 'living_hinge') {
          const n = makeNode('part', '一體活動鉸鏈', { part: 'living_hinge', L: r3(50 * k), w: r3(18 * k), t: r3(4 * k), knuckles: 5, gap: '列印間隙' }, { color: '#ee7b30' });
          d.nodes.push(n); created.push(n.id); d.whole = true;
        } else if (st.kind === 'dovetail_rail') {
          const n = makeNode('part', '燕尾滑軌組', { part: 'dovetail_rail', side: '成對組裝', w: r3(18 * k), h: r3(8 * k), L: r3(60 * k), ang: 60, gap: '列印間隙' });
          d.nodes.push(n); created.push(n.id);
        } else if (st.kind === 'ball_joint') {
          const n = makeNode('part', '萬向球頭關節', { part: 'ball_joint', side: '成對', d: r3(14 * k), neck: r3(7 * k), wall: r3(3 * k), gap: '列印間隙' });
          d.nodes.push(n); created.push(n.id);
        } else {
          const n = makeNode('part', '彈性卡扣', { part: 'snap_clip', L: r3(20 * k), w: r3(8 * k), t: r3(2.2 * k), hook: r3(2.5 * k), base: r3(4 * k) });
          d.nodes.push(n); created.push(n.id);
        }
      });
      S.fit = true; select(created.map(id => ({ id })));
      dlg.close();
      toast('已建立 3D 列印可動機構並加入「列印間隙」變數！', 'ok');
    };
    body.replaceChildren(
      stepBar(['選擇可動結構', '挑選印表機公差', '一鍵生成'], 0),
      fld('結構類型', selInp([
        ['living_hinge', '一體活動鉸鏈（Print-in-Place 免組裝）'],
        ['dovetail_rail', '燕尾滑軌（公軌＋母槽成對）'],
        ['ball_joint', '萬向球頭關節（球頭＋球窩）'],
        ['snap_clip', '彈性懸臂卡扣（Snap-Fit）'],
      ], st.kind, v => { st.kind = v; draw(); })),
      fld('列印間隙預設', selInp([
        [0.2, '緊配 0.20 mm（精密調校印表機／拆件壓配）'],
        [0.3, '標準 0.30 mm（一般 PLA 滑動配合）'],
        [0.35, '一體原位列印 0.35 mm（推薦，防水平黏死）'],
        [0.45, '寬鬆 0.45 mm（大噴嘴 0.6mm 或 PETG）'],
      ], st.tol, v => { st.tol = +v; draw(); })),
      fld('尺寸等級', selInp([['s', '迷你（0.75×）'], ['std', '標準（1×）'], ['l', '加大型（1.35×）']], st.size, v => { st.size = v; draw(); })),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('part'), '建立機構')),
    );
  };
  draw();
  dlg = modal({ title: '🧩 3D 列印關節與卡扣精靈', cls: 'help', body });
}

// ================= 6. 文字浮雕／凹刻精靈 =================
export function textEmbossWizard(ctx) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  const selTop = tops.find(n => S.sel.some(s => s.id === n.id));
  const st = { text: 'EasyCAD', size: 10, depth: 1.4, mode: 'emboss', targetId: selTop?.id || '' };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      if (!st.text.trim()) { toast('請輸入文字內容', 'err'); return; }
      const target = st.targetId ? node(st.targetId) : null;
      let cx = 0, cy = 0, topZ = 0;
      if (target) {
        const b = ctx.vp.box([target.id]);
        if (!b.isEmpty()) { cx = r3((b.min.x + b.max.x) / 2); cy = r3((b.min.y + b.max.y) / 2); topZ = r3(b.max.z); }
      }
      const created = [];
      commit(d => {
        const z = st.mode === 'engrave' ? r3(topZ - st.depth) : r3(topZ - 0.15);
        const tn = makeNode('text', `文字「${st.text.slice(0, 8)}」`, { text: st.text, size: st.size, h: st.depth + 0.3, font: 'Arial' }, { pos: [cx, cy, z], color: '#ee7b30' });
        d.nodes.push(tn);
        if (target && st.mode !== 'free') {
          const op = st.mode === 'emboss' ? 'fuse' : 'cut';
          const out = makeNode(op, `${target.name}（${st.mode === 'emboss' ? '浮雕' : '凹刻'}）`, {}, { in: [target.id, tn.id], color: target.color });
          d.nodes.push(out); created.push(out.id);
        } else created.push(tn.id);
      });
      select(created.map(id => ({ id })));
      dlg.close();
      toast(`已完成文字「${st.text}」${st.mode === 'emboss' ? '浮雕' : st.mode === 'engrave' ? '凹刻' : ''}`, 'ok');
    };
    body.replaceChildren(
      fld('文字內容', h('input', { type: 'text', value: st.text, oninput: e => { st.text = e.target.value; } })),
      fld('字高 (mm)', numInp(st.size, v => { st.size = v; }, 2, 100, 1)),
      fld('凸起／凹刻深度 (mm)', numInp(st.depth, v => { st.depth = v; }, 0.4, 20, 0.2)),
      fld('目標零件（自動置中於頂面）', selInp([['', '獨立立體文字'], ...tops.map(n => [n.id, n.name])], st.targetId, v => { st.targetId = v; draw(); })),
      st.targetId && fld('加工方式', selInp([['emboss', '浮雕凸字（與零件聯集）'], ['engrave', '凹刻陰字（從零件頂面切除）'], ['free', '保留為獨立物件（方便多色列印）']], st.mode, v => { st.mode = v; })),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('text'), '套用文字')),
    );
  };
  draw();
  dlg = modal({ title: '🔤 文字浮雕／凹刻精靈', cls: 'help', body });
}

// ================= 7. 一鍵方便加工工具 =================
export function toleranceGaugeTool() {
  const gaps = [0.15, 0.20, 0.25, 0.30, 0.35, 0.40];
  const created = [];
  commit(d => {
    const base = makeNode('box', '公差測試板', { l: 96, w: 26, h: 6 }, { pos: [0, 0, 0], color: '#2b3038' });
    const holes = [], pegs = [];
    gaps.forEach((g, i) => {
      const x = r3(-37.5 + i * 15);
      const h1 = makeNode('cylinder', `孔_${g}`, { d: r3(8 + 2 * g), h: 8, angle: 360 }, { pos: [x, 0, -1] });
      const p1 = makeNode('cylinder', `測試銷_${g}`, { d: 8, h: 10, angle: 360 }, { pos: [x, 0, 0], color: '#ee7b30' });
      const cap = makeNode('cylinder', `測試帽_${g}`, { d: 10.5, h: 2, angle: 360 }, { pos: [x, 0, 8], color: '#ee7b30' });
      const pf = makeNode('fuse', `間隙${g}mm銷`, {}, { in: [p1.id, cap.id], color: '#ee7b30' });
      holes.push(h1); pegs.push(p1, cap, pf);
      created.push(pf.id);
    });
    const board = makeNode('cut', '3D列印間隙測試盤（0.15~0.40mm）', {}, { in: [base.id, ...holes.map(x => x.id)], color: '#2b3038' });
    d.nodes.push(base, ...holes, board, ...pegs);
    created.unshift(board.id);
    d.whole = true;
  });
  S.fit = true; select(created.map(id => ({ id })));
  toast('已產生 0.15～0.40 mm 公差測試盤！印完試轉各銷即可找出你的印表機最佳間隙', 'ok');
}

export function quickFlangeTool(ctx) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  const t = tops.find(n => S.sel.some(s => s.id === n.id)) || (tops.length === 1 ? tops[0] : null);
  if (!t) { toast('請先選取一個頂層實體，再點「一鍵加底座法蘭」'); return; }
  const b = ctx.vp.box([t.id]);
  if (b.isEmpty()) return;
  const cx = r3((b.min.x + b.max.x) / 2), cy = r3((b.min.y + b.max.y) / 2), z0 = r3(b.min.z);
  const fl = r3(b.max.x - b.min.x + 22), fw = r3(b.max.y - b.min.y + 22);
  let outId;
  commit(d => {
    const plate = makeNode('box', '底座板', { l: fl, w: fw, h: 4 }, { pos: [cx, cy, z0] });
    const f1 = makeNode('fillet', '圓角底座', { r: 4, edges: 'vertical' }, { in: [plate.id] });
    const f2 = makeNode('fuse', '加底座', {}, { in: [t.id, f1.id], color: t.color });
    const hx = r3(fl / 2 - 5.5), hy = r3(fw / 2 - 5.5);
    const hs = [[-hx, -hy], [hx, -hy], [hx, hy], [-hx, hy]].map(([dx, dy], i) => makeNode('cylinder', `安裝孔${i + 1}`, { d: 4.4, h: 6, angle: 360 }, { pos: [r3(cx + dx), r3(cy + dy), z0 - 1] }));
    const cut = makeNode('cut', `${t.name}（含底座）`, {}, { in: [f2.id, ...hs.map(x => x.id)], color: t.color });
    d.nodes.push(plate, f1, f2, ...hs, cut);
    outId = cut.id;
  });
  select([{ id: outId }]);
  toast(`已為「${t.name}」加上 4 孔圓角安裝底座`, 'ok');
}

export function quickEdgeTool(kind) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  const t = tops.find(n => S.sel.some(s => s.id === n.id)) || (tops.length === 1 ? tops[0] : null);
  if (!t) { toast('請先選取一個實體'); return; }
  let outId;
  commit(d => {
    const n = kind === 'fillet'
      ? makeNode('fillet', `${t.name}（快速圓角）`, { r: 2, edges: 'vertical' }, { in: [t.id], color: t.color })
      : makeNode('chamfer', `${t.name}（快速倒角）`, { dist: 1, edges: 'ends' }, { in: [t.id], color: t.color });
    d.nodes.push(n); outId = n.id;
  });
  select([{ id: outId }]);
  toast(`已套用快速${kind === 'fillet' ? '圓角（R=2mm）' : '倒角（1mm）'}，可在右側微調尺寸`, 'ok');
}

export function autoColorLayersTool() {
  const tops = roots().filter(n => n.type !== 'sketch');
  if (!tops.length) { toast('目前沒有實體可以分類'); return; }
  commit(d => {
    d.layers = [];
    tops.forEach((n, i) => {
      const col = PAL[i % PAL.length], lid = 'L' + (i + 1);
      d.layers.push({ id: lid, name: n.name, color: col, visible: true, locked: false });
      n.layer = lid; n.color = col;
    });
  });
  toast(`已自動為 ${tops.length} 個零件分色並建立獨立圖層`, 'ok');
}

export function dropAllToGroundTool(ctx) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  if (!tops.length) { toast('目前沒有顯示中的實體'); return; }
  commit(() => {
    for (const n of tops) {
      const b = ctx.vp.box([n.id]);
      if (b.isEmpty() || Math.abs(b.min.z) < 1e-4) continue;
      n.pos ||= [0, 0, 0];
      if (typeof n.pos[2] === 'number') n.pos[2] = r3(n.pos[2] - b.min.z);
    }
  });
  toast(`已將 ${tops.length} 個頂層零件全部貼齊 Z=0 地面`, 'ok');
}

// ================= 8. Gridfinity 收納系統精靈 =================
export function gridfinityWizard() {
  const st = { nx: 2, ny: 2, u: 4, t: 1.6, magnet: true, divX: 2, divY: 1 };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const L = r3(st.nx * 42 - 0.5), W = r3(st.ny * 42 - 0.5), H = st.u * 7;
    const build = () => {
      const created = [];
      commit(d => {
        const bin = makeNode('part', `Gridfinity ${st.nx}×${st.ny} (${st.u}U)`, { part: 'gridfinity_bin', nx: st.nx, ny: st.ny, u: st.u, t: st.t, magnet: st.magnet }, { color: '#2a9d9a' });
        d.nodes.push(bin);
        const walls = [];
        for (let i = 1; i < st.divX; i++) {
          const x = r3(-L / 2 + (L * i) / st.divX);
          const w = makeNode('box', `X分隔板${i}`, { l: st.t, w: r3(W - 2 * st.t + 0.4), h: r3(H - 8) }, { pos: [x, 0, 6.6], color: '#2a9d9a' });
          d.nodes.push(w); walls.push(w.id);
        }
        for (let j = 1; j < st.divY; j++) {
          const y = r3(-W / 2 + (W * j) / st.divY);
          const w = makeNode('box', `Y分隔板${j}`, { l: r3(L - 2 * st.t + 0.4), w: st.t, h: r3(H - 8) }, { pos: [0, y, 6.6], color: '#2a9d9a' });
          d.nodes.push(w); walls.push(w.id);
        }
        if (walls.length) {
          const f = makeNode('fuse', `Gridfinity ${st.nx}×${st.ny} 分隔盒`, {}, { in: [bin.id, ...walls], color: '#2a9d9a' });
          d.nodes.push(f); created.push(f.id);
        } else created.push(bin.id);
      });
      S.fit = true; select(created.map(id => ({ id })));
      dlg.close();
      toast(`已建立 Gridfinity ${st.nx}×${st.ny} (${L}×${W}×${H} mm) 收納盒`, 'ok');
    };
    body.replaceChildren(
      stepBar(['選擇格數與高度', '設定內部分隔', '一鍵生成標準盒'], 0),
      fld('X 格數 (×42 mm)', numInp(st.nx, v => { st.nx = Math.max(1, Math.min(5, Math.round(v))); draw(); }, 1, 5, 1)),
      fld('Y 格數 (×42 mm)', numInp(st.ny, v => { st.ny = Math.max(1, Math.min(5, Math.round(v))); draw(); }, 1, 5, 1)),
      fld('高度單位 U (×7 mm)', numInp(st.u, v => { st.u = Math.max(2, Math.min(10, Math.round(v))); draw(); }, 2, 10, 1)),
      fld('壁厚 (mm)', numInp(st.t, v => { st.t = v; }, 1.0, 3.5, 0.2)),
      fld('X 方向分格數', numInp(st.divX, v => { st.divX = Math.max(1, Math.min(6, Math.round(v))); draw(); }, 1, 6, 1)),
      fld('Y 方向分格數', numInp(st.divY, v => { st.divY = Math.max(1, Math.min(6, Math.round(v))); draw(); }, 1, 6, 1)),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.magnet, onchange: e => { st.magnet = e.target.checked; } }), '底部預留 6×2 mm 釹磁鐵孔'),
      h('div', { class: 'gtop', style: { margin: '10px 0', fontSize: '12px' } }, `總尺寸 ${L} × ${W} × ${H} mm · 共 ${st.divX * st.divY} 個儲物格`),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end' } }, h('button', { class: 'btn pri', onclick: build }, ic('box'), '建立 Gridfinity 收納盒')),
    );
  };
  draw();
  dlg = modal({ title: '🗂️ Gridfinity 收納系統精靈', cls: 'help', body });
}

// ================= 9. 散熱孔／蜂巢開孔精靈 =================
export function ventPatternWizard(ctx) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  if (!tops.length) { toast('請先建立或選取一個實體再打散熱孔'); return; }
  const selTop = tops.find(n => S.sel.some(s => s.id === n.id)) || tops[0];
  const st = { targetId: selTop.id, kind: 'hex', nx: 5, ny: 4, size: 6, pitch: 8.5 };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      const t = node(st.targetId);
      if (!t) return;
      const b = ctx.vp.box([t.id]);
      const cx = b.isEmpty() ? 0 : r3((b.min.x + b.max.x) / 2);
      const cy = b.isEmpty() ? 0 : r3((b.min.y + b.max.y) / 2);
      const z0 = b.isEmpty() ? -1 : r3(b.min.z - 1);
      const zh = b.isEmpty() ? 30 : r3(b.max.z - b.min.z + 2);
      let outId;
      commit(d => {
        const cuts = [];
        for (let ix = 0; ix < st.nx; ix++) {
          for (let iy = 0; iy < st.ny; iy++) {
            const ox = st.kind === 'hex' && iy % 2 === 1 ? st.pitch * 0.5 : 0;
            const x = r3(cx + (ix - (st.nx - 1) / 2) * st.pitch + ox);
            const y = r3(cy + (iy - (st.ny - 1) / 2) * (st.kind === 'hex' ? st.pitch * 0.866 : st.pitch));
            const c = st.kind === 'hex'
              ? makeNode('prism', `蜂巢孔_${ix}_${iy}`, { n: 6, d: st.size, h: zh }, { pos: [x, y, z0] })
              : st.kind === 'slot'
                ? makeNode('box', `格柵槽_${ix}_${iy}`, { l: st.size * 0.45, w: st.pitch * 0.78, h: zh }, { pos: [x, y, z0] })
                : makeNode('cylinder', `圓孔_${ix}_${iy}`, { d: st.size, h: zh, angle: 360 }, { pos: [x, y, z0] });
            d.nodes.push(c); cuts.push(c.id);
          }
        }
        const res = makeNode('cut', `${t.name}（散熱開孔）`, {}, { in: [t.id, ...cuts], color: t.color });
        d.nodes.push(res); outId = res.id;
      });
      select([{ id: outId }]);
      dlg.close();
      toast(`已完成 ${st.nx * st.ny} 個${st.kind === 'hex' ? '六角蜂巢' : st.kind === 'slot' ? '格柵' : '圓形'}散熱開孔`, 'ok');
    };
    body.replaceChildren(
      stepBar(['選擇目標零件', '挑選孔型與陣列', '自動置中開孔'], 0),
      fld('目標零件', selInp(tops.map(n => [n.id, n.name]), st.targetId, v => { st.targetId = v; })),
      fld('開孔樣式', selInp([['hex', '六角蜂巢孔（高透氣＋高強度）'], ['round', '圓孔矩陣'], ['slot', '長條通風格柵']], st.kind, v => { st.kind = v; draw(); })),
      fld('X 方向數量', numInp(st.nx, v => { st.nx = Math.max(1, Math.min(12, Math.round(v))); }, 1, 12, 1)),
      fld('Y 方向數量', numInp(st.ny, v => { st.ny = Math.max(1, Math.min(12, Math.round(v))); }, 1, 12, 1)),
      fld('單孔尺寸 (mm)', numInp(st.size, v => { st.size = v; }, 1.5, 40, 0.5)),
      fld('孔中心距 (mm)', numInp(st.pitch, v => { st.pitch = v; }, 2.5, 60, 0.5)),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('cut'), '執行散熱開孔')),
    );
  };
  draw();
  dlg = modal({ title: '🧱 散熱孔／蜂巢開孔精靈', cls: 'help', body });
}

// ================= 10. 參數化容器／罐盒精靈 =================
export function containerWizard() {
  const st = { shape: 'cyl', d: 64, h: 55, t: 2.4, lid: true, drain: false };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      const created = [];
      commit(d => {
        ensureVar(d, '容器外徑', st.d); ensureVar(d, '容器高度', st.h); ensureVar(d, '容器壁厚', st.t);
        const l1 = 'L_cup_' + Math.random().toString(36).slice(2, 5), l2 = 'L_cap_' + Math.random().toString(36).slice(2, 5);
        d.layers ||= [];
        d.layers.push({ id: l1, name: '容器本體', color: '#2a9d9a', visible: true, locked: false });
        if (st.lid) d.layers.push({ id: l2, name: '容器上蓋', color: '#ee7b30', visible: true, locked: false });

        const mk = (name, dExpr, hExpr, zExpr) => st.shape === 'cyl'
          ? makeNode('cylinder', name, { d: dExpr, h: hExpr, angle: 360 }, { pos: [0, 0, zExpr] })
          : makeNode('prism', name, { n: st.shape === 'hex' ? 6 : 8, d: dExpr, h: hExpr }, { pos: [0, 0, zExpr] });

        const out = mk('容器外形', '容器外徑', '容器高度', 0);
        const inn = mk('容器內腔', '容器外徑 - 2*容器壁厚', '容器高度', '容器壁厚');
        const cuts = [inn.id];
        d.nodes.push(out, inn);
        if (st.drain) {
          const dh = makeNode('cylinder', '瀝水孔', { d: 6, h: '容器壁厚 + 2', angle: 360 }, { pos: [0, 0, -1] });
          d.nodes.push(dh); cuts.push(dh.id);
        }
        const cup = makeNode('cut', '容器本體', {}, { in: [out.id, ...cuts], color: '#2a9d9a', layer: l1 });
        d.nodes.push(cup); created.push(cup.id);

        if (st.lid) {
          const top = mk('上蓋頂盤', '容器外徑', '容器壁厚 + 1', '容器高度 + 0.3');
          const plug = mk('上蓋內止口', '容器外徑 - 2*容器壁厚 - 0.5', 4, '容器高度 - 3.7');
          const knob = makeNode('cylinder', '上蓋提鈕', { d: 14, h: 7, angle: 360 }, { pos: [0, 0, '容器高度 + 容器壁厚 + 1.2'] });
          const lidF = makeNode('fuse', '容器上蓋', {}, { in: [top.id, plug.id, knob.id], color: '#ee7b30', layer: l2 });
          d.nodes.push(top, plug, knob, lidF); created.push(lidF.id);
        }
      });
      S.fit = true; select(created.map(id => ({ id })));
      dlg.close();
      toast('已建立參數化容器！可隨時在左下角調整外徑、高度與壁厚', 'ok');
    };
    body.replaceChildren(
      stepBar(['選擇外型輪廓', '設定尺寸與上蓋', '自動分層生成'], 0),
      fld('外型', selInp([['cyl', '圓柱罐'], ['hex', '六角造型盒'], ['oct', '八角造型盒']], st.shape, v => { st.shape = v; })),
      fld('外徑 (mm)', numInp(st.d, v => { st.d = v; }, 20, 220, 2)),
      fld('高度 (mm)', numInp(st.h, v => { st.h = v; }, 15, 180, 5)),
      fld('壁厚 (mm)', numInp(st.t, v => { st.t = v; }, 1.2, 8, 0.2)),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.lid, onchange: e => { st.lid = e.target.checked; } }), '附內止口提鈕上蓋（獨立圖層）'),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.drain, onchange: e => { st.drain = e.target.checked; } }), '底部開 Ø6 mm 瀝水孔（盆栽／筆筒適用）'),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('cylinder'), '一鍵建立容器')),
    );
  };
  draw();
  dlg = modal({ title: '🏺 參數化容器／罐盒精靈', cls: 'help', body });
}

// ================= 11. L 型／U 型支架精靈 =================
export function bracketWizard() {
  const st = { kind: 'L', L: 45, W: 28, H: 38, t: 4.5, hole: 4.5 };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      let outId;
      commit(d => {
        ensureVar(d, '支架板厚', st.t);
        if (st.kind === 'L') {
          const n = makeNode('part', 'L 型加強角架', { part: 'corner_gusset', L: st.L, w: st.W, t: '支架板厚', hole: st.hole }, { color: '#2f6fdb' });
          d.nodes.push(n); outId = n.id;
        } else if (st.kind === 'U') {
          const base = makeNode('box', 'U 槽底板', { l: st.L, w: st.W, h: '支架板厚' }, { pos: [0, 0, 0] });
          const w1 = makeNode('box', '左側壁', { l: '支架板厚', w: st.W, h: st.H }, { pos: [r3(-(st.L - st.t) / 2), 0, 0] });
          const w2 = makeNode('box', '右側壁', { l: '支架板厚', w: st.W, h: st.H }, { pos: [r3((st.L - st.t) / 2), 0, 0] });
          const f = makeNode('fuse', 'U 槽本體', {}, { in: [base.id, w1.id, w2.id] });
          const h0 = makeNode('cylinder', '底部固定孔', { d: st.hole, h: st.t + 4, angle: 360 }, { pos: [0, 0, -1] });
          const h1 = makeNode('cylinder', '側面貫穿軸孔', { d: st.hole, h: st.L + 4, angle: 360 }, { pos: [r3(-st.L / 2 - 2), 0, r3(st.H * 0.65)], rot: [0, 90, 0] });
          const c = makeNode('cut', 'U 型夾持支架', {}, { in: [f.id, h0.id, h1.id], color: '#2f6fdb' });
          d.nodes.push(base, w1, w2, f, h0, h1, c); outId = c.id;
        } else {
          const n = makeNode('part', '壁掛承重掛鉤', { part: 'wall_hook', w: st.W, depth: st.L, t: '支架板厚' }, { color: '#2b3038' });
          d.nodes.push(n); outId = n.id;
        }
      });
      S.fit = true; select([{ id: outId }]);
      dlg.close();
      toast('已建立參數化支架！', 'ok');
    };
    body.replaceChildren(
      stepBar(['選擇支架類型', '調整尺寸與孔徑', '一鍵建立'], 0),
      fld('支架樣式', selInp([['L', 'L 型雙肋加強角架'], ['U', 'U 型夾持槽座（含底孔＋側軸孔）'], ['hook', '壁掛承重掛鉤']], st.kind, v => { st.kind = v; draw(); })),
      fld(st.kind === 'hook' ? '掛臂深度 (mm)' : '長度 (mm)', numInp(st.L, v => { st.L = v; }, 16, 200, 2)),
      fld('寬度 (mm)', numInp(st.W, v => { st.W = v; }, 10, 120, 2)),
      st.kind === 'U' && fld('側壁高度 (mm)', numInp(st.H, v => { st.H = v; }, 15, 140, 2)),
      fld('板厚 (mm)', numInp(st.t, v => { st.t = v; }, 2, 12, 0.5)),
      st.kind !== 'hook' && fld('安裝孔徑 (mm)', selInp([[3.4, 'M3 過孔 (Ø3.4)'], [4.5, 'M4 過孔 (Ø4.5)'], [5.5, 'M5 過孔 (Ø5.5)'], [6.6, 'M6 過孔 (Ø6.6)']], st.hole, v => { st.hole = +v; })),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('box'), '建立支架')),
    );
  };
  draw();
  dlg = modal({ title: '📐 L 型／U 型支架精靈', cls: 'help', body });
}

// ================= 12. 曲柄滑塊連桿精靈（含真實公式動畫）=================
export function linkageWizard(ctx) {
  const st = { r: 18, L: 52, h: 6, anim: true };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const ok = st.L >= st.r * 1.8;
    const build = () => {
      if (!ok) { toast(`連桿長 L 須至少為曲柄半徑 r 的 1.8 倍（>= ${r3(st.r * 1.8)} mm）`, 'err'); return; }
      const created = [];
      commit(d => {
        ensureVar(d, '曲柄半徑', st.r); ensureVar(d, '連桿長度', st.L);
        // 底座導軌
        const base = makeNode('box', '導軌底板', { l: r3(st.r + st.L + 50), w: 34, h: 4 }, { pos: [r3((st.r + st.L) / 2), 0, 0], color: '#2b3038' });
        const pin0 = makeNode('cylinder', '曲柄主軸', { d: 5.6, h: st.h + 5, angle: 360 }, { pos: [0, 0, 0] });
        const g1 = makeNode('box', '上導條', { l: r3(st.r * 2 + 28), w: 5, h: st.h + 2 }, { pos: [r3(st.L), 11.5, 4] });
        const g2 = makeNode('box', '下導條', { l: r3(st.r * 2 + 28), w: 5, h: st.h + 2 }, { pos: [r3(st.L), -11.5, 4] });
        const baseF = makeNode('fuse', '曲柄滑塊導軌座', {}, { in: [base.id, pin0.id, g1.id, g2.id], color: '#2b3038' });
        // 旋轉曲柄（t=0 在 +X 方向）
        const cArm = makeNode('box', '曲柄臂', { l: '曲柄半徑', w: 10, h: st.h }, { pos: ['曲柄半徑/2', 0, 4.4] });
        const cH1 = makeNode('cylinder', '曲柄端1', { d: 10, h: st.h, angle: 360 }, { pos: [0, 0, 4.4] });
        const cH2 = makeNode('cylinder', '曲柄端2', { d: 10, h: st.h, angle: 360 }, { pos: ['曲柄半徑', 0, 4.4] });
        const cPin = makeNode('cylinder', '曲柄銷', { d: 4.6, h: st.h * 2 + 1, angle: 360 }, { pos: ['曲柄半徑', 0, 4.4] });
        const cF = makeNode('fuse', '曲柄本體', {}, { in: [cArm.id, cH1.id, cH2.id, cPin.id] });
        const cHole = makeNode('cylinder', '主軸孔', { d: 6.2, h: st.h + 2, angle: 360 }, { pos: [0, 0, 3.4] });
        const crank = makeNode('cut', '旋轉曲柄', {}, {
          in: [cF.id, cHole.id], color: '#ee7b30',
          ...(st.anim ? { motion: { kind: 'rotate', axis: 'z', cx: 0, cy: 0, cz: 0, ratio: 1 } } : {}),
        });
        // 連桿（t=0 連接 (r,0) 到 (r+L,0)）
        const zRod = r3(4.4 + st.h + 0.4);
        const rArm = makeNode('box', '連桿身', { l: '連桿長度', w: 8, h: st.h }, { pos: ['曲柄半徑 + 連桿長度/2', 0, zRod] });
        const rE1 = makeNode('cylinder', '連桿端1', { d: 9, h: st.h, angle: 360 }, { pos: ['曲柄半徑', 0, zRod] });
        const rE2 = makeNode('cylinder', '連桿端2', { d: 9, h: st.h, angle: 360 }, { pos: ['曲柄半徑 + 連桿長度', 0, zRod] });
        const rF = makeNode('fuse', '連桿合體', {}, { in: [rArm.id, rE1.id, rE2.id] });
        const rH1 = makeNode('cylinder', '連桿孔1', { d: 5.2, h: st.h + 2, angle: 360 }, { pos: ['曲柄半徑', 0, zRod - 1] });
        const rH2 = makeNode('cylinder', '連桿孔2', { d: 5.2, h: st.h + 2, angle: 360 }, { pos: ['曲柄半徑 + 連桿長度', 0, zRod - 1] });
        const rod = makeNode('cut', '連桿', {}, {
          in: [rF.id, rH1.id, rH2.id], color: '#2a9d9a',
          ...(st.anim ? {
            motion: {
              kind: 'path', axis: 'z', cx: '曲柄半徑', cy: 0, cz: 0, turns: 1,
              let: 'x0=曲柄半徑*cos(q); y0=曲柄半徑*sin(q); px=x0+sqrt(連桿長度*連桿長度-y0*y0)',
              x: 'x0', y: 'y0', z: '0', a: 'atan2(-y0, px-x0)',
            },
          } : {}),
        });
        // 往復滑塊（t=0 在 x = r + L）
        const sBox = makeNode('box', '滑塊本體', { l: 18, w: 17.2, h: st.h }, { pos: ['曲柄半徑 + 連桿長度', 0, 4.4] });
        const sPin = makeNode('cylinder', '滑塊銷', { d: 4.6, h: st.h * 2 + 1, angle: 360 }, { pos: ['曲柄半徑 + 連桿長度', 0, 4.4] });
        const slider = makeNode('fuse', '往復活塞滑塊', {}, {
          in: [sBox.id, sPin.id], color: '#e8b93a',
          ...(st.anim ? {
            motion: {
              kind: 'path', axis: 'z', cx: 0, cy: 0, cz: 0, turns: 1,
              let: 'x0=曲柄半徑*cos(q); y0=曲柄半徑*sin(q)',
              x: 'x0+sqrt(連桿長度*連桿長度-y0*y0)', y: '0', z: '0', a: '0',
            },
          } : {}),
        });
        d.nodes.push(base, pin0, g1, g2, baseF, cArm, cH1, cH2, cPin, cF, cHole, crank, rArm, rE1, rE2, rF, rH1, rH2, rod, sBox, sPin, slider);
        created.push(baseF.id, crank.id, rod.id, slider.id);
      });
      S.fit = true; select(created.map(id => ({ id })));
      dlg.close();
      toast('已建立完整 4 件曲柄滑塊連桿機構＋真實公式動畫！', 'ok');
      if (st.anim) { const go = (n = 25) => ctx.mo.any ? ctx.mo.toggle() : n > 0 && setTimeout(() => go(n - 1), 150); setTimeout(go, 200); }
    };
    body.replaceChildren(
      stepBar(['設定曲柄與連桿', '自動生成 4 件機構', '公式運動動畫'], 0),
      fld('曲柄半徑 r (mm)', numInp(st.r, v => { st.r = v; draw(); }, 8, 60, 1)),
      fld('連桿長度 L (mm)', numInp(st.L, v => { st.L = v; draw(); }, 18, 160, 2)),
      fld('零件厚度 (mm)', numInp(st.h, v => { st.h = v; }, 3, 18, 1)),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.anim, onchange: e => { st.anim = e.target.checked; } }), '自動套用精準三角函數公式運動（path）並立即播放'),
      h('div', { class: ok ? 'gtop' : 'errbox', style: { margin: '10px 0', fontSize: '12px' } }, ok ? `滑塊往復總行程 = ${r3(st.r * 2)} mm` : `連桿長度須 >= ${r3(st.r * 1.8)} mm 才不會卡死`),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end' } }, h('button', { class: 'btn pri', onclick: build }, ic('play'), '建立連桿機構')),
    );
  };
  draw();
  dlg = modal({ title: '🔗 曲柄滑塊連桿精靈', cls: 'help', body });
}

// ================= 13. 銘牌／鑰匙圈吊牌精靈 =================
export function nameplateWizard() {
  const st = { text: 'EASYCAD', l: 64, w: 24, t: 3, rim: true, hole: true };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      if (!st.text.trim()) { toast('請輸入文字', 'err'); return; }
      const created = [];
      commit(d => {
        const l1 = 'L_tag_b_' + Math.random().toString(36).slice(2, 5), l2 = 'L_tag_t_' + Math.random().toString(36).slice(2, 5);
        d.layers ||= [];
        d.layers.push({ id: l1, name: '吊牌底板', color: '#2b3038', visible: true, locked: false });
        d.layers.push({ id: l2, name: '凸字與外框（換色）', color: '#ee7b30', visible: true, locked: false });

        const b0 = makeNode('box', '底板', { l: st.l, w: st.w, h: st.t }, { pos: [0, 0, 0] });
        const bf = makeNode('fillet', '圓角底板', { r: Math.min(6, st.w * 0.35), edges: 'vertical' }, { in: [b0.id], color: '#2b3038', layer: l1 });
        d.nodes.push(b0, bf);
        let baseId = bf.id;
        if (st.hole) {
          const kh = makeNode('cylinder', '鑰匙圈孔', { d: 4.8, h: st.t + 4, angle: 360 }, { pos: [r3(-st.l / 2 + 6.5), 0, -1] });
          const bc = makeNode('cut', '吊牌底板', {}, { in: [bf.id, kh.id], color: '#2b3038', layer: l1 });
          d.nodes.push(kh, bc); baseId = bc.id;
        }
        created.push(baseId);

        const tx = makeNode('text', `文字「${st.text}」`, { text: st.text, size: r3(Math.min(st.w * 0.48, (st.l - 18) / Math.max(3, st.text.length) * 1.3)), h: 1.4, font: 'Arial' }, { pos: [st.hole ? 3.5 : 0, 0, st.t], color: '#ee7b30', layer: l2 });
        d.nodes.push(tx);
        if (st.rim) {
          const ro = makeNode('box', '外框外', { l: st.l, w: st.w, h: 1.4 }, { pos: [0, 0, st.t] });
          const rof = makeNode('fillet', '外框圓角', { r: Math.min(6, st.w * 0.35), edges: 'vertical' }, { in: [ro.id] });
          const ri = makeNode('box', '外框內', { l: st.l - 4, w: st.w - 4, h: 2 }, { pos: [0, 0, st.t - 0.2] });
          const rif = makeNode('fillet', '外框內圓角', { r: Math.max(1, Math.min(4, st.w * 0.35 - 2)), edges: 'vertical' }, { in: [ri.id] });
          const rim = makeNode('cut', '立體外框', {}, { in: [rof.id, rif.id], color: '#ee7b30', layer: l2 });
          const topF = makeNode('fuse', '文字與外框（第二色）', {}, { in: [rim.id, tx.id], color: '#ee7b30', layer: l2 });
          d.nodes.push(ro, rof, ri, rif, rim, topF);
          created.push(topF.id);
        } else created.push(tx.id);
      });
      S.fit = true; select(created.map(id => ({ id })));
      dlg.close();
      toast('已建立雙色銘牌吊牌（已自動分 2 個圖層，直接支援多色列印）！', 'ok');
    };
    body.replaceChildren(
      fld('文字內容', h('input', { type: 'text', value: st.text, oninput: e => { st.text = e.target.value; } })),
      fld('長度 (mm)', numInp(st.l, v => { st.l = v; }, 30, 180, 2)),
      fld('寬度 (mm)', numInp(st.w, v => { st.w = v; }, 14, 80, 2)),
      fld('底板厚 (mm)', numInp(st.t, v => { st.t = v; }, 1.6, 8, 0.4)),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.rim, onchange: e => { st.rim = e.target.checked; } }), '加上立體凸邊外框'),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.hole, onchange: e => { st.hole = e.target.checked; } }), '左側開 Ø4.8 mm 鑰匙環吊孔'),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('text'), '建立銘牌／鑰匙圈')),
    );
  };
  draw();
  dlg = modal({ title: '🏷️ 銘牌／鑰匙圈吊牌精靈', cls: 'help', body });
}

// ================= 更多一鍵方便工具 =================
export function mirrorPairTool() {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  const t = tops.find(n => S.sel.some(s => s.id === n.id)) || (tops.length === 1 ? tops[0] : null);
  if (!t) { toast('請先選取一個頂層實體'); return; }
  let outId;
  commit(d => {
    const n = makeNode('mirror', `${t.name}（左右對稱成對）`, { plane: 'YZ', offset: 0, copy: true }, { in: [t.id], color: t.color });
    d.nodes.push(n); outId = n.id;
  });
  select([{ id: outId }]);
  toast(`已將「${t.name}」以 YZ 平面鏡射成左右對稱組`, 'ok');
}

export function centerOriginTool(ctx) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  const t = tops.find(n => S.sel.some(s => s.id === n.id)) || (tops.length === 1 ? tops[0] : null);
  if (!t) { toast('請先選取一個頂層實體'); return; }
  const b = ctx.vp.box([t.id]);
  if (b.isEmpty()) return;
  const dx = r3(-(b.min.x + b.max.x) / 2), dy = r3(-(b.min.y + b.max.y) / 2), dz = r3(-b.min.z);
  commit(() => {
    t.pos ||= [0, 0, 0];
    if (typeof t.pos[0] === 'number') t.pos[0] = r3(t.pos[0] + dx);
    if (typeof t.pos[1] === 'number') t.pos[1] = r3(t.pos[1] + dy);
    if (typeof t.pos[2] === 'number') t.pos[2] = r3(t.pos[2] + dz);
  });
  toast(`已將「${t.name}」水平居中於原點並落地`, 'ok');
}

export function quickShellTool() {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  const t = tops.find(n => S.sel.some(s => s.id === n.id)) || (tops.length === 1 ? tops[0] : null);
  if (!t) { toast('請先選取一個頂層實體'); return; }
  let outId;
  commit(d => {
    const n = makeNode('shell', `${t.name}（薄殼 2mm）`, { thickness: 2, refs: [] }, { in: [t.id], color: t.color });
    d.nodes.push(n); outId = n.id;
  });
  select([{ id: outId }]);
  toast('已套用 2 mm 薄殼（可在右側點「開孔面」指定要切開的面）', 'ok');
}

export function cornerHolesTool(ctx) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  const t = tops.find(n => S.sel.some(s => s.id === n.id)) || (tops.length === 1 ? tops[0] : null);
  if (!t) { toast('請先選取一個頂層實體'); return; }
  const b = ctx.vp.box([t.id]);
  if (b.isEmpty()) return;
  const w = b.max.x - b.min.x, d0 = b.max.y - b.min.y;
  if (Math.min(w, d0) < 14) { toast('物件尺寸過小，無法自動打四角孔', 'err'); return; }
  const inset = Math.min(6, Math.min(w, d0) * 0.2), zh = r3(b.max.z - b.min.z + 2), z0 = r3(b.min.z - 1);
  const pts = [
    [r3(b.min.x + inset), r3(b.min.y + inset)], [r3(b.max.x - inset), r3(b.min.y + inset)],
    [r3(b.max.x - inset), r3(b.max.y - inset)], [r3(b.min.x + inset), r3(b.max.y - inset)],
  ];
  let outId;
  commit(d => {
    const hs = pts.map(([x, y], i) => makeNode('cylinder', `角孔${i + 1}`, { d: 3.4, h: zh, angle: 360 }, { pos: [x, y, z0] }));
    const c = makeNode('cut', `${t.name}（四角 M3 孔）`, {}, { in: [t.id, ...hs.map(x => x.id)], color: t.color });
    d.nodes.push(...hs, c); outId = c.id;
  });
  select([{ id: outId }]);
  toast(`已自動於「${t.name}」四角內縮 ${r3(inset)} mm 鑽出 4 顆 M3 通孔`, 'ok');
}

export function calibCubeTool() {
  let outId;
  commit(d => {
    const c = makeNode('box', '20mm方塊', { l: 20, w: 20, h: 20 }, { pos: [0, 0, 0] });
    const tz = makeNode('text', 'Z刻字', { text: 'Z', size: 11, h: 1.2, font: 'Arial' }, { pos: [0, 0, 19.2] });
    const tx = makeNode('text', 'X刻字', { text: 'X', size: 11, h: 1.2, font: 'Arial' }, { pos: [0, -9.2, 10], rot: [90, 0, 0] });
    const ty = makeNode('text', 'Y刻字', { text: 'Y', size: 11, h: 1.2, font: 'Arial' }, { pos: [9.2, 0, 10], rot: [90, 0, 90] });
    const res = makeNode('cut', '20mm XYZ 校準方塊', {}, { in: [c.id, tz.id, tx.id, ty.id], color: '#ee7b30' });
    d.nodes.push(c, tz, tx, ty, res); outId = res.id;
  });
  S.fit = true; select([{ id: outId }]);
  toast('已產生 20 × 20 × 20 mm XYZ 尺寸校準方塊！', 'ok');
}

export function distinctColorTool() {
  const tops = roots().filter(n => n.type !== 'sketch');
  if (!tops.length) { toast('目前沒有實體可配色'); return; }
  commit(() => { tops.forEach((n, i) => { n.color = PAL[i % PAL.length]; }); });
  toast(`已替 ${tops.length} 個零件套用高對比區分色`, 'ok');
}

// ================= 第三批：+8 大互動精靈（共 20 大精靈）=================
export function gearTrainWizard(ctx) {
  const st = { stages: 3, m: 1.5, zSmall: 10, zBig: 30, h: 6, bore: 5, anim: true };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const cd = r3(st.m * (st.zSmall + st.zBig) / 2);
    const totalRatio = r3((st.zBig / st.zSmall) ** st.stages);
    const build = () => {
      const created = [];
      commit(d => {
        const pins = [];
        const baseL = r3(cd * st.stages + st.m * st.zBig + 18);
        const baseW = r3(st.m * st.zBig + 16);
        const plate = makeNode('box', '減速箱底板', { l: baseL, w: baseW, h: 4 }, { pos: [r3(cd * st.stages / 2), 0, 0] });
        d.nodes.push(plate);
        let curRatio = 1;
        for (let i = 0; i <= st.stages; i++) {
          const x = r3(i * cd);
          const z0 = r3(4.5 + i * (st.h + 0.5));
          const pin = makeNode('cylinder', `軸銷${i + 1}`, { d: Math.max(2.5, st.bore - 0.4), h: r3(z0 + st.h * 2 + 2), angle: 360 }, { pos: [x, 0, 0] });
          d.nodes.push(pin); pins.push(pin.id);
          const col = PAL[i % PAL.length];
          let g;
          if (i === 0) {
            g = makeNode('part', '輸入小齒輪', { part: 'spur', m: st.m, z: st.zSmall, h: st.h, bore: st.bore, back: 0.2 }, { pos: [x, 0, z0], color: col });
          } else if (i === st.stages) {
            g = makeNode('part', '輸出大齒輪', { part: 'spur', m: st.m, z: st.zBig, h: st.h, bore: st.bore, back: 0.2 }, { pos: [x, 0, r3(4.5 + (i - 1) * (st.h + 0.5))], color: col });
          } else {
            g = makeNode('part', `第${i}級雙聯齒輪`, { part: 'double_gear', m: st.m, z1: st.zBig, z2: st.zSmall, h1: st.h, h2: st.h, bore: st.bore }, { pos: [x, 0, r3(4.5 + (i - 1) * (st.h + 0.5))], color: col });
          }
          if (st.anim) g.motion = { kind: 'rotate', axis: 'z', cx: x, cy: 0, cz: 0, ratio: r3(curRatio) };
          d.nodes.push(g); created.push(g.id);
          curRatio = -curRatio * (st.zSmall / st.zBig);
        }
        const bf = makeNode('fuse', '多級減速底座', {}, { in: [plate.id, ...pins], color: '#2b3038' });
        d.nodes.push(bf); created.unshift(bf.id);
      });
      S.fit = true; select(created.map(id => ({ id })));
      dlg.close();
      toast(`已建立 ${st.stages} 級減速齒輪箱（總減速比 ${totalRatio}:1）！`, 'ok');
      if (st.anim) { const go = (n = 25) => ctx.mo.any ? ctx.mo.toggle() : n > 0 && setTimeout(() => go(n - 1), 150); setTimeout(go, 200); }
    };
    body.replaceChildren(
      stepBar(['選擇級數與齒比', '自動排列階梯齒輪', '同步減速動畫'], 0),
      fld('減速級數', selInp([[2, '2 級'], [3, '3 級（推薦）'], [4, '4 級'], [5, '5 級（高減速比）']], st.stages, v => { st.stages = +v; draw(); })),
      fld('模數 m (mm)', numInp(st.m, v => { st.m = v; draw(); }, 0.8, 4, 0.25)),
      fld('小齒輪齒數', numInp(st.zSmall, v => { st.zSmall = Math.round(v); draw(); }, 8, 30, 1)),
      fld('大齒輪齒數', numInp(st.zBig, v => { st.zBig = Math.round(v); draw(); }, 16, 60, 1)),
      fld('單層齒厚 (mm)', numInp(st.h, v => { st.h = v; }, 3, 18, 1)),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.anim, onchange: e => { st.anim = e.target.checked; } }), '自動設定各級反向減速動畫並播放'),
      h('div', { class: 'gtop', style: { margin: '10px 0', fontSize: '12px' } }, `每級軸距 ${cd} mm · 總減速比 ${totalRatio}:1`),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end' } }, h('button', { class: 'btn pri', onclick: build }, ic('play'), '建立多級減速箱')),
    );
  };
  draw();
  dlg = modal({ title: '⚙️ 多級齒輪減速箱精靈', cls: 'help', body });
}

export function scotchYokeWizard(ctx) {
  const st = { stroke: 28, t: 7, anim: true };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const r = st.stroke / 2;
    const build = () => {
      const created = [];
      commit(d => {
        const base = makeNode('box', '底板', { l: 115, w: r3(st.stroke + 36), h: 4 }, { pos: [0, 0, 0] });
        const ax = makeNode('cylinder', '主軸', { d: 5.6, h: st.t + 5, angle: 360 }, { pos: [0, 0, 0] });
        const b1 = makeNode('box', '左滑套', { l: 14, w: 16, h: st.t + 3 }, { pos: [-44, 0, 4] });
        const b2 = makeNode('box', '右滑套', { l: 14, w: 16, h: st.t + 3 }, { pos: [44, 0, 4] });
        const bf = makeNode('fuse', '蘇格蘭軛導軌座', {}, { in: [base.id, ax.id, b1.id, b2.id], color: '#2b3038' });
        const disc = makeNode('cylinder', '曲柄轉盤', { d: r3(st.stroke + 14), h: st.t, angle: 360 }, { pos: [0, 0, 4.4] });
        const pin = makeNode('cylinder', '偏心撥銷', { d: 5.6, h: st.t * 2 + 1, angle: 360 }, { pos: [r, 0, 4.4] });
        const crank = makeNode('fuse', '旋轉曲柄盤', {}, {
          in: [disc.id, pin.id], color: '#ee7b30',
          ...(st.anim ? { motion: { kind: 'rotate', axis: 'z', cx: 0, cy: 0, cz: 0, ratio: 1 } } : {}),
        });
        const yoke = makeNode('part', '蘇格蘭軛滑塊', { part: 'scotch_yoke', stroke: st.stroke, slot_w: 6.4, t: st.t }, {
          pos: [r, 0, r3(4.4 + st.t + 0.5)], color: '#2a9d9a',
          ...(st.anim ? { motion: { kind: 'slide', axis: 'x', cx: 0, cy: 0, cz: 0, ratio: 1, stroke: -st.stroke, phase: 0 } } : {}),
        });
        d.nodes.push(base, ax, b1, b2, bf, disc, pin, crank, yoke);
        created.push(bf.id, crank.id, yoke.id);
      });
      S.fit = true; select(created.map(id => ({ id })));
      dlg.close();
      toast('已建立蘇格蘭軛往復機構（含精準正弦連動動畫）！', 'ok');
      if (st.anim) { const go = (n = 25) => ctx.mo.any ? ctx.mo.toggle() : n > 0 && setTimeout(() => go(n - 1), 150); setTimeout(go, 200); }
    };
    body.replaceChildren(
      fld('往復總行程 (mm)', numInp(st.stroke, v => { st.stroke = v; }, 16, 60, 2)),
      fld('零件厚度 (mm)', numInp(st.t, v => { st.t = v; }, 4, 16, 1)),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.anim, onchange: e => { st.anim = e.target.checked; } }), '自動套用正弦往復連動動畫並播放'),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('play'), '建立蘇格蘭軛機構')),
    );
  };
  draw();
  dlg = modal({ title: '🌀 蘇格蘭軛往復機構精靈', cls: 'help', body });
}

export function fanDuctWizard() {
  const st = { s1: 80, s2: 40, h: 45, t: 2.6 };
  const body = h('div', { class: 'body' });
  let dlg;
  const PCD = { 40: 32, 60: 50, 80: 71.5, 120: 105 };
  const draw = () => {
    const build = () => {
      let outId;
      commit(d => {
        const fl1 = makeNode('box', '底法蘭', { l: st.s1, w: st.s1, h: 4 }, { pos: [0, 0, 0] });
        const fl2 = makeNode('box', '頂法蘭', { l: st.s2, w: st.s2, h: 4 }, { pos: [0, 0, st.h - 4] });
        const co = makeNode('cone', '外風道', { d1: r3(st.s1 * 0.94), d2: r3(st.s2 * 0.94), h: st.h }, { pos: [0, 0, 0] });
        const ci = makeNode('cone', '內風道', { d1: r3(st.s1 * 0.94 - 2 * st.t), d2: r3(st.s2 * 0.94 - 2 * st.t), h: st.h + 2 }, { pos: [0, 0, -1] });
        const f = makeNode('fuse', '風罩合體', {}, { in: [fl1.id, fl2.id, co.id] });
        const cuts = [ci.id];
        for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
          const h1 = makeNode('cylinder', '底孔', { d: 4.4, h: 7, angle: 360 }, { pos: [r3(sx * PCD[st.s1] / 2), r3(sy * PCD[st.s1] / 2), -1] });
          const h2 = makeNode('cylinder', '頂孔', { d: 4.4, h: 7, angle: 360 }, { pos: [r3(sx * PCD[st.s2] / 2), r3(sy * PCD[st.s2] / 2), st.h - 5] });
          d.nodes.push(h1, h2); cuts.push(h1.id, h2.id);
        }
        const res = makeNode('cut', `風扇轉接罩 ${st.s1}→${st.s2}mm`, {}, { in: [f.id, ...cuts], color: '#4a5568' });
        d.nodes.push(fl1, fl2, co, ci, f, res); outId = res.id;
      });
      S.fit = true; select([{ id: outId }]);
      dlg.close();
      toast(`已建立 ${st.s1}mm → ${st.s2}mm 散熱風扇轉接罩！`, 'ok');
    };
    body.replaceChildren(
      fld('底端風扇尺寸', selInp([[40, '40 mm'], [60, '60 mm'], [80, '80 mm'], [120, '120 mm']], st.s1, v => { st.s1 = +v; })),
      fld('頂端風扇尺寸', selInp([[40, '40 mm'], [60, '60 mm'], [80, '80 mm'], [120, '120 mm']], st.s2, v => { st.s2 = +v; })),
      fld('轉接罩高度 (mm)', numInp(st.h, v => { st.h = v; }, 16, 150, 5)),
      fld('風道壁厚 (mm)', numInp(st.t, v => { st.t = v; }, 1.6, 6, 0.2)),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('cone'), '建立風扇轉接罩')),
    );
  };
  draw();
  dlg = modal({ title: '💨 散熱風扇轉接罩精靈', cls: 'help', body });
}

export function organizerWizard() {
  const st = { mode: 'battery', bKind: 'AA (3號)', nx: 4, ny: 2, sd: 4, msd: 6 };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      let outId;
      commit(d => {
        const n = st.mode === 'battery'
          ? makeNode('part', `${st.bKind} 電池盤 (${st.nx}×${st.ny})`, { part: 'battery_tray', kind: st.bKind, nx: st.nx, ny: st.ny }, { color: '#e8b93a' })
          : makeNode('part', `記憶卡收納座 (${st.sd}SD/${st.msd}TF)`, { part: 'sd_holder', sd: st.sd, msd: st.msd }, { color: '#2b3038' });
        d.nodes.push(n); outId = n.id;
      });
      S.fit = true; select([{ id: outId }]);
      dlg.close();
      toast('已建立客製收納盤！', 'ok');
    };
    body.replaceChildren(
      fld('收納類型', selInp([['battery', '電池收納盤（AA / AAA / 18650）'], ['sd', 'SD / MicroSD 記憶卡收納座']], st.mode, v => { st.mode = v; draw(); })),
      ...(st.mode === 'battery' ? [
        fld('電池規格', selInp([['AA (3號)', 'AA (3號電池)'], ['AAA (4號)', 'AAA (4號電池)'], ['18650', '18650 鋰電池']], st.bKind, v => { st.bKind = v; })),
        fld('X 排數', numInp(st.nx, v => { st.nx = Math.max(1, Math.round(v)); }, 1, 10, 1)),
        fld('Y 排數', numInp(st.ny, v => { st.ny = Math.max(1, Math.round(v)); }, 1, 6, 1)),
      ] : [
        fld('標準 SD 卡槽數', numInp(st.sd, v => { st.sd = Math.max(0, Math.round(v)); }, 0, 10, 1)),
        fld('MicroSD (TF) 卡槽數', numInp(st.msd, v => { st.msd = Math.max(0, Math.round(v)); }, 0, 12, 1)),
      ]),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('box'), '建立收納座')),
    );
  };
  draw();
  dlg = modal({ title: '🔋 電池／記憶卡收納精靈', cls: 'help', body });
}

export function gridfinitySetWizard() {
  const st = { nx: 3, ny: 2, u: 4, magnet: true };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      const created = [];
      commit(d => {
        const l1 = 'L_gf_base_' + Math.random().toString(36).slice(2, 5), l2 = 'L_gf_bin_' + Math.random().toString(36).slice(2, 5);
        d.layers ||= [];
        d.layers.push({ id: l1, name: 'Gridfinity 底座板', color: '#2b3038', visible: true, locked: false });
        d.layers.push({ id: l2, name: 'Gridfinity 收納盒', color: '#2a9d9a', visible: true, locked: false });
        const bp = makeNode('part', `Gridfinity 底座 ${st.nx}×${st.ny}`, { part: 'gridfinity_base', nx: st.nx, ny: st.ny, magnet: st.magnet }, { pos: [0, 0, 0], color: '#2b3038', layer: l1 });
        const b1 = makeNode('part', `Gridfinity 盒 2×1`, { part: 'gridfinity_bin', nx: Math.min(2, st.nx), ny: 1, u: st.u, t: 1.6, magnet: st.magnet }, { pos: [r3(-(st.nx - Math.min(2, st.nx)) * 21), r3(-(st.ny - 1) * 21), 5.0], color: '#2a9d9a', layer: l2 });
        const b2 = makeNode('part', `Gridfinity 盒 1×1`, { part: 'gridfinity_bin', nx: 1, ny: 1, u: st.u, t: 1.6, magnet: st.magnet }, { pos: [r3((st.nx - 1) * 21), r3((st.ny - 1) * 21), 5.0], color: '#ee7b30', layer: l2 });
        d.nodes.push(bp, b1, b2);
        created.push(bp.id, b1.id, b2.id);
      });
      S.fit = true; select(created.map(id => ({ id })));
      dlg.close();
      toast('已建立 Gridfinity 底座＋配對收納格套組（已自動分圖層）！', 'ok');
    };
    body.replaceChildren(
      fld('底座 X 格數', numInp(st.nx, v => { st.nx = Math.max(2, Math.min(6, Math.round(v))); }, 2, 6, 1)),
      fld('底座 Y 格數', numInp(st.ny, v => { st.ny = Math.max(1, Math.min(6, Math.round(v))); }, 1, 6, 1)),
      fld('收納格高度 U (×7mm)', numInp(st.u, v => { st.u = Math.max(2, Math.min(8, Math.round(v))); }, 2, 8, 1)),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.magnet, onchange: e => { st.magnet = e.target.checked; } }), '底座與收納盒皆附 6×2 mm 磁鐵孔'),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('box'), '建立 Gridfinity 套組')),
    );
  };
  draw();
  dlg = modal({ title: '🧩 Gridfinity 底座＋盒套組精靈', cls: 'help', body });
}

export function flangeWizard() {
  const st = { bore: 16, od: 60, t: 8, hubH: 14, holes: 4, holeD: 5.4, pair: false };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const pcd = r3((st.bore + st.od) / 2 + 4);
    const build = () => {
      const created = [];
      commit(d => {
        const mkFlange = (name, z0, col) => {
          const disc = makeNode('cylinder', '法蘭盤', { d: st.od, h: st.t, angle: 360 }, { pos: [0, 0, z0] });
          const hub = makeNode('cylinder', '法蘭轂', { d: r3(st.bore + 12), h: st.hubH, angle: 360 }, { pos: [0, 0, z0] });
          const f = makeNode('fuse', '法蘭合體', {}, { in: [disc.id, hub.id] });
          const c0 = makeNode('cylinder', '中心孔', { d: st.bore, h: st.hubH + 4, angle: 360 }, { pos: [0, 0, z0 - 1] });
          const hs = Array.from({ length: st.holes }, (_, i) => {
            const a = 2 * Math.PI * i / st.holes;
            return makeNode('cylinder', `法蘭孔${i + 1}`, { d: st.holeD, h: st.t + 4, angle: 360 }, { pos: [r3(pcd / 2 * Math.cos(a)), r3(pcd / 2 * Math.sin(a)), z0 - 1] });
          });
          const res = makeNode('cut', name, {}, { in: [f.id, c0.id, ...hs.map(x => x.id)], color: col });
          d.nodes.push(disc, hub, f, c0, ...hs, res);
          return res.id;
        };
        created.push(mkFlange('法蘭盤 A', 0, '#2f6fdb'));
        if (st.pair) created.push(mkFlange('法蘭盤 B', st.t + 6, '#ee7b30'));
      });
      S.fit = true; select(created.map(id => ({ id })));
      dlg.close();
      toast(`已建立${st.pair ? '成對' : ''}客製法蘭盤（PCD Ø${pcd} mm，${st.holes} 孔）`, 'ok');
    };
    body.replaceChildren(
      fld('中心孔徑 (mm)', numInp(st.bore, v => { st.bore = v; draw(); }, 4, 120, 1)),
      fld('法蘭外徑 (mm)', numInp(st.od, v => { st.od = v; draw(); }, 20, 220, 2)),
      fld('法蘭厚度 (mm)', numInp(st.t, v => { st.t = v; }, 3, 30, 1)),
      fld('凸台總高 (mm)', numInp(st.hubH, v => { st.hubH = v; }, 5, 60, 1)),
      fld('均佈孔數', selInp([[4, '4 孔'], [6, '6 孔'], [8, '8 孔']], st.holes, v => { st.holes = +v; })),
      fld('螺絲孔徑 (mm)', numInp(st.holeD, v => { st.holeD = v; }, 2.5, 16, 0.2)),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.pair, onchange: e => { st.pair = e.target.checked; } }), '一次建立上下配對法蘭（2 片）'),
      h('div', { class: 'gtop', style: { margin: '10px 0', fontSize: '12px' } }, `自動計算螺栓圓直徑 PCD ≈ Ø${pcd} mm`),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end' } }, h('button', { class: 'btn pri', onclick: build }, ic('cylinder'), '建立法蘭盤')),
    );
  };
  draw();
  dlg = modal({ title: '🔩 客製法蘭盤／聯軸器精靈', cls: 'help', body });
}

export function standWizard() {
  const st = { w: 76, ang: 65, slot: 14 };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      let outId;
      commit(d => {
        const n = makeNode('part', `桌面立架 (${st.ang}°)`, { part: 'phone_stand', w: st.w, ang: st.ang, slot: st.slot }, { color: '#ee7b30' });
        d.nodes.push(n); outId = n.id;
      });
      S.fit = true; select([{ id: outId }]);
      dlg.close();
      toast(`已建立 ${st.w}mm 寬、${st.ang}° 傾角手機／平板立架`, 'ok');
    };
    body.replaceChildren(
      fld('立架寬度 (mm)', numInp(st.w, v => { st.w = v; }, 40, 180, 4)),
      fld('螢幕傾角 (°)', numInp(st.ang, v => { st.ang = v; }, 45, 80, 5)),
      fld('底部卡槽寬度 (mm)', numInp(st.slot, v => { st.slot = v; }, 8, 22, 1)),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('box'), '建立立架')),
    );
  };
  draw();
  dlg = modal({ title: '📱 手機／平板立架精靈', cls: 'help', body });
}

export function stressTestWizard() {
  let outId;
  commit(d => {
    const base = makeNode('box', '測試底板', { l: 90, w: 36, h: 4 }, { pos: [0, 0, 0] });
    const p1 = makeNode('box', '橋墩1', { l: 5, w: 12, h: 16 }, { pos: [-35, 8, 4] });
    const p2 = makeNode('box', '橋墩2', { l: 5, w: 12, h: 16 }, { pos: [-15, 8, 4] });
    const p3 = makeNode('box', '橋墩3', { l: 5, w: 12, h: 16 }, { pos: [15, 8, 4] });
    const br = makeNode('box', '橋接橫樑（15mm+25mm）', { l: 55, w: 10, h: 2.4 }, { pos: [-10, 8, 18] });
    const ov1 = makeNode('box', '45度懸空測試', { l: 4, w: 10, h: 22 }, { pos: [30, 8, 4], rot: [0, 45, 0] });
    const f = makeNode('fuse', '測試板合體', {}, { in: [base.id, p1.id, p2.id, p3.id, br.id, ov1.id] });
    const hs = [3, 5, 8, 10].map((dia, i) => makeNode('cylinder', `Ø${dia}測試孔`, { d: dia, h: 8, angle: 360 }, { pos: [-30 + i * 18, -9, -1] }));
    const res = makeNode('cut', '3D 列印綜合校準板（橋接＋懸空＋孔徑）', {}, { in: [f.id, ...hs.map(x => x.id)], color: '#2a9d9a' });
    d.nodes.push(base, p1, p2, p3, br, ov1, f, ...hs, res);
    outId = res.id;
  });
  S.fit = true; select([{ id: outId }]);
  toast('已建立 3D 列印綜合測試板（15/25mm 橋接＋45° 懸空＋Ø3/5/8/10 孔）！', 'ok');
}

// ================= 第三批：+6 種一鍵方便工具（共 18 種）=================
export function quickPolarTool() {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  const t = tops.find(n => S.sel.some(s => s.id === n.id)) || (tops.length === 1 ? tops[0] : null);
  if (!t) { toast('請先選取一個頂層實體'); return; }
  let outId;
  commit(d => {
    const n = makeNode('polar', `${t.name}（環形×6）`, { count: 6, angle: 360, axis: 'z', cx: 0, cy: 0, cz: 0, merge: false }, { in: [t.id], color: t.color });
    d.nodes.push(n); outId = n.id;
  });
  select([{ id: outId }]);
  toast('已套用繞 Z 軸 6 份環形陣列（可在右側微調數量與角度）', 'ok');
}

export function quickGridTool(ctx) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  const t = tops.find(n => S.sel.some(s => s.id === n.id)) || (tops.length === 1 ? tops[0] : null);
  if (!t) { toast('請先選取一個頂層實體'); return; }
  const b = ctx.vp.box([t.id]);
  const dx = b.isEmpty() ? 30 : r3(b.max.x - b.min.x + 5), dy = b.isEmpty() ? 30 : r3(b.max.y - b.min.y + 5);
  let outId;
  commit(d => {
    const n = makeNode('linear', `${t.name}（3×3陣列）`, { nx: 3, dx, ny: 3, dy, nz: 1, dz: 0, center: true, merge: false }, { in: [t.id], color: t.color });
    d.nodes.push(n); outId = n.id;
  });
  S.fit = true; select([{ id: outId }]);
  toast(`已排成 3×3 陣列（間距 ${dx} × ${dy} mm）`, 'ok');
}

export function splitHalfTool(ctx) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  const t = tops.find(n => S.sel.some(s => s.id === n.id)) || (tops.length === 1 ? tops[0] : null);
  if (!t) { toast('請先選取一個頂層實體'); return; }
  const b = ctx.vp.box([t.id]);
  const zMid = b.isEmpty() ? 10 : r3((b.min.z + b.max.z) / 2);
  let outId;
  commit(d => {
    const n = makeNode('split', `${t.name}（中線剖半）`, { plane: 'XY', offset: zMid, keep: 'pos' }, { in: [t.id], color: t.color });
    d.nodes.push(n); outId = n.id;
  });
  select([{ id: outId }]);
  toast(`已於 Z = ${zMid} mm 將模型剖開（右側「保留」可切換上／下半）`, 'ok');
}

export function quickScaleTool(factor) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  const t = tops.find(n => S.sel.some(s => s.id === n.id)) || (tops.length === 1 ? tops[0] : null);
  if (!t) { toast('請先選取一個頂層實體'); return; }
  let outId;
  commit(d => {
    const n = makeNode('scale', `${t.name}（×${factor}）`, { sx: factor, sy: factor, sz: factor }, { in: [t.id], color: t.color });
    d.nodes.push(n); outId = n.id;
  });
  select([{ id: outId }]);
  toast(`已將「${t.name}」等比縮放 ${factor} 倍`, 'ok');
}

export function magnetHoleTool(ctx) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  const t = tops.find(n => S.sel.some(s => s.id === n.id)) || (tops.length === 1 ? tops[0] : null);
  if (!t) { toast('請先選取一個頂層實體'); return; }
  const b = ctx.vp.box([t.id]);
  const cx = b.isEmpty() ? 0 : r3((b.min.x + b.max.x) / 2), cy = b.isEmpty() ? 0 : r3((b.min.y + b.max.y) / 2), z0 = b.isEmpty() ? 0 : r3(b.min.z);
  let outId;
  commit(d => {
    const mh = makeNode('cylinder', '6×2磁鐵孔', { d: 6.2, h: 2.3, angle: 360 }, { pos: [cx, cy, r3(z0 - 0.1)] });
    const c = makeNode('cut', `${t.name}（含磁鐵孔）`, {}, { in: [t.id, mh.id], color: t.color });
    d.nodes.push(mh, c); outId = c.id;
  });
  select([{ id: outId }]);
  toast('已於底面中心挖出 Ø6.2 × 2.2 mm 釹磁鐵埋孔！', 'ok');
}

export function clearAllMotionTool() {
  let cnt = 0;
  commit(d => { d.nodes.forEach(n => { if (n.motion) { delete n.motion; cnt++; } }); });
  toast(cnt ? `已清除 ${cnt} 個零件的運動設定` : '目前沒有任何運動設定', cnt ? 'ok' : undefined);
}

// ================= 第四批：+6 大進階特徵與機構精靈（共 26 大精靈）=================
function polySketchData(kind, size, rotDeg = 0) {
  if (kind === 'circle') {
    return { points: { p0: [0, 0] }, entities: [{ id: 'e0', type: 'circle', p: ['p0'], r: r3(size / 2) }], constraints: [] };
  }
  const n = kind === 'rect' ? 4 : kind === 'hex' ? 6 : 8;
  const baseRot = (kind === 'rect' ? 45 : 0) + rotDeg;
  const rad = kind === 'rect' ? size / Math.SQRT2 : size / 2;
  const points = {}, entities = [];
  for (let i = 0; i < n; i++) {
    const a = (baseRot + 360 * i / n) * Math.PI / 180;
    points['p' + i] = [r3(rad * Math.cos(a)), r3(rad * Math.sin(a))];
  }
  for (let i = 0; i < n; i++) {
    entities.push({ id: 'e' + i, type: 'line', p: ['p' + i, 'p' + ((i + 1) % n)] });
  }
  return { points, entities, constraints: [] };
}

export function loftWizard() {
  const st = { bot: 'rect', top: 'circle', d1: 54, d2: 34, h: 48, twist: 0, hollow: true, wall: 2.5 };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      let outId;
      commit(d => {
        const s1 = { id: newId(), type: 'sketch', name: uniqueName('放樣底草圖'), visible: true, p: { plane: 'XY', offset: 0 }, in: [], sk: polySketchData(st.bot, st.d1, 0) };
        const s2 = { id: newId(), type: 'sketch', name: uniqueName('放樣頂草圖'), visible: true, p: { plane: 'XY', offset: st.h }, in: [], sk: polySketchData(st.top, st.d2, st.twist) };
        const lf = makeNode('loft', '放樣過渡外體', { ruled: false }, { in: [s1.id, s2.id], color: '#2a9d9a' });
        d.nodes.push(s1, s2, lf);
        if (st.hollow && Math.min(st.d1, st.d2) > st.wall * 2 + 4) {
          const si1 = { id: newId(), type: 'sketch', name: uniqueName('內腔底草圖'), visible: true, p: { plane: 'XY', offset: -0.5 }, in: [], sk: polySketchData(st.bot, st.d1 - 2 * st.wall, 0) };
          const si2 = { id: newId(), type: 'sketch', name: uniqueName('內腔頂草圖'), visible: true, p: { plane: 'XY', offset: st.h + 0.5 }, in: [], sk: polySketchData(st.top, st.d2 - 2 * st.wall, st.twist) };
          const lfi = makeNode('loft', '放樣內腔', { ruled: false }, { in: [si1.id, si2.id] });
          const cut = makeNode('cut', `放樣轉接件 (${st.bot}→${st.top})`, {}, { in: [lf.id, lfi.id], color: '#2a9d9a' });
          d.nodes.push(si1, si2, lfi, cut); outId = cut.id;
        } else outId = lf.id;
      });
      S.fit = true; select([{ id: outId }]);
      dlg.close();
      toast('已自動建立上下兩個草圖並完成「放樣（Loft）」過渡造型！可展開模型樹隨時編輯草圖', 'ok');
    };
    const shapes = [['rect', '正方形'], ['circle', '圓形'], ['hex', '正六邊形'], ['oct', '正八邊形']];
    body.replaceChildren(
      stepBar(['選擇底面與頂面截面', '設定高度與扭轉角', '自動建雙草圖＋放樣'], 0),
      h('p', { class: 'note', style: { marginTop: 0 } }, '放樣（Loft）可在不同高度的兩個 2D 截面間平滑過渡（例如方口轉圓管、扭轉花瓶）。精靈會自動幫你建好兩個草圖！'),
      fld('底部截面形狀', selInp(shapes, st.bot, v => { st.bot = v; })),
      fld('底部尺寸 (mm)', numInp(st.d1, v => { st.d1 = v; }, 10, 220, 2)),
      fld('頂部截面形狀', selInp(shapes, st.top, v => { st.top = v; })),
      fld('頂部尺寸 (mm)', numInp(st.d2, v => { st.d2 = v; }, 10, 220, 2)),
      fld('過渡高度 (mm)', numInp(st.h, v => { st.h = v; }, 10, 200, 4)),
      fld('頂部旋轉扭轉角 (°)', numInp(st.twist, v => { st.twist = v; }, -90, 90, 5)),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.hollow, onchange: e => { st.hollow = e.target.checked; draw(); } }), '挖空成中空轉接管（上下貫通）'),
      st.hollow && fld('管壁厚度 (mm)', numInp(st.wall, v => { st.wall = v; }, 1.2, 12, 0.2)),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('loft'), '一鍵建立放樣造型')),
    );
  };
  draw();
  dlg = modal({ title: '🌪️ 放樣過渡造型精靈（Loft）', cls: 'help', body });
}

export function sweepWizard() {
  const st = { pathKind: 'u_handle', prof: 'solid_round', d: 12, wall: 2, span: 80, h: 42 };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      let outId;
      commit(d => {
        // 1. 截面草圖（支援實心圓、空心圓管、正方形）
        let profSk;
        if (st.prof === 'tube') {
          profSk = {
            points: { p0: [0, 0] },
            entities: [
              { id: 'e0', type: 'circle', p: ['p0'], r: r3(st.d / 2) },
              { id: 'e1', type: 'circle', p: ['p0'], r: r3(Math.max(1, st.d / 2 - st.wall)) },
            ],
            constraints: [],
          };
        } else {
          profSk = polySketchData(st.prof === 'square' ? 'rect' : 'circle', st.d, 0);
        }
        // 2. 路徑草圖（位於 XZ 平面；arc 格式為 p:[圓心, 逆時針起點, 逆時針終點]）
        let pathSk;
        if (st.pathKind === 'u_handle') {
          const hw = r3(st.span / 2), r = r3(Math.min(14, hw * 0.45, st.h * 0.45));
          pathSk = {
            points: {
              p0: [-hw, 0], p1: [-hw, r3(st.h - r)], c1: [r3(-hw + r), r3(st.h - r)], p2: [r3(-hw + r), st.h],
              p3: [r3(hw - r), st.h], c2: [r3(hw - r), r3(st.h - r)], p4: [hw, r3(st.h - r)], p5: [hw, 0],
            },
            entities: [
              { id: 'e0', type: 'line', p: ['p0', 'p1'] },
              { id: 'e1', type: 'arc', p: ['c1', 'p2', 'p1'] },
              { id: 'e2', type: 'line', p: ['p2', 'p3'] },
              { id: 'e3', type: 'arc', p: ['c2', 'p4', 'p3'] },
              { id: 'e4', type: 'line', p: ['p4', 'p5'] },
            ],
            constraints: [],
          };
        } else {
          const R = r3(Math.max(st.d * 1.3, st.h * 0.6));
          pathSk = {
            points: {
              p0: [0, 0], p1: [0, 15], c1: [R, 15],
              p2: [R, r3(15 + R)], p3: [r3(R + 15), r3(15 + R)],
            },
            entities: [
              { id: 'e0', type: 'line', p: ['p0', 'p1'] },
              { id: 'e1', type: 'arc', p: ['c1', 'p2', 'p1'] },
              { id: 'e2', type: 'line', p: ['p2', 'p3'] },
            ],
            constraints: [],
          };
        }
        const sp = { id: newId(), type: 'sketch', name: uniqueName('掃掠截面草圖'), visible: true, p: { plane: 'XY', offset: 0 }, in: [], sk: profSk };
        const pa = { id: newId(), type: 'sketch', name: uniqueName('掃掠路徑草圖'), visible: true, p: { plane: 'XZ', offset: 0 }, in: [], sk: pathSk };
        const sw = makeNode('sweep', st.pathKind === 'u_handle' ? '掃掠 U 型把手' : '掃掠 90° 彎管', { align: true }, { in: [sp.id, pa.id], color: '#ee7b30' });
        d.nodes.push(sp, pa, sw); outId = sw.id;
      });
      S.fit = true; select([{ id: outId }]);
      dlg.close();
      toast('已自動建立截面草圖＋路徑草圖並完成「掃掠（Sweep）」！', 'ok');
    };
    body.replaceChildren(
      stepBar(['選擇路徑造型', '設定截面形狀與管徑', '自動建雙草圖＋掃掠'], 0),
      h('p', { class: 'note', style: { marginTop: 0 } }, '掃掠（Sweep）會讓「截面草圖」沿著「路徑草圖」掃出彎管或把手。精靈會自動幫你建立兩個草圖！'),
      fld('路徑類型', selInp([['u_handle', 'U 型圓角把手'], ['elbow90', '90° 平滑彎管／導管']], st.pathKind, v => { st.pathKind = v; draw(); })),
      fld('截面形狀', selInp([['solid_round', '實心圓桿'], ['tube', '空心圓管'], ['square', '實心方桿']], st.prof, v => { st.prof = v; draw(); })),
      fld('截面外徑／邊長 (mm)', numInp(st.d, v => { st.d = v; }, 4, 60, 1)),
      st.prof === 'tube' && fld('管壁厚 (mm)', numInp(st.wall, v => { st.wall = v; }, 1, 15, 0.5)),
      st.pathKind === 'u_handle' && fld('把手跨距 (mm)', numInp(st.span, v => { st.span = v; }, 30, 220, 5)),
      fld(st.pathKind === 'u_handle' ? '把手高度 (mm)' : '彎曲尺度 (mm)', numInp(st.h, v => { st.h = v; }, 20, 150, 4)),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('sweep'), '一鍵建立掃掠實體')),
    );
  };
  draw();
  dlg = modal({ title: '〰️ 掃掠彎管／把手精靈（Sweep）', cls: 'help', body });
}

export function cycloidWizard(ctx) {
  const st = { lobes: 11, R: 28, rp: 2.5, e: 1.3, h: 6, anim: true };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const pins = st.lobes + 1;
    const build = () => {
      const created = [];
      commit(d => {
        // 外針輪底座
        const base = makeNode('cylinder', '針輪底盤', { d: r3((st.R + st.rp + 6) * 2), h: 4, angle: 360 }, { pos: [0, 0, 0] });
        const p0 = makeNode('cylinder', '外針銷', { d: st.rp * 2, h: st.h + 4.5, angle: 360 }, { pos: [st.R, 0, 0] });
        const pArr = makeNode('polar', '外針銷環', { count: pins, angle: 360, axis: 'z', cx: 0, cy: 0, cz: 0, merge: false }, { in: [p0.id] });
        const housing = makeNode('fuse', `擺線針輪外殼 (${pins}針)`, {}, { in: [base.id, pArr.id], color: '#2b3038' });
        // 偏心輸入軸
        const sh1 = makeNode('cylinder', '輸入中心軸', { d: 8, h: st.h + 8, angle: 360 }, { pos: [0, 0, 0] });
        const sh2 = makeNode('cylinder', '偏心凸輪軸', { d: 13.6, h: st.h, angle: 360 }, { pos: [st.e, 0, 4.4] });
        const eccShaft = makeNode('fuse', '偏心輸入軸', {}, {
          in: [sh1.id, sh2.id], color: '#2a9d9a',
          ...(st.anim ? { motion: { kind: 'rotate', axis: 'z', cx: 0, cy: 0, cz: 0, ratio: 1 } } : {}),
        });
        // 擺線輪（偏心公轉 1 圈，同時反向自轉 -1/lobes 圈！）
        const disc = makeNode('part', `擺線輪 (${st.lobes}齒)`, { part: 'cycloid_disc', lobes: st.lobes, R: st.R, rp: st.rp, e: st.e, h: st.h, bore: 14, holes: 6 }, {
          pos: [st.e, 0, 4.4], color: '#ee7b30',
          ...(st.anim ? { motion: { kind: 'planet', axis: 'z', cx: 0, cy: 0, cz: 0, ratio: 1, spin: r3(-1 / st.lobes) } } : {}),
        });
        d.nodes.push(base, p0, pArr, housing, sh1, sh2, eccShaft, disc);
        created.push(housing.id, eccShaft.id, disc.id);
      });
      S.fit = true; select(created.map(id => ({ id })));
      dlg.close();
      toast(`已建立 ${st.lobes}:1 擺線減速機核心機構＋偏心公自轉動畫！`, 'ok');
      if (st.anim) { const go = (n = 25) => ctx.mo.any ? ctx.mo.toggle() : n > 0 && setTimeout(() => go(n - 1), 150); setTimeout(go, 200); }
    };
    body.replaceChildren(
      stepBar(['設定擺線齒數（減速比）', '自動配對外針輪與偏心軸', '偏心公自轉動畫'], 0),
      fld('擺線輪齒數（＝減速比）', numInp(st.lobes, v => { st.lobes = Math.max(5, Math.min(25, Math.round(v))); draw(); }, 5, 25, 1)),
      fld('外針輪節圓半徑 R (mm)', numInp(st.R, v => { st.R = v; draw(); }, 18, 80, 2)),
      fld('針銷半徑 (mm)', numInp(st.rp, v => { st.rp = v; draw(); }, 1.5, 6, 0.5)),
      fld('偏心距 e (mm)', numInp(st.e, v => { st.e = v; draw(); }, 0.6, 3.5, 0.1)),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.anim, onchange: e => { st.anim = e.target.checked; } }), '自動套用擺線偏心公轉＋反向慢速自轉動畫'),
      h('div', { class: 'gtop', style: { margin: '10px 0', fontSize: '12px' } }, `外針銷數 ${pins} 根 · 單級減速比 ${st.lobes}:1（反向輸出）`),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end' } }, h('button', { class: 'btn pri', onclick: build }, ic('play'), '建立擺線減速機')),
    );
  };
  draw();
  dlg = modal({ title: '⚙️ 擺線減速機精靈（Cycloidal Drive）', cls: 'help', body });
}

export function pipBearingWizard() {
  const st = { od: 44, id: 16, h: 12, n: 10, gap: 0.35 };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const ok = st.od - st.id >= 16;
    const build = () => {
      if (!ok) { toast('外徑減內徑須至少 16 mm 以容納防脫滾柱', 'err'); return; }
      let outId;
      commit(d => {
        ensureVar(d, '軸承間隙', st.gap);
        const n = makeNode('part', `一體列印軸承 ${st.id}×${st.od}×${st.h}`, { part: 'pip_bearing', od: st.od, id: st.id, h: st.h, n: st.n, gap: '軸承間隙' });
        d.nodes.push(n); outId = n.id; d.whole = true;
      });
      S.fit = true; select([{ id: outId }]);
      dlg.close();
      toast('已建立免組裝一體列印滾柱軸承（已自動切換專案為「一體原位列印」）！', 'ok');
    };
    body.replaceChildren(
      stepBar(['設定軸承內外徑', '選擇印表機活動間隙', '免支撐原位列印'], 0),
      fld('軸承內徑 ID (mm)', numInp(st.id, v => { st.id = v; draw(); }, 6, 70, 2)),
      fld('軸承外徑 OD (mm)', numInp(st.od, v => { st.od = v; draw(); }, 24, 120, 2)),
      fld('軸承厚度 (mm)', numInp(st.h, v => { st.h = v; }, 8, 30, 1)),
      fld('滾柱數量', numInp(st.n, v => { st.n = Math.max(6, Math.min(20, Math.round(v))); }, 6, 20, 1)),
      fld('原位列印間隙 (mm)', selInp([[0.25, '精密 0.25 mm'], [0.35, '標準推薦 0.35 mm'], [0.45, '寬鬆防黏 0.45 mm']], st.gap, v => { st.gap = +v; })),
      h('div', { class: ok ? 'gtop' : 'errbox', style: { margin: '10px 0', fontSize: '12px' } }, ok ? '內建 V 型防脫滾道＋鼓形滾子，平放免支撐一次印出即可旋轉！' : '外徑減內徑須 >= 16 mm'),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end' } }, h('button', { class: 'btn pri', onclick: build }, ic('part'), '建立一體軸承')),
    );
  };
  draw();
  dlg = modal({ title: '🎡 一體列印滾柱軸承精靈', cls: 'help', body });
}

export function servoJointWizard(ctx) {
  const st = { span: 44, arm: 52, angle: 50, anim: true };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      const created = [];
      commit(d => {
        const base = makeNode('part', '雲台迴轉底座', { part: 'pan_tilt_base', od: 56, h: 22 }, { pos: [0, 0, 0], color: '#2b3038' });
        const uBrk = makeNode('part', '俯仰 U 型舵機架', { part: 'servo_bracket_u', span: st.span, arm: st.arm, w: 25, t: 3.2 }, {
          pos: [0, 0, 22.4], color: '#ee7b30',
          ...(st.anim ? { motion: { kind: 'swing', axis: 'x', cx: 0, cy: 0, cz: r3(22.4 + st.arm - 9), ratio: 1, angle: st.angle, phase: 0 } } : {}),
        });
        d.nodes.push(base, uBrk);
        created.push(base.id, uBrk.id);
      });
      S.fit = true; select(created.map(id => ({ id })));
      dlg.close();
      toast('已建立雙軸舵機雲台支架組＋來回擺動預覽動畫！', 'ok');
      if (st.anim) { const go = (n = 25) => ctx.mo.any ? ctx.mo.toggle() : n > 0 && setTimeout(() => go(n - 1), 150); setTimeout(go, 200); }
    };
    body.replaceChildren(
      fld('U 型架內跨距 (mm)', numInp(st.span, v => { st.span = v; }, 28, 80, 2)),
      fld('擺臂高度 (mm)', numInp(st.arm, v => { st.arm = v; }, 32, 90, 2)),
      fld('預覽擺動角度 (°)', numInp(st.angle, v => { st.angle = v; }, 15, 120, 5)),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.anim, onchange: e => { st.anim = e.target.checked; } }), '自動加入關節擺動動畫並播放'),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('play'), '建立舵機雲台組')),
    );
  };
  draw();
  dlg = modal({ title: '🤖 舵機雲台／機器人關節精靈', cls: 'help', body });
}

export function funnelWizard() {
  const st = { d1: 80, d2: 14, hc: 52, hs: 26, t: 2.0 };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      let outId;
      commit(d => {
        const n = makeNode('part', `免支撐漏斗 Ø${st.d1}→Ø${st.d2}`, { part: 'funnel_cone', d1: st.d1, d2: st.d2, hc: st.hc, hs: st.hs, t: st.t }, { color: '#ee7b30' });
        d.nodes.push(n); outId = n.id;
      });
      S.fit = true; select([{ id: outId }]);
      dlg.close();
      toast('已建立大口朝下、免支撐直印漏斗！', 'ok');
    };
    body.replaceChildren(
      fld('上進料口徑 (mm)', numInp(st.d1, v => { st.d1 = v; }, 30, 180, 5)),
      fld('下出料管外徑 (mm)', numInp(st.d2, v => { st.d2 = v; }, 8, 50, 1)),
      fld('錐斗段高度 (mm)', numInp(st.hc, v => { st.hc = v; }, 20, 140, 4)),
      fld('直嘴段長度 (mm)', numInp(st.hs, v => { st.hs = v; }, 10, 80, 2)),
      fld('管壁厚 (mm)', numInp(st.t, v => { st.t = v; }, 1.2, 4.5, 0.2)),
      h('p', { class: 'note' }, '自動以「大口貼齊 Z=0」擺放，切片時 100% 免支撐且附側邊吊掛耳。'),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end' } }, h('button', { class: 'btn pri', onclick: build }, ic('cone'), '建立漏斗')),
    );
  };
  draw();
  dlg = modal({ title: '🧪 免支撐漏斗／轉接管精靈', cls: 'help', body });
}

// ================= 第五批：+6 大全新領域精靈＋+4 種進階加工／BOM 工具（共 54 項）=================
export function impellerWizard(ctx) {
  const st = { kind: 'propeller_fan', n: 5, od: 72, h: 14, pitch: 28, bore: 5, anim: true };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      let outId;
      commit(d => {
        const p = st.kind === 'propeller_fan'
          ? { part: 'propeller_fan', n: st.n, od: st.od, hub: Math.max(st.bore + 8, r3(st.od * 0.25)), h: st.h, pitch: st.pitch, bore: st.bore }
          : st.kind === 'centrifugal_impeller'
            ? { part: 'centrifugal_impeller', n: Math.max(5, st.n), od: st.od, h: st.h, bore: st.bore }
            : { part: 'pelton_wheel', n: Math.max(6, st.n), pd: st.od, bw: st.h, bore: st.bore };
        const names = { propeller_fan: '螺旋槳扇葉', centrifugal_impeller: '離心鼓風葉輪', pelton_wheel: '佩爾頓水斗輪' };
        const n = makeNode('part', `${names[st.kind]} Ø${st.od}`, p, {
          ...(st.anim ? { motion: { kind: 'rotate', axis: 'z', cx: 0, cy: 0, cz: 0, ratio: 2 } } : {}),
        });
        d.nodes.push(n); outId = n.id;
      });
      S.fit = true; select([{ id: outId }]);
      dlg.close();
      toast('已建立流體葉輪模型！', 'ok');
      if (st.anim) { const go = (k = 25) => ctx.mo.any ? ctx.mo.toggle() : k > 0 && setTimeout(() => go(k - 1), 150); setTimeout(go, 200); }
    };
    body.replaceChildren(
      stepBar(['選擇葉輪型式', '設定葉片數與外徑', '旋轉動態預覽'], 0),
      fld('葉輪類型', selInp([
        ['propeller_fan', '軸流螺旋槳／散熱風扇葉'],
        ['centrifugal_impeller', '離心式鼓風機／水泵弧形葉輪'],
        ['pelton_wheel', '佩爾頓水輪機（雙勺水斗輪）'],
      ], st.kind, v => { st.kind = v; if (v === 'pelton_wheel' && st.n < 8) st.n = 12; draw(); })),
      fld('葉片／水斗數量', numInp(st.n, v => { st.n = Math.max(2, Math.min(20, Math.round(v))); }, 2, 20, 1)),
      fld('葉輪外徑 (mm)', numInp(st.od, v => { st.od = v; }, 28, 200, 4)),
      fld(st.kind === 'pelton_wheel' ? '水斗寬度 (mm)' : '葉輪高度 (mm)', numInp(st.h, v => { st.h = v; }, 8, 40, 1)),
      st.kind === 'propeller_fan' && fld('槳葉攻角 (°)', numInp(st.pitch, v => { st.pitch = v; }, 12, 50, 2)),
      fld('中心軸孔 (mm)', numInp(st.bore, v => { st.bore = v; }, 2, 24, 0.5)),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: st.anim, onchange: e => { st.anim = e.target.checked; } }), '自動套用旋轉動畫並播放'),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('play'), '建立葉輪')),
    );
  };
  draw();
  dlg = modal({ title: '🌀 流體葉輪／螺旋槳精靈', cls: 'help', body });
}

export function archStructureWizard() {
  const st = { kind: 'spiral_stair', steps: 12, r: 38, H: 75, turns: 360, bays: 6, span: 64 };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      let outId;
      commit(d => {
        let n;
        if (st.kind === 'spiral_stair') n = makeNode('part', `旋轉樓梯 (${st.steps}階)`, { part: 'spiral_stair', steps: st.steps, r: st.r, H: st.H, turns: st.turns });
        else if (st.kind === 'truss_beam') n = makeNode('part', `華倫三角桁架 (${st.bays}跨)`, { part: 'truss_beam', bays: st.bays, bl: 24, h: 24, w: 14, t: 3.2 });
        else if (st.kind === 'arch_bridge') n = makeNode('part', `古典圓拱橋 (跨距${st.span})`, { part: 'arch_bridge', span: st.span, pier_h: 22, w: 26, pier_w: 12 });
        else n = makeNode('part', '東方飛簷四角亭頂', { part: 'pagoda_roof', w: st.span + 16, h: 30, wall: st.span - 8 });
        d.nodes.push(n); outId = n.id;
      });
      S.fit = true; select([{ id: outId }]);
      dlg.close();
      toast('已建立參數化建築／結構元件！', 'ok');
    };
    body.replaceChildren(
      fld('建築結構類型', selInp([
        ['spiral_stair', '旋轉螺旋樓梯（中柱＋扇形踏階＋立柱）'],
        ['truss_beam', '華倫三角桁架橋樑（輕量高剛性）'],
        ['arch_bridge', '古典石砌圓拱門／拱橋'],
        ['pagoda_roof', '東方四角攢尖飛簷亭頂（免支撐）'],
      ], st.kind, v => { st.kind = v; draw(); })),
      ...(st.kind === 'spiral_stair' ? [
        fld('總階數', numInp(st.steps, v => { st.steps = Math.max(4, Math.min(24, Math.round(v))); }, 4, 24, 1)),
        fld('樓梯半徑 (mm)', numInp(st.r, v => { st.r = v; }, 18, 120, 2)),
        fld('總樓高 (mm)', numInp(st.H, v => { st.H = v; }, 25, 220, 5)),
        fld('總旋轉角 (°)', numInp(st.turns, v => { st.turns = v; }, 90, 720, 45)),
      ] : st.kind === 'truss_beam' ? [
        fld('三角跨格數', numInp(st.bays, v => { st.bays = Math.max(2, Math.min(12, Math.round(v))); }, 2, 12, 1)),
      ] : [
        fld('跨距／簷寬 (mm)', numInp(st.span, v => { st.span = v; }, 28, 160, 4)),
      ]),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('box'), '建立建築結構')),
    );
  };
  draw();
  dlg = modal({ title: '🏛️ 建築結構（樓梯／桁架／拱橋）精靈', cls: 'help', body });
}

export function jigWizard() {
  const st = { kind: 'drill_guide', iw: 42, ih: 32, arm: 75 };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      let outId;
      commit(d => {
        const n = st.kind === 'drill_guide'
          ? makeNode('part', 'V槽垂直鑽孔導規 (3~8mm)', { part: 'drill_guide', L: 86, w: 32, h: 24 })
          : st.kind === 'center_finder'
            ? makeNode('part', '圓棒中心 45° 劃線角尺', { part: 'center_finder', arm: st.arm, blade: r3(st.arm * 1.28), h: 16 })
            : makeNode('part', `45°/90° 斜切鋸導引盒 (${st.iw}×${st.ih})`, { part: 'miter_box', iw: st.iw, ih: st.ih, L: 115, t: 6 });
        d.nodes.push(n); outId = n.id;
      });
      S.fit = true; select([{ id: outId }]);
      dlg.close();
      toast('已建立手作／木工輔助治具！建議填充率設 40% 以上提升耐磨度', 'ok');
    };
    body.replaceChildren(
      fld('治具類型', selInp([
        ['drill_guide', '圓管／平面兩用垂直鑽孔導規塊（3/4/5/6/8mm）'],
        ['center_finder', '圓棒／圓盤尋心劃線規（90°靠山＋45°尺）'],
        ['miter_box', '45°／90° 手鋸斜切導規盒'],
      ], st.kind, v => { st.kind = v; draw(); })),
      st.kind === 'center_finder' && fld('角尺靠山長 (mm)', numInp(st.arm, v => { st.arm = v; }, 40, 150, 5)),
      ...(st.kind === 'miter_box' ? [
        fld('待切木條／管材最大寬 (mm)', numInp(st.iw, v => { st.iw = v; }, 16, 110, 2)),
        fld('待切木條／管材最大高 (mm)', numInp(st.ih, v => { st.ih = v; }, 12, 85, 2)),
      ] : []),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('box'), '建立治具')),
    );
  };
  draw();
  dlg = modal({ title: '🛠️ 木工與手作鑽孔治具精靈', cls: 'help', body });
}

export function buckleWizard() {
  const st = { sw: 25, gap: 0.3 };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      const created = [];
      commit(d => {
        const l1 = 'L_bk_f_' + Math.random().toString(36).slice(2, 5), l2 = 'L_bk_m_' + Math.random().toString(36).slice(2, 5);
        d.layers ||= [];
        d.layers.push({ id: l1, name: '插扣母座', color: '#2b3038', visible: true, locked: false });
        d.layers.push({ id: l2, name: '插扣公頭', color: '#ee7b30', visible: true, locked: false });
        const f = makeNode('part', `${st.sw}mm 插扣母座`, { part: 'side_buckle', side: '卡槽母座', sw: st.sw, gap: st.gap }, { pos: [0, 0, 0], color: '#2b3038', layer: l1 });
        const m = makeNode('part', `${st.sw}mm 三叉公插`, { part: 'side_buckle', side: '三叉公插', sw: st.sw, gap: st.gap }, { pos: [-34, 0, 0], color: '#ee7b30', layer: l2 });
        d.nodes.push(f, m); created.push(f.id, m.id);
      });
      S.fit = true; select(created.map(id => ({ id })));
      dlg.close();
      toast(`已建立 ${st.sw}mm 織帶快拆插扣公母組（分層獨立物件，建議用 PETG 列印）！`, 'ok');
    };
    body.replaceChildren(
      fld('適用背包織帶寬度', selInp([[15, '15 mm（小型胸扣／寵物項圈）'], [20, '20 mm（一般背包帶）'], [25, '25 mm（1 吋標準背包扣）'], [38, '38 mm（1.5 吋腰帶扣）'], [50, '50 mm（2 吋重型裝備帶）']], st.sw, v => { st.sw = +v; })),
      fld('卡合間隙 (mm)', selInp([[0.2, '緊密 0.20 mm'], [0.3, '標準 0.30 mm'], [0.4, '輕鬆插拔 0.40 mm']], st.gap, v => { st.gap = +v; })),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('part'), '建立快拆插扣組')),
    );
  };
  draw();
  dlg = modal({ title: '🎒 快拆背包插扣精靈', cls: 'help', body });
}

export function labwareWizard() {
  const st = { mode: 'rack', td: 17, nx: 5, ny: 2, syr: 20.5 };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      let outId;
      commit(d => {
        const n = st.mode === 'rack'
          ? makeNode('part', `試管架 Ø${st.td} (${st.nx}×${st.ny})`, { part: 'test_tube_rack', td: st.td, nx: st.nx, ny: st.ny, H: 62 })
          : makeNode('part', `注射器夾持座 (Ø${st.syr}mm)`, { part: 'syringe_clamp', bd: st.syr, w: 18 });
        d.nodes.push(n); outId = n.id;
      });
      S.fit = true; select([{ id: outId }]);
      dlg.close();
      toast('已建立實驗室／點膠設備支架！', 'ok');
    };
    body.replaceChildren(
      fld('器材類型', selInp([['rack', '雙層對位試管／離心管／顏料瓶架'], ['syringe', '微量注射幫浦／點膠針筒 C 型卡座']], st.mode, v => { st.mode = v; draw(); })),
      ...(st.mode === 'rack' ? [
        fld('管徑規格', selInp([[13, 'Ø13 mm (5~7mL 採血管)'], [17, 'Ø17 mm (15mL 標準離心管)'], [21, 'Ø21 mm (玻璃大試管)'], [30.5, 'Ø30.5 mm (50mL 離心管／模型漆瓶)']], st.td, v => { st.td = +v; })),
        fld('每排孔數', numInp(st.nx, v => { st.nx = Math.max(2, Math.min(10, Math.round(v))); }, 2, 10, 1)),
        fld('排數', numInp(st.ny, v => { st.ny = Math.max(1, Math.min(4, Math.round(v))); }, 1, 4, 1)),
      ] : [
        fld('針筒規格（外徑）', selInp([[14.8, '5 mL 針筒 (Ø14.8mm)'], [17.2, '10 mL 針筒 (Ø17.2mm)'], [20.5, '20 mL 針筒 (Ø20.5mm)'], [29.5, '50/60 mL 大針筒 (Ø29.5mm)']], st.syr, v => { st.syr = +v; })),
      ]),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('box'), '建立實驗器材架')),
    );
  };
  draw();
  dlg = modal({ title: '🔬 實驗室試管架／注射幫浦座精靈', cls: 'help', body });
}

export function revolveWizard() {
  const st = { preset: 'pulley', od: 48, h: 24, bore: 8 };
  const body = h('div', { class: 'body' });
  let dlg;
  const draw = () => {
    const build = () => {
      let outId;
      commit(d => {
        const r0 = r3(Math.max(0.5, st.bore / 2)), R = r3(st.od / 2), H = st.h;
        let pts;
        if (st.preset === 'pulley') {
          pts = [[r0, 0], [R, 0], [R, r3(H * 0.22)], [r3(R * 0.68), r3(H * 0.5)], [R, r3(H * 0.78)], [R, H], [r0, H]];
        } else if (st.preset === 'goblet') {
          pts = [[0, 0], [R * 0.75, 0], [R * 0.75, 3], [4, 6], [4, r3(H * 0.42)], [R, r3(H * 0.68)], [R, H], [r3(R - 2.6), H], [r3(R - 2.6), r3(H * 0.68)], [0, r3(H * 0.48)]];
        } else {
          pts = [[r0, 0], [r3(R * 0.65), 0], [r3(R * 0.65), r3(H * 0.55)], [R, r3(H * 0.55)], [R, H], [r0, H]];
        }
        const points = {}, entities = [];
        pts.forEach((p, i) => { points['p' + i] = [r3(p[0]), r3(p[1])]; });
        pts.forEach((_, i) => { entities.push({ id: 'e' + i, type: 'line', p: ['p' + i, 'p' + ((i + 1) % pts.length)] }); });
        const skN = { id: newId(), type: 'sketch', name: uniqueName('車削半剖面草圖'), visible: true, p: { plane: 'XZ', offset: 0 }, in: [], sk: { points, entities, constraints: [] } };
        const names = { pulley: 'V 槽皮帶輪（旋轉成形）', goblet: '高腳杯（旋轉成形）', bushing: 'T 型法蘭軸套（旋轉成形）' };
        const rev = makeNode('revolve', names[st.preset], { op: 'new', axis: 'y', angle: 360 }, { in: [skN.id], color: '#cfa64a' });
        d.nodes.push(skN, rev); outId = rev.id;
      });
      S.fit = true; select([{ id: outId }]);
      dlg.close();
      toast('已自動建立 XZ 半剖面草圖並完成 360°「旋轉（Revolve）」車削造型！', 'ok');
    };
    body.replaceChildren(
      stepBar(['挑選車削輪廓', '設定外徑與高度', '自動建半剖草圖＋360°旋轉'], 0),
      h('p', { class: 'note', style: { marginTop: 0 } }, '旋轉（Revolve）就像車床一樣，把半邊 2D 剖面繞中心軸轉一圈變成對稱圓形零件。建立後可展開模型樹點「編輯草圖」自由改輪廓！'),
      fld('車削造型範本', selInp([
        ['pulley', 'V 型溝槽皮帶輪／導繩輪'],
        ['bushing', 'T 型止推法蘭襯套／軸套'],
        ['goblet', '薄壁高腳杯／獎盃造型'],
      ], st.preset, v => { st.preset = v; draw(); })),
      fld('最大外徑 (mm)', numInp(st.od, v => { st.od = v; }, 16, 180, 2)),
      fld('總高度 (mm)', numInp(st.h, v => { st.h = v; }, 10, 180, 2)),
      st.preset !== 'goblet' && fld('中心軸孔 (mm)', numInp(st.bore, v => { st.bore = v; }, 2, 60, 1)),
      h('div', { class: 'acts', style: { justifyContent: 'flex-end', marginTop: '12px' } }, h('button', { class: 'btn pri', onclick: build }, ic('revolve'), '一鍵建立旋轉體')),
    );
  };
  draw();
  dlg = modal({ title: '🔺 旋轉體車削造型精靈（Revolve）', cls: 'help', body });
}

// ================= 第五批：+4 種進階型腔／毛坯／補強肋／BOM 工具 =================
export function negativeTrayTool(ctx) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  const t = tops.find(n => S.sel.some(s => s.id === n.id)) || (tops.length === 1 ? tops[0] : null);
  if (!t) { toast('請先選取一個零件，即可一鍵依它的外型挖出「專屬嵌入式收納底座」'); return; }
  const b = ctx.vp.box([t.id]);
  if (b.isEmpty()) return;
  const cx = r3((b.min.x + b.max.x) / 2), cy = r3((b.min.y + b.max.y) / 2);
  const sx = b.max.x - b.min.x, sy = b.max.y - b.min.y, sz = b.max.z - b.min.z;
  const trayH = r3(Math.max(8, Math.min(sz * 0.48 + 4, 36))), zBase = r3(b.min.z - 4);
  let outId;
  commit(d => {
    // 複製一份略微放大或原件當刀具，避免吞掉原零件！只建底座盒挖掉原件下段（保留原零件預覽或單獨底座）
    const blk = makeNode('box', '收納座毛坯', { l: r3(sx + 16), w: r3(sy + 16), h: trayH }, { pos: [cx, cy, zBase] });
    const fl = makeNode('fillet', '圓角底座毛坯', { r: 4, edges: 'vertical' }, { in: [blk.id] });
    const tray = makeNode('cut', `${t.name} 專屬型腔收納座`, {}, { in: [fl.id, t.id], color: '#2b3038' });
    d.nodes.push(blk, fl, tray); outId = tray.id;
  });
  select([{ id: outId }]);
  toast(`已依「${t.name}」外型自動挖出專屬嵌入式型腔收納底座！`, 'ok');
}

export function boundingBlankTool(ctx) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  if (!tops.length) { toast('目前沒有實體可計算外接毛坯'); return; }
  const ids = [...new Set(S.sel.map(s => s.id))].filter(i => tops.some(t => t.id === i));
  const b = ctx.vp.box(ids.length ? ids : tops.map(t => t.id));
  if (b.isEmpty()) return;
  const pad = 2.0;
  let outId;
  commit(d => {
    const blk = makeNode('box', '外接保護邊界框 (+2mm)', {
      l: r3(b.max.x - b.min.x + 2 * pad),
      w: r3(b.max.y - b.min.y + 2 * pad),
      h: r3(b.max.z - b.min.z + 2 * pad),
    }, { pos: [r3((b.min.x + b.max.x) / 2), r3((b.min.y + b.max.y) / 2), r3(b.min.z - pad)], color: '#9aa7b8' });
    d.nodes.push(blk); outId = blk.id;
  });
  select([{ id: outId }]);
  toast('已建立外擴 2 mm 的外接毛坯方塊（可切「透視實體」檢視包絡空間或做模具分模）', 'ok');
}

export function crossRibsTool(ctx) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  const t = tops.find(n => S.sel.some(s => s.id === n.id)) || (tops.length === 1 ? tops[0] : null);
  if (!t) { toast('請先選取一塊底板或零件'); return; }
  const b = ctx.vp.box([t.id]);
  if (b.isEmpty()) return;
  const cx = r3((b.min.x + b.max.x) / 2), cy = r3((b.min.y + b.max.y) / 2), zTop = r3(b.max.z - 0.3);
  const lx = r3(Math.max(6, b.max.x - b.min.x - 4)), ly = r3(Math.max(6, b.max.y - b.min.y - 4));
  let outId;
  commit(d => {
    const rx = makeNode('box', 'X向加強肋', { l: lx, w: 2.6, h: 5 }, { pos: [cx, cy, zTop] });
    const ry = makeNode('box', 'Y向加強肋', { l: 2.6, w: ly, h: 5 }, { pos: [cx, cy, zTop] });
    const f = makeNode('fuse', `${t.name}（加十字補強肋）`, {}, { in: [t.id, rx.id, ry.id], color: t.color });
    d.nodes.push(rx, ry, f); outId = f.id;
  });
  select([{ id: outId }]);
  toast('已在零件頂面融合十字加強肋，大幅減少薄板彎曲變形！', 'ok');
}

export function bomTableModal(ctx) {
  const tops = roots().filter(n => n.type !== 'sketch' && n.visible !== false);
  if (!tops.length) { toast('目前沒有任何實體零件可統計 BOM'); return; }
  const RHO = { '': ['PLA (預設)', 1.24], pla: ['PLA', 1.24], petg: ['PETG', 1.27], abs: ['ABS', 1.04], nylon: ['PA12', 1.01], tpu: ['TPU', 1.21], pom: ['POM', 1.41], aluminum: ['鋁 6061', 2.7], steel: ['碳鋼', 7.85], stainless: ['不鏽鋼', 8.0], brass: ['黃銅', 8.5], copper: ['紅銅', 8.96], titanium: ['鈦', 4.43], wood: ['木材', 0.65] };
  const rows = [];
  let totalPrintG = 0, totalFilamentM = 0;
  for (const n of tops) {
    const its = ctx.vp.items.filter(x => x.id === n.id && x.d);
    const volMm3 = its.reduce((a, x) => a + (x.d.volume || 0), 0);
    const b = ctx.vp.box([n.id]);
    const sz = b.isEmpty() ? [0, 0, 0] : [b.max.x - b.min.x, b.max.y - b.min.y, b.max.z - b.min.z];
    const us = [...new Set((S.res.nodes[n.id]?.parts || []).map(p => p.u))];
    const autoBuy = us.length > 0 && us.every(u => S.res.asm?.[u]?.buy);
    const isBuy = n.make ? n.make === 'buy' : autoBuy;
    const [mName, rho] = RHO[n.material || ''] || RHO[''];
    const volCm3 = volMm3 / 1000;
    // 實心質量 × (3D 列印預估等效密度約 45%，外購實心 100%)
    const gEst = volCm3 * rho * (isBuy ? 1.0 : 0.45);
    if (!isBuy) {
      totalPrintG += gEst;
      // 1.75mm 線材截面積 = pi * 0.875^2 = 2.405 mm^2 => 每公尺 2.405 cm^3
      totalFilamentM += (volCm3 * 0.45) / 2.405;
    }
    rows.push({
      name: n.name,
      src: isBuy ? '外購標準件' : '3D 列印',
      mat: isBuy && !n.material ? '金屬／標準件' : mName,
      dim: `${sz[0].toFixed(1)}×${sz[1].toFixed(1)}×${sz[2].toFixed(1)}`,
      vol: volCm3.toFixed(2),
      mass: gEst.toFixed(1),
    });
  }
  const copyCsv = async () => {
    const csv = ['零件名稱,來源,材質,外框尺寸(mm),實心體積(cm³),預估重量(g)', ...rows.map(r => `"${r.name}",${r.src},${r.mat},${r.dim},${r.vol},${r.mass}`)].join('\n');
    try { await navigator.clipboard.writeText(csv); toast('已複製 CSV 零件清單，可直接貼入 Excel 或 Google 試算表！', 'ok'); } catch { toast('無法寫入剪貼簿', 'err'); }
  };
  modal({
    title: `📋 BOM 零件清單與耗材估算（共 ${rows.length} 件）`,
    cls: 'help',
    body: h('div', { class: 'body guide' },
      h('div', { class: 'gtop' },
        h('span', { style: { fontSize: '12.5px' } }, `3D 列印件預估總耗材（以 45% 等效壁＋填充估算）：約 ${totalPrintG.toFixed(1)} g（約 ${totalFilamentM.toFixed(2)} 公尺 1.75mm 線材）`),
        h('button', { class: 'btn sm pri', onclick: copyCsv }, ic('copy'), '複製 CSV 表')),
      h('table', { class: 'gtbl' },
        h('thead', {}, h('tr', {}, ['零件名稱', '來源', '材質', '尺寸 (mm)', '體積 cm³', '預估重 g'].map(t => h('th', {}, t)))),
        h('tbody', {}, ...rows.map(r => h('tr', {}, h('td', {}, h('b', {}, r.name)), h('td', {}, r.src), h('td', {}, r.mat), h('td', {}, r.dim), h('td', {}, r.vol), h('td', {}, r.mass))))),
      h('p', { class: 'note', style: { margin: 0 } }, '提示：想變更某零件為「3D 列印」或「外購」，選取零件後在右側「製作 → 來源」切換即可。')),
  });
}

// ================= 精靈與方便工具中心（含分類篩選，共 54 項）=================
export function openWizardHub(ctx, initial = null) {
  const MAP = {
    gear: () => gearWizard(ctx), geartrain: () => gearTrainWizard(ctx), cycloid: () => cycloidWizard(ctx),
    yoke: () => scotchYokeWizard(ctx), pip_bearing: pipBearingWizard, servo: () => servoJointWizard(ctx),
    impeller: () => impellerWizard(ctx), arch: archStructureWizard, jig: jigWizard,
    buckle: buckleWizard, labware: labwareWizard, revolve: revolveWizard,
    bolt: boltWizard, enclosure: enclosureWizard, motion: () => motionWizard(ctx), pip: pipWizard,
    text: () => textEmbossWizard(ctx), gridfinity: gridfinityWizard, gridfinity_set: gridfinitySetWizard,
    vent: () => ventPatternWizard(ctx), container: containerWizard, bracket: bracketWizard,
    linkage: () => linkageWizard(ctx), nameplate: nameplateWizard, fanduct: fanDuctWizard,
    organizer: organizerWizard, flange: flangeWizard, stand: standWizard,
    loft: loftWizard, sweep: sweepWizard, funnel: funnelWizard,
  };
  if (initial && MAP[initial]) return MAP[initial]();

  const cards = [
    ['mech', '⚙️ 齒輪嚙合精靈', '雙正齒輪對或行星減速組，自動算中心距並加咬合動畫', () => { dlg.close(); gearWizard(ctx); }],
    ['mech', '⚙️ 多級齒輪減速箱精靈', '2～5 級串聯雙聯減速齒輪箱，自動計算總減速比與動畫', () => { dlg.close(); gearTrainWizard(ctx); }],
    ['mech', '⚙️ 擺線減速機精靈', '偏心輸入軸＋擺線輪＋外針輪殼，附偏心公自轉動畫', () => { dlg.close(); cycloidWizard(ctx); }],
    ['mech', '🔗 曲柄滑塊連桿精靈', '一鍵建立曲柄＋連桿＋滑塊＋導軌，含真實公式動畫', () => { dlg.close(); linkageWizard(ctx); }],
    ['mech', '🌀 蘇格蘭軛往復機構精靈', '旋轉轉正弦往復滑塊機構，含曲柄盤＋滑塊連動動畫', () => { dlg.close(); scotchYokeWizard(ctx); }],
    ['mech', '🌀 流體葉輪／螺旋槳精靈', '軸流螺旋槳、離心鼓風機葉輪或佩爾頓水輪機＋旋轉預覽', () => { dlg.close(); impellerWizard(ctx); }],
    ['mech', '🤖 舵機雲台／機器人關節精靈', '雲台底座＋U 型舵機搖臂，自動加入來回擺動動畫', () => { dlg.close(); servoJointWizard(ctx); }],
    ['mech', '🔄 運動動畫設定精靈', '直接選頂層零件、挑旋轉／滑動／擺動並立即播放', () => { dlg.close(); motionWizard(ctx); }],
    ['mech', '🎡 一體列印滾柱軸承精靈', 'V 型防脫滾道＋鼓形滾子，平放免支撐一次印出即可轉', () => { dlg.close(); pipBearingWizard(); }],
    ['mech', '🧩 3D 列印關節與卡扣精靈', '一體活動鉸鏈、燕尾滑軌、萬向球頭與彈性卡扣', () => { dlg.close(); pipWizard(); }],
    ['mech', '🎒 快拆背包插扣精靈', '15～50mm 織帶三叉公插＋母扣成對分層生成', () => { dlg.close(); buckleWizard(); }],
    ['edit', '🔺 旋轉體車削造型精靈（Revolve）', '自動建 XZ 半剖面草圖並繞軸 360° 車出皮帶輪、軸套或高腳杯', () => { dlg.close(); revolveWizard(); }],
    ['edit', '🌪️ 放樣過渡造型精靈（Loft）', '自動建上下兩個不同形狀草圖，平滑過渡成方轉圓管或花瓶', () => { dlg.close(); loftWizard(); }],
    ['edit', '〰️ 掃掠彎管／把手精靈（Sweep）', '自動建截面草圖＋路徑草圖，掃出 U 型把手或 90° 空心彎管', () => { dlg.close(); sweepWizard(); }],
    ['box', '📦 客製外殼盒精靈', '參數化外殼、獨立圖層上蓋、安裝耳、散熱孔與 USB-C', () => { dlg.close(); enclosureWizard(); }],
    ['box', '🗂️ Gridfinity 收納盒精靈', '標準 42mm 模組收納盒，支援多格分隔與磁鐵孔', () => { dlg.close(); gridfinityWizard(); }],
    ['box', '🧩 Gridfinity 底座＋盒套組', '一次建立磁吸底座板與配對收納格（自動分圖層）', () => { dlg.close(); gridfinitySetWizard(); }],
    ['box', '🔋 電池／記憶卡收納精靈', 'AA／AAA／18650 電池盤或 SD／MicroSD 卡座', () => { dlg.close(); organizerWizard(); }],
    ['box', '🔬 實驗室試管架／注射器座', '雙層對位離心管試管架或微量注射幫浦針筒 C 型卡座', () => { dlg.close(); labwareWizard(); }],
    ['box', '🛠️ 木工與鑽孔導引治具精靈', '圓管 V 槽垂直鑽孔器、圓棒尋心角尺或 45°/90° 斜切鋸盒', () => { dlg.close(); jigWizard(); }],
    ['box', '🏛️ 建築結構（樓梯／桁架／拱橋）', '旋轉螺旋樓梯、華倫三角桁架橋樑、圓拱門與飛簷亭頂', () => { dlg.close(); archStructureWizard(); }],
    ['box', '🏺 參數化容器／罐盒精靈', '圓柱／六角／八角容器，配提鈕上蓋與可選瀝水孔', () => { dlg.close(); containerWizard(); }],
    ['box', '🧪 免支撐漏斗／轉接管精靈', '大口朝下免支撐直印漏斗，附掛耳孔', () => { dlg.close(); funnelWizard(); }],
    ['box', '📱 手機／平板立架精靈', '自訂寬度、傾角與槽寬的桌上支架（附充電線槽）', () => { dlg.close(); standWizard(); }],
    ['box', '📐 L 型／U 型支架精靈', 'L 型雙肋角架、U 型固定夾座或壁掛承重掛鉤', () => { dlg.close(); bracketWizard(); }],
    ['box', '💨 散熱風扇轉接罩精靈', '40/60/80/120mm 任意尺寸風扇轉接風道＋標準孔位', () => { dlg.close(); fanDuctWizard(); }],
    ['box', '🔩 客製法蘭盤／聯軸器精靈', '自訂內外徑、4/6/8 均佈孔與成對法蘭盤', () => { dlg.close(); flangeWizard(); }],
    ['edit', '🔩 螺絲開孔與配對精靈', '依 M2～M8 自動套用 3D 列印過孔／熱熔銅螺母孔', () => { dlg.close(); boltWizard(); }],
    ['edit', '🧱 散熱孔／蜂巢開孔精靈', '在零件上自動挖出六角蜂巢、圓孔矩陣或格柵', () => { dlg.close(); ventPatternWizard(ctx); }],
    ['edit', '🔤 文字浮雕／凹刻精靈', '自動在零件頂面置中加上浮雕凸字或凹刻陰字', () => { dlg.close(); textEmbossWizard(ctx); }],
    ['edit', '🏷️ 銘牌／鑰匙圈吊牌精靈', '圓角外框、鑰匙環孔與雙色分層浮雕文字', () => { dlg.close(); nameplateWizard(); }],
    ['edit', '🎯 3D 列印綜合校準測試板', '一鍵產生 15/25mm 橋接＋45° 懸空＋多尺寸孔徑試片', () => { dlg.close(); stressTestWizard(); }],
  ];
  const quick = [
    ['box', '📋 BOM 零件清單與耗材重量表', '統計所有零件尺寸、列印／外購分類、耗材克數與複製 CSV', () => { dlg.close(); bomTableModal(ctx); }],
    ['box', '🕳️ 一鍵做「專屬型腔收納底座」', '自動依選取零件外型向下挖出貼合的嵌入式桌面收納座／模具腔', () => { dlg.close(); negativeTrayTool(ctx); }],
    ['box', '📦 一鍵產生外接保護毛坯框', '依選取零件外框自動建立外擴 2 mm 的包絡方塊', () => { dlg.close(); boundingBlankTool(ctx); }],
    ['box', '➕ 一鍵加十字防彎補強肋', '在選取平板頂面融合 X+Y 十字加強肋提升剛性', () => { dlg.close(); crossRibsTool(ctx); }],
    ['edit', '📏 公差測試盤（0.15~0.40mm）', '6 段間隙試片，測出印表機最佳間隙', () => { dlg.close(); toleranceGaugeTool(); }],
    ['edit', '🧊 20mm XYZ 校準方塊', '經典 3D 列印三軸尺寸精度校準塊', () => { dlg.close(); calibCubeTool(); }],
    ['box', '🧱 一鍵加 4 孔底座法蘭', '零件底部自動加圓角安裝底座與 4 個 M4 孔', () => { dlg.close(); quickFlangeTool(ctx); }],
    ['edit', '🔩 一鍵四角鑽 M3 孔', '自動依選取零件長寬在四角鑽 4 顆 Ø3.4 通孔', () => { dlg.close(); cornerHolesTool(ctx); }],
    ['edit', '🧲 一鍵底部埋 6×2 磁鐵孔', '自動於選取零件底面中心挖出 Ø6.2×2.2 mm 磁鐵孔', () => { dlg.close(); magnetHoleTool(ctx); }],
    ['edit', '✨ 一鍵垂直邊圓角', '免手動點邊，直接幫所有垂直邊加 R2 圓角', () => { dlg.close(); quickEdgeTool('fillet'); }],
    ['edit', '📐 一鍵上下端面倒角', '免手動點邊，直接幫上下端面加 1 mm 倒角', () => { dlg.close(); quickEdgeTool('chamfer'); }],
    ['box', '🔲 一鍵薄殼挖空（2mm）', '快速建立 2 mm 薄殼特徵，右側可選開孔面', () => { dlg.close(); quickShellTool(); }],
    ['edit', '✂️ 一鍵沿中線上下剖半', '從模型高度正中間切開，方便拆半列印或檢視內部', () => { dlg.close(); splitHalfTool(ctx); }],
    ['mech', '🪞 一鍵左右鏡射成對', '以 YZ 平面鏡射複製，快速做對稱零件', () => { dlg.close(); mirrorPairTool(); }],
    ['mech', '🔁 一鍵環形陣列 ×6', '把選取零件繞 Z 軸環形陣列 6 份', () => { dlg.close(); quickPolarTool(); }],
    ['mech', '📊 一鍵 3×3 矩陣陣列', '自動依物件長寬加 5 mm 間距排成 3×3 矩陣', () => { dlg.close(); quickGridTool(ctx); }],
    ['edit', '🔎 一鍵放大 1.25×', '等比放大選取模型 1.25 倍（右側可改倍率）', () => { dlg.close(); quickScaleTool(1.25); }],
    ['edit', '🔍 一鍵縮小 0.8×', '等比縮小選取模型至 0.8 倍（右側可改倍率）', () => { dlg.close(); quickScaleTool(0.8); }],
    ['edit', '🎯 一鍵居中原點並落地', '將選取零件水平居中到原點且底面貼齊 Z=0', () => { dlg.close(); centerOriginTool(ctx); }],
    ['edit', '⬇️ 全部零件一鍵落地', '將所有顯示中零件底部一次貼齊 Z=0 地面', () => { dlg.close(); dropAllToGroundTool(ctx); }],
    ['edit', '🎨 一鍵分色＋自動建圖層', '替每個頂層零件配對比色並建立獨立圖層', () => { dlg.close(); autoColorLayersTool(); }],
    ['mech', '🧹 清除全部運動動畫', '一鍵把專案中所有零件的運動規則歸零', () => { dlg.close(); clearAllMotionTool(); }],
  ];

  let tab = 'all';
  const body = h('div', { class: 'body' });
  const draw = () => {
    const tabs = h('div', { class: 'seg', style: { marginBottom: '12px' } },
      [['all', `全部（${cards.length + quick.length}）`], ['mech', '機構・葉輪・動畫'], ['box', '外殼・治具・建築'], ['edit', '特徵・開孔・校準']].map(([k, l]) =>
        h('button', { class: tab === k ? 'on' : '', onclick: () => { tab = k; draw(); } }, l)));
    const fc = cards.filter(c => tab === 'all' || c[0] === tab);
    const fq = quick.filter(c => tab === 'all' || c[0] === tab);
    body.replaceChildren(...[
      tabs,
      fc.length && h('div', { class: 'sec' }, `互動式建立精靈（${fc.length}）`),
      fc.length && h('div', { class: 'wiz-grid' }, fc.map(([, t, d, fn]) => h('button', { class: 'wiz-card', onclick: fn }, h('b', {}, t), h('small', {}, d)))),
      fq.length && h('div', { class: 'sec', style: { marginTop: '14px' } }, `一鍵方便工具（${fq.length}）`),
      fq.length && h('div', { class: 'wiz-grid' }, fq.map(([, t, d, fn]) => h('button', { class: 'wiz-card', onclick: fn }, h('b', {}, t), h('small', {}, d)))),
    ].filter(Boolean));
  };
  draw();
  const dlg = modal({ title: '✨ 精靈引導與方便工具（54 項）', cls: 'help', body });
}

export function quickToolsMenu(anchor, ctx) {
  menu(anchor, [
    { label: '開啟精靈與工具中心（54 項）…', icon: 'spark', run: () => openWizardHub(ctx) },
    ctx.tour && { label: '🧭 互動式介面功能導覽（8 步）', icon: 'help', run: () => ctx.tour() },
    { label: '📋 BOM 零件清單與耗材重量表', icon: 'export', run: () => bomTableModal(ctx) },
    null,
    { label: '⚙️ 齒輪嚙合 / 多級減速箱 / 擺線', icon: 'part', run: () => gearWizard(ctx) },
    { label: '🌀 流體葉輪／螺旋槳精靈', icon: 'play', run: () => impellerWizard(ctx) },
    { label: '🔗 曲柄連桿 / 🌀 蘇格蘭軛精靈', icon: 'play', run: () => linkageWizard(ctx) },
    { label: '🤖 舵機雲台 / 🔄 運動動畫精靈', icon: 'play', run: () => motionWizard(ctx) },
    { label: '🎡 一體列印滾柱軸承精靈', icon: 'part', run: () => pipBearingWizard() },
    { label: '🧩 3D 列印關節 / 🎒 快拆插扣', icon: 'part', run: () => buckleWizard() },
    { label: '🔺 旋轉車削 / 🌪️ 放樣 / 〰️ 掃掠', icon: 'revolve', run: () => revolveWizard() },
    { label: '📦 客製外殼盒 / 🗂️ Gridfinity', icon: 'box', run: () => enclosureWizard() },
    { label: '🛠️ 木工鑽孔治具 / 🔬 試管針筒架', icon: 'box', run: () => jigWizard() },
    { label: '🏛️ 建築結構（樓梯／桁架／拱橋）', icon: 'box', run: () => archStructureWizard() },
    { label: '🔩 螺絲開孔 / 🧱 蜂巢散熱開孔', icon: 'hole', run: () => boltWizard() },
    { label: '🔤 文字浮雕 / 🏷️ 銘牌鑰匙圈', icon: 'text', run: () => nameplateWizard() },
    null,
    { label: '🕳️ 一鍵做「專屬型腔收納底座」', icon: 'cut', run: () => negativeTrayTool(ctx) },
    { label: '➕ 一鍵加十字防彎補強肋', icon: 'fuse', run: () => crossRibsTool(ctx) },
    { label: '🧱 一鍵加 4 孔底座法蘭', icon: 'box', run: () => quickFlangeTool(ctx) },
    { label: '🔩 一鍵四角鑽 M3 孔 / 🧲 磁鐵孔', icon: 'hole', run: () => cornerHolesTool(ctx) },
    { label: '✨ 一鍵垂直圓角 / 📐 端面倒角', icon: 'fillet', run: () => quickEdgeTool('fillet') },
    { label: '✂️ 一鍵中線剖半 / 🪞 左右鏡射', icon: 'split', run: () => splitHalfTool(ctx) },
    { label: '🎨 一鍵分色＋自動建圖層', icon: 'group', run: () => autoColorLayersTool() },
  ].filter(Boolean));
}
