// 長時間計算的提示：超過半秒才出現，完成後自動關閉
import { h } from './ui.js';
import { apiJson } from './store.js';

const wait = ms => new Promise(r => setTimeout(r, ms));
const STEP = { 計算特徵: [0, 0.55], 排列零件: [0.55, 0.33], 產生畫面: [0.88, 0.09], 檢查干涉: [0.1, 0.87] }; // 各階段在進度條上的起點與長度
let n = 0, box = null, job = 0, text = '';

/** 執行 fn，期間顯示進度；可巢狀呼叫，全部完成才關閉。 */
export async function withProgress(label, fn) {
  if (label) text = label;
  if (!n++) start(++job);
  try { return await fn(); } finally { if (!--n) { const my = job; setTimeout(() => { if (!n && my === job) stop(); }, 200); } }
}
export function setLabel(label) { text = label; }

async function start(my) {
  const t0 = performance.now(); await wait(500);
  if (my !== job || (!n && !box)) return;
  const title = h('b', {}, text || '重新計算模型'), sub = h('span', {}, '準備中'), sec = h('small', {}), fill = h('i');
  box = h('div', { class: 'prog', role: 'status', 'aria-live': 'polite' }, title, h('div', { class: 'bar', role: 'progressbar' }, fill), h('div', { class: 'row' }, sub, sec));
  document.body.append(box); let p = 0, last = '', since = performance.now(), poll = 0, info = {};
  while (my === job && box) {
    const now = performance.now();
    if (now > poll) { poll = Infinity; apiJson('progress').then(r => { info = r; }).catch(() => {}).finally(() => { poll = performance.now() + 250; }); }
    const key = `${info.step}/${info.i}`; if (key !== last) { last = key; since = now; }
    // 已完成項目的比例，加上目前項目依時間漸進，永不超過 97%
    const part = 1 - Math.exp(-(now - since) / 5000), k = info.n ? ((info.i || 0) + part) / info.n : part, [a, w] = STEP[info.step] || [0, 0.5], q = a + w * k; p = Math.max(p, Math.min(0.97, q));
    fill.style.width = `${p * 100}%`; title.textContent = text || '重新計算模型'; sub.textContent = info.name ? `${info.step}：${info.name}${info.n > 1 ? `（${Math.min(info.i + 1, info.n)}/${info.n}）` : ''}` : '計算中'; sec.textContent = `${Math.floor((now - t0) / 1000)} 秒`;
    await wait(80);
  }
}
function stop() { job++; text = ''; if (!box) return; const b = box; box = null; b.querySelector('.bar i').style.width = '100%'; b.classList.add('done'); setTimeout(() => b.remove(), 260); }
