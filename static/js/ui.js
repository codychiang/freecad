import { icon } from './icons.js';
export const $ = (s, r = document) => r.querySelector(s);
export function h(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'html') e.innerHTML = v;
    else if (k === 'style' && typeof v === 'object') Object.assign(e.style, v);
    else if (k in e && !['list', 'form'].includes(k) && typeof v !== 'string') e[k] = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  for (const c of kids.flat(9)) if (c != null && c !== false) e.append(c.nodeType ? c : String(c));
  return e;
}
export const ic = n => { const s = h('span', { html: icon(n), style: { display: 'contents' } }); return s; };
export const ibtn = (name, title, onclick, cls = 'ib') => h('button', { class: cls, title, 'aria-label': title, onclick }, ic(name));

export function toast(msg, kind = '', action) {
  const box = $('#toasts');
  const t = h('div', { class: 'toast ' + kind }, h('span', {}, msg));
  if (action) t.append(h('button', { class: 'btn sm', onclick: () => { t.remove(); action.run(); } }, action.label));
  while (box.children.length > 2) box.firstChild.remove();
  box.append(t);
  setTimeout(() => t.remove(), action ? 9000 : kind === 'err' ? 7000 : 3500);
}

export function modal({ title, cls = '', head, body, foot, onclose }) {
  const prev = document.activeElement;
  const close = () => { if (!wrap.isConnected) return; wrap.remove(); document.removeEventListener('keydown', key, true); prev?.focus?.(); onclose?.(); };
  const key = e => {
    if (wrap !== [...document.querySelectorAll('.modal')].at(-1)) return;
    if (e.key === 'Escape') { e.stopPropagation(); e.preventDefault(); close(); }
    if (e.key === 'Tab') {
      const f = [...wrap.querySelectorAll('button,input,select,textarea,[tabindex="0"]')].filter(x => !x.disabled && x.offsetParent);
      if (!f.length) return;
      const i = f.indexOf(document.activeElement);
      if (e.shiftKey ? i <= 0 : i === f.length - 1 || i < 0) { e.preventDefault(); f.at(e.shiftKey ? -1 : 0).focus(); }
    }
  };
  const dlg = h('div', { class: 'dlg ' + cls, role: 'dialog', 'aria-modal': 'true', 'aria-label': title },
    h('header', {}, h('h3', {}, title), head, ibtn('x', '關閉', () => close())), body, foot && h('footer', {}, foot));
  const wrap = h('div', { class: 'modal', onmousedown: e => { if (e.target === wrap) close(); } }, dlg);
  document.body.append(wrap);
  document.addEventListener('keydown', key, true);
  (dlg.querySelector('[autofocus]') || dlg.querySelector('.body input,.body button,footer .pri') || dlg.querySelector('button'))?.focus();
  return { close, el: dlg };
}

export function ask({ title, text, value, ok = '確定', danger, cancel = '取消' }) {
  return new Promise(res => {
    let out = null;
    const inp = value !== undefined ? h('input', { type: 'text', value, autofocus: true, onkeydown: e => { if (e.key === 'Enter') { e.preventDefault(); done(); } } }) : null;
    const done = () => { out = inp ? inp.value.trim() : true; if (inp && !out) return; m.close(); };
    const m = modal({
      title, body: h('div', { class: 'body' }, text && h('p', { class: 'note' }, text), inp),
      foot: [h('button', { class: 'btn', onclick: () => m.close() }, cancel), h('button', { class: 'btn ' + (danger ? 'danger' : 'pri'), onclick: done }, ok)],
      onclose: () => res(out),
    });
    inp?.select();
  });
}

export function menu(anchor, items) {
  document.querySelector('.menu')?.remove();
  const m = h('div', { class: 'menu', role: 'menu' });
  const close = () => { m.remove(); removeEventListener('pointerdown', away, true); removeEventListener('keydown', key, true); };
  const away = e => { if (!m.contains(e.target)) close(); };
  const key = e => {
    const b = [...m.querySelectorAll('button:not(:disabled)')], i = b.indexOf(document.activeElement);
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); }
    if (e.key === 'ArrowDown') { e.preventDefault(); b[(i + 1) % b.length]?.focus(); }
    if (e.key === 'ArrowUp') { e.preventDefault(); b[(i - 1 + b.length) % b.length]?.focus(); }
  };
  for (const it of items) {
    if (!it) { m.append(h('hr')); continue; }
    m.append(h('button', { role: 'menuitem', disabled: !!it.disabled, onclick: () => { close(); it.run(); }, ...(it.over && { onpointerenter: it.over, onfocus: it.over }) }, it.icon && ic(it.icon), it.label, it.key && h('kbd', {}, it.key)));
  }
  document.body.append(m);
  const r = anchor.getBoundingClientRect ? anchor.getBoundingClientRect() : { left: anchor.x, bottom: anchor.y, top: anchor.y };
  m.style.left = Math.min(r.left, innerWidth - m.offsetWidth - 6) + 'px';
  m.style.top = Math.max(4, Math.min(r.bottom + 3, innerHeight - m.offsetHeight - 6)) + 'px';
  setTimeout(() => { addEventListener('pointerdown', away, true); addEventListener('keydown', key, true); m.querySelector('button')?.focus({ preventScroll: true }); });
}
export const fmt = (v, d = 2) => (Math.abs(v) < 0.5 * 10 ** -d ? 0 : v).toLocaleString('en-US', { maximumFractionDigits: d });
