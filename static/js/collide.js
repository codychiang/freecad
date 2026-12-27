// 移動時的碰撞判斷：以實際三角網格檢查兩件是否互相穿入，剛好貼著不算
import { T } from './viewport.js';

// 兩邊各往內縮一點，貼齊的面與網格誤差才不會誤判；兩邊縮的量不同，尺寸相同的零件切齊時仍判斷得出來
const MOVE = 0.04, STAY = 0.09, LEAF = 6, trees = new WeakMap();

/** 三角形的包圍盒樹；nodes 每個節點 6 個座標，kids 為左子節點或三角形範圍 */
function tree(g, inset) {
  let by = trees.get(g); if (!by) trees.set(g, by = new Map()); if (by.has(inset)) return by.get(inset);
  const P = g.attributes.position.array, N = g.attributes.normal.array, I = g.index.array, n = I.length / 3, tri = new Float32Array(n * 9), mid = new Float32Array(n * 3), ord = new Uint32Array(n);
  for (let t = 0; t < n; t++) { ord[t] = t; for (let c = 0; c < 3; c++) for (let k = 0; k < 3; k++) { const i = I[t * 3 + c] * 3 + k, v = P[i] - N[i] * inset; tri[t * 9 + c * 3 + k] = v; mid[t * 3 + k] += v / 3; } }
  const box = [], kids = [];
  const make = (a, b) => {
    const id = kids.length, q = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity], m = [...q]; kids.push(null);
    for (let i = a; i < b; i++) { const t = ord[i]; for (let k = 0; k < 3; k++) { for (let c = 0; c < 3; c++) { const v = tri[t * 9 + c * 3 + k]; if (v < q[k]) q[k] = v; if (v > q[k + 3]) q[k + 3] = v; } const v = mid[t * 3 + k]; if (v < m[k]) m[k] = v; if (v > m[k + 3]) m[k + 3] = v; } }
    box.push(q); if (b - a <= LEAF) { kids[id] = [a, b]; return id; }
    let k = 0; for (let j = 1; j < 3; j++) if (m[j + 3] - m[j] > m[k + 3] - m[k]) k = j;
    const cut = (m[k] + m[k + 3]) / 2; let i = a, j = b - 1; while (i <= j) { if (mid[ord[i] * 3 + k] < cut) i++; else { const t = ord[i]; ord[i] = ord[j]; ord[j--] = t; } }
    if (i === a || i === b) i = (a + b) >> 1; const l = make(a, i), r = make(i, b); kids[id] = [l, r, true]; return id;
  };
  if (n) make(0, n); const v = { tri, ord, box, kids, n }; by.set(inset, v); return v;
}

/** 兩個三角形是否真的交叉（分離軸）；只是碰到不算。會大量呼叫，不另外配置記憶體 */
const A = new Float64Array(9), E = 1e-5;
function apart(x, y, z, a, b, j) {
  const l = Math.hypot(x, y, z); if (l < 1e-9) return false;
  const a0 = x * a[0] + y * a[1] + z * a[2], a1 = x * a[3] + y * a[4] + z * a[5], a2 = x * a[6] + y * a[7] + z * a[8], b0 = x * b[j] + y * b[j + 1] + z * b[j + 2], b1 = x * b[j + 3] + y * b[j + 4] + z * b[j + 5], b2 = x * b[j + 6] + y * b[j + 7] + z * b[j + 8], e = E * l;
  return Math.max(a0, a1, a2) <= Math.min(b0, b1, b2) + e || Math.max(b0, b1, b2) <= Math.min(a0, a1, a2) + e;
}
function cross(a, b, j) {
  for (let k = 0; k < 3; k++) if (Math.max(a[k], a[k + 3], a[k + 6]) <= Math.min(b[j + k], b[j + k + 3], b[j + k + 6]) || Math.max(b[j + k], b[j + k + 3], b[j + k + 6]) <= Math.min(a[k], a[k + 3], a[k + 6])) return false;
  const ux = a[3] - a[0], uy = a[4] - a[1], uz = a[5] - a[2], vx = a[6] - a[3], vy = a[7] - a[4], vz = a[8] - a[5]; if (apart(uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx, a, b, j)) return false;
  const px = b[j + 3] - b[j], py = b[j + 4] - b[j + 1], pz = b[j + 5] - b[j + 2], qx = b[j + 6] - b[j + 3], qy = b[j + 7] - b[j + 4], qz = b[j + 8] - b[j + 5]; if (apart(py * qz - pz * qy, pz * qx - px * qz, px * qy - py * qx, a, b, j)) return false;
  for (let m = 0; m < 9; m += 3) {
    const n = (m + 3) % 9, x = a[n] - a[m], y = a[n + 1] - a[m + 1], z = a[n + 2] - a[m + 2];
    for (let c = 0; c < 9; c += 3) { const d = (c + 3) % 9, r = b[j + d] - b[j + c], s = b[j + d + 1] - b[j + c + 1], t = b[j + d + 2] - b[j + c + 2]; if (apart(y * t - z * s, z * r - x * t, x * s - y * r, a, b, j)) return false; }
  }
  return true;
}
/** 點 p 是否在封閉網格內：三個方向投票，避免剛好擦過邊 */
function inside(t, p) {
  let yes = 0;
  for (const d of [[0.5377, 0.2871, 0.7927], [-0.7213, 0.6151, 0.3185], [0.2219, -0.8911, 0.3959]]) {
    let c = 0; const go = [0];
    while (go.length) {
      const id = go.pop(), q = t.box[id]; let lo = 0, hi = Infinity; for (let k = 0; k < 3; k++) { const a = (q[k] - p[k]) / d[k], b = (q[k + 3] - p[k]) / d[k]; lo = Math.max(lo, Math.min(a, b)); hi = Math.min(hi, Math.max(a, b)); } if (lo > hi) continue;
      const [l, r, node] = t.kids[id]; if (node) { go.push(l, r); continue; }
      for (let i = l; i < r; i++) {
        const o = t.ord[i] * 9, m = t.tri, e = [m[o + 3] - m[o], m[o + 4] - m[o + 1], m[o + 5] - m[o + 2]], f = [m[o + 6] - m[o], m[o + 7] - m[o + 1], m[o + 8] - m[o + 2]], h = [d[1] * f[2] - d[2] * f[1], d[2] * f[0] - d[0] * f[2], d[0] * f[1] - d[1] * f[0]], a = e[0] * h[0] + e[1] * h[1] + e[2] * h[2]; if (Math.abs(a) < 1e-12) continue;
        const s = [p[0] - m[o], p[1] - m[o + 1], p[2] - m[o + 2]], u = (s[0] * h[0] + s[1] * h[1] + s[2] * h[2]) / a; if (u < 0 || u > 1) continue; const q2 = [s[1] * e[2] - s[2] * e[1], s[2] * e[0] - s[0] * e[2], s[0] * e[1] - s[1] * e[0]], v = (d[0] * q2[0] + d[1] * q2[1] + d[2] * q2[2]) / a; if (v < 0 || u + v > 1) continue;
        if ((f[0] * q2[0] + f[1] * q2[1] + f[2] * q2[2]) / a > 0) c++;
      }
    }
    yes += c & 1;
  }
  return yes > 1;
}
const centre = (t, i = 0) => [0, 1, 2].map(k => (t.tri[i * 9 + k] + t.tri[i * 9 + k + 3] + t.tri[i * 9 + k + 6]) / 3);

/** 網格 g（放在 M，相對於 h 的座標）是否穿進網格 h */
export function clash(g, h, M) {
  const a = tree(g, MOVE), b = tree(h, STAY), e = M.elements; if (!a.n || !b.n) return false;
  const turn = q => { const r = [0, 0, 0, 0, 0, 0]; for (let k = 0; k < 3; k++) { let c = e[12 + k], w = 0; for (let j = 0; j < 3; j++) { c += e[j * 4 + k] * (q[j] + q[j + 3]) / 2; w += Math.abs(e[j * 4 + k]) * (q[j + 3] - q[j]) / 2; } r[k] = c - w; r[k + 3] = c + w; } return r; }; // 包圍盒轉到 h 的座標
  const cache = new Map(), at = i => { let q = cache.get(i); if (!q) cache.set(i, q = turn(a.box[i])); return q; }, size = q => q[3] - q[0] + q[4] - q[1] + q[5] - q[2], go = [0, 0];
  while (go.length) {
    const j = go.pop(), i = go.pop(), p = at(i), q = b.box[j]; if (p[0] >= q[3] || p[3] <= q[0] || p[1] >= q[4] || p[4] <= q[1] || p[2] >= q[5] || p[5] <= q[2]) continue;
    const u = a.kids[i], v = b.kids[j];
    if (u[2] && (!v[2] || size(p) >= size(q))) go.push(u[0], j, u[1], j); else if (v[2]) go.push(i, v[0], i, v[1]);
    else for (let s = u[0]; s < u[1]; s++) { const o = a.ord[s] * 9; for (let c = 0; c < 9; c += 3) for (let k = 0; k < 3; k++) A[c + k] = e[k] * a.tri[o + c] + e[4 + k] * a.tri[o + c + 1] + e[8 + k] * a.tri[o + c + 2] + e[12 + k]; for (let t = v[0]; t < v[1]; t++) if (cross(A, b.tri, b.ord[t] * 9)) return true; }
  }
  return inside(b, new T.Vector3(...centre(a)).applyMatrix4(M).toArray()) || inside(a, new T.Vector3(...centre(b)).applyMatrix4(M.clone().invert()).toArray()); // 表面沒交叉，但整件在裡面
}
