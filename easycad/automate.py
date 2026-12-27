"""自動組裝：把隨意擺放的齒輪排到正確位置、對齊齒槽、推算運動，並補上軸承、軸、防脫件、底座與配對齒輪。

plan(doc, ids, opts) 只計算、不修改傳入的文件，回傳 {steps, problems, notes, doc, driver, drivers, check}。
opts: driver 主動齒輪、ratio 單顆齒輪時的減速比、off／on 取消或額外勾選的項目、check 是否模擬運轉。
角度一律以「繞世界軸正向、由 u 轉向 v」計算，u、v 為軸向之後的兩個座標（循環順序）。
"""
import copy
import math
import time

import build123d as bd
import numpy as np

from . import assembly, library, motion
from .engine import LRU, PROGRESS, Evaluator, FeatureError
from .expr import ExprError, evaluate

SPURS = {"spur", "helical", "herring", "ringgear", "double_gear"}
TODO = {"rack": "齒條", "bevel": "傘齒輪", "worm": "蝸桿", "worm_wheel": "蝸輪", "sprocket": "鏈輪", "gt2": "同步帶輪", "htd5m_pulley": "同步帶輪", "vpulley": "皮帶輪",
        "cycloid_disc": "擺線輪", "geneva_wheel": "槽輪"}
THROUGH = {"fuse", "cut", "fillet", "chamfer", "hole", "group"}  # 穿過這些特徵仍是同一顆齒輪
ROT = {0: (0, 90, 0), 1: (-90, 0, 0), 2: (0, 0, 0)}  # 把零件的 Z 軸轉到世界 X、Y、Z
SEAT, SLIDE, PRESS = .15, .3, .1  # 直徑餘量：軸承座、滑動配合、緊配合
JOB = [0]  # 有新的要求時，讓進行中的模擬提早結束
_VOL = LRU(2000)  # 兩件在相同相對位置的重疊體積
STEEL, BASE, DARK = "#b9c0c9", "#3b4350", "#2b3038"


def r4(x):
    return round(float(x), 4) + 0.0


def is_num(v):
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def add_to(v, d):
    """座標加位移；原本是算式就保留算式"""
    if abs(d) < 1e-6:
        return v
    return r4(float(v or 0) + d) if is_num(v or 0) else f"{v} {'-' if d < 0 else '+'} {r4(abs(d))}"


def raw(v):
    return str(r4(v)) if is_num(v) else f"({v})"


class Gear:
    """一段齒；雙聯齒輪會有兩段"""

    def __init__(self, ev, root, leaf, M, sec=0):
        self.root, self.leaf, self.sec, self.M = root, leaf, sec, M
        p = ev.nodes[leaf].get("p", {})
        self.part = p["part"]
        spec = {q["key"]: q["default"] for q in library.PARTS[self.part]["params"]}
        num = lambda k: float(evaluate(p.get(k) if p.get(k) not in (None, "") else spec[k], ev.env)) if k in spec else 0.0
        zk, hk = ("z1", "h1") if sec == 0 else ("z2", "h2")
        self.zkey = zk if self.part == "double_gear" else "z"
        self.m, self.z = num("m"), round(num(self.zkey))
        self.mraw, self.zraw = p.get("m", spec["m"]), p.get(self.zkey, spec[self.zkey])
        self.h = num(hk) if self.part == "double_gear" else num("h")
        self.w0 = num("h1") if sec else 0.0
        self.bore, self.back = num("bore"), num("back") if "back" in spec else None
        self.hub = num("hub_h") if num("hub_d") > 0 else 0.0
        self.pa, self.internal = float(p.get("pa", spec.get("pa", 20))), self.part == "ringgear"
        self.beta = num("beta") if "beta" in spec else 0.0
        self.herr = self.part == "herring"
        self.od = self.m * self.z + 2.5 * self.m + 2 * num("wall") if self.internal else self.m * (self.z + 2)
        self.refresh(M)

    def refresh(self, M):
        self.M = M
        d = M[:3, 2]
        self.ax = int(np.argmax(np.abs(d)))
        self.sgn = 1 if d[self.ax] > 0 else -1
        self.square = abs(d[self.ax]) > .9998
        self.u, self.v = (self.ax + 1) % 3, (self.ax + 2) % 3
        self.c = np.array([M[self.u, 3], M[self.v, 3]])
        self.th = math.degrees(math.atan2(M[self.v, 0], M[self.u, 0]))
        a = M[self.ax, 3] + self.sgn * self.w0
        b = a + self.sgn * self.h
        self.lo, self.hi, self.mid = min(a, b), max(a, b), (a + b) / 2
        # 斜齒在齒寬中央的角度
        k = math.degrees(math.tan(math.radians(self.beta)) / (self.m * self.z / 2))
        self.lead = self.sgn * k * self.h / 2 if self.herr else k * (self.mid - M[self.ax, 3])

    @property
    def span(self):
        """含輪轂的軸向範圍"""
        q = self.sgn * self.hub
        return self.lo + min(q, 0), self.hi + max(q, 0)


def mates(a, b):
    """兩段齒能否咬合（模數另外檢查）"""
    return a.ax == b.ax and a.pa == b.pa and not (a.internal and b.internal) and not ((a.internal or b.internal) and (a.beta or b.beta)) \
        and a.herr == b.herr and abs(abs(a.beta) - abs(b.beta)) < 1e-6


def center(a, b):
    return a.m * abs(a.z - b.z if a.internal or b.internal else a.z + b.z) / 2


def wrap(x, p=360.0):
    return (x + p / 2) % p - p / 2


def mesh_angle(a, b, phi):
    """a 不動時，位在 phi 方向的 b 應有的角度（齒寬中央）；b 每隔 360/z 都成立"""
    if a.internal:
        return phi - (phi - a.th - a.lead) * a.z / b.z
    if b.internal:
        q = phi + 180
        return q - (q - a.th - a.lead) * a.z / b.z
    return phi + 180 - 180 / b.z + (phi - a.th - a.lead) * a.z / b.z


def loc_mat(pos, rot):
    return assembly.mat(bd.Location(tuple(pos), tuple(rot)))


def spin(ax, deg):
    u, v, q = (ax + 1) % 3, (ax + 2) % 3, math.radians(deg)
    M = np.eye(4)
    M[u, u] = M[v, v] = math.cos(q)
    M[v, u], M[u, v] = math.sin(q), -math.sin(q)
    return M


class Planner:
    def __init__(self, doc, ids, opts, job=None):
        self.job = JOB[0] if job is None else job
        self.doc = copy.deepcopy({k: v for k, v in doc.items() if k != "thumb"})
        self.doc.setdefault("params", [])
        self.opts, self.off, self.on = opts, set(opts.get("off") or []), set(opts.get("on") or [])
        self.steps, self.problems, self.notes, self.touched, self.pairs = [], [], [], set(), []
        self.ids, self.links, self.holes = set(ids or []), [], []
        self.driver = opts.get("driver")
        self.eval()
        if self.ids:
            self.ids = {self.top(i) for i in self.ids if i in self.ev.nodes}

    # ---------- 共用 ----------
    def eval(self):
        self.ev = Evaluator(self.doc).run()
        self.used = self.ev.consumed()

    def node(self, i):
        return self.ev.nodes[i]

    def name(self, i):
        return self.node(i).get("name", i)

    def top(self, i):
        for _ in range(200):
            p = next((n["id"] for n in self.doc["nodes"] if i in n.get("in", [])), None)
            if not p:
                return i
            i = p
        return i

    def step(self, sid, group, text, default=True):
        """登記一項建議；回傳是否要執行"""
        use = sid not in self.off if default else sid in self.on
        self.steps.append({"id": sid, "group": group, "text": text, "on": use})
        return use

    def roots(self):
        hidden = {q["id"] for q in self.doc.get("layers") or [] if q.get("visible") is False}
        return [n for n in self.doc["nodes"] if n["id"] not in self.used and n["id"] not in self.ev.errors and n["type"] != "sketch"
                and n.get("visible", True) and n.get("layer") not in hidden]

    def scan(self):
        """每個頂層物件內的齒輪"""
        self.gears, self.planets, self.todo = [], {}, set()

        def walk(root, nid, M):
            n = self.node(nid)
            M = M @ assembly.mat(self.ev.vals[nid].loc)
            pid = n.get("p", {}).get("part") if n["type"] == "part" else None
            if pid in SPURS:
                for s in range(2 if pid == "double_gear" else 1):
                    self.gears.append(Gear(self.ev, root, nid, M, s))
            elif pid in TODO:
                self.todo.add(TODO[pid])
            elif n["type"] in THROUGH and not n.get("off"):
                for c in n.get("in", [])[:None if n["type"] in ("fuse", "group") else 1]:
                    walk(root, c, M)
            elif n["type"] == "polar" and nid == root and n.get("in"):
                c = self.node(n["in"][0])
                if c["type"] == "part" and c.get("p", {}).get("part") in SPURS - {"ringgear", "double_gear"}:
                    self.planets[root] = Gear(self.ev, root, c["id"], M @ assembly.mat(self.ev.vals[c["id"]].loc))
        for n in self.roots():
            if not self.ids or n["id"] in self.ids:
                walk(n["id"], n["id"], np.eye(4))

    def of(self, root):
        return [g for g in self.gears if g.root == root]

    def new(self, typ, name, p, pos=(0, 0, 0), rot=(0, 0, 0), ins=(), **k):
        used, base, i = {n.get("name") for n in self.doc["nodes"]}, name, 2
        while name in used:
            name, i = f"{base} {i}", i + 1
        ids, j = {n["id"] for n in self.doc["nodes"]}, len(self.doc["nodes"]) + 1
        while f"a{j}" in ids:
            j += 1
        n = {"id": f"a{j}", "type": typ, "name": name, "visible": True, "pos": [v if isinstance(v, str) else r4(v) for v in pos], "rot": list(rot), "p": p, "in": list(ins), **k}
        self.doc["nodes"].append(n)
        self.touched.add(n["id"])
        return n["id"]

    def raw_node(self, i):
        return next(n for n in self.doc["nodes"] if n["id"] == i)

    # ---------- 主流程 ----------
    def run(self):
        self.scan()
        for t in sorted(self.todo):
            self.notes.append(f"{t}目前還不能自動組裝，位置維持不變")
        ext = [g for g in self.gears if not g.internal]
        if not self.gears and not self.planets:
            self.problems.append("沒有找到齒輪。請先從零件庫加入正齒輪、斜齒輪、人字齒輪或內齒環")
            return self.result()
        self.pick_driver()
        single = len({g.root for g in self.gears}) == 1 and not self.planets and len(ext) == len(self.gears)
        if single:
            self.mate()
        self.fix()
        ok = self.planetary() if any(g.internal for g in self.gears) else False
        if not ok:
            self.chain()
        self.motions()
        self.hardware()
        self.eval()
        for i, e in self.ev.errors.items():
            if i in self.touched:
                self.problems.append(f"「{self.name(i)}」無法產生：{e}")
        return self.result()

    def result(self):
        out = {"steps": self.steps, "problems": self.problems, "notes": self.notes, "driver": self.driver, "doc": {"params": self.doc["params"], "nodes": self.doc["nodes"]},
               "drivers": [{"id": i, "name": self.name(i)} for i in dict.fromkeys(g.root for g in getattr(self, "gears", []) if not g.internal)], "check": None,
               "single": any(s["id"] == "mate" for s in self.steps),
               "group": sorted((self.touched | {g.root for g in getattr(self, "gears", [])}) & {n["id"] for n in self.roots()})}
        out["joints"] = self.joints()
        if self.opts.get("check"):
            out["check"] = self.check()
        return out

    def joints(self):
        """記住的接合：同一根軸上的零件一起動，底座的孔跟著軸，齒輪之間記住咬合"""
        from . import joints
        if not hasattr(self, "speed"):
            return []
        at = lambda i: joints.world(self, i)
        live = {n["id"] for n in self.roots()}
        if getattr(self, "planet", None):  # 行星組是一個整體
            hub = self.planet["ring"].root
            rest = sorted(((self.touched | {g.root for g in self.gears} | set(self.speed)) & live) - {hub})
            pairs = [("link", hub, i) for i in rest]
        else:
            pairs = [q for q in self.links if q[1] in live and q[2] in live] + [("hole", g, c) for g, c in self.holes if c in self.ev.vals]
            pairs += [("mesh", a.root, b.root) for a, b in self.pairs if a.root != b.root]
        return [{**joints.link(self, k, a, b, at(a), at(b)), "auto": True} for k, a, b in dict.fromkeys(pairs)]

    def pick_driver(self):
        cand = list(dict.fromkeys(g.root for g in self.gears if not g.internal)) or list(dict.fromkeys(g.root for g in self.gears))
        if self.driver not in cand:
            def ratio(i):
                m = self.node(i).get("motion") or {}
                try:
                    return abs(self.ev.num(m, "ratio", 0)) if m.get("kind") == "rotate" else 0
                except (ExprError, FeatureError):
                    return 0
            self.driver = next((i for i in cand if abs(ratio(i) - 1) < 1e-6), cand[0] if cand else None)

    # ---------- 補配對齒輪 ----------
    def mate(self):
        g = self.gears[0]
        try:
            k = float(self.opts.get("ratio") or 2)
        except (TypeError, ValueError):
            k = 2.0
        k = min(max(k, .1), 12)
        z = min(max(round(g.z * k), 10), 200)
        if not self.step("mate", "補件", f"補一顆 {z} 齒的配對齒輪（模數 {g.m:g}），轉速比 {z / g.z:.3g}:1"):
            return
        part = g.part if g.part in ("spur", "helical", "herring") else "spur"
        p = {"part": part, "m": g.mraw, "z": z, "h": r4(g.h), "bore": r4(g.bore), "back": max(g.back or 0, .1)}
        if g.beta:
            p["beta"] = r4(-g.beta if part == "helical" else g.beta)
        if part == "spur":
            p["pa"] = f"{g.pa:g}"
        M = g.M.copy()
        M[g.u, 3] += g.m * (g.z + z) / 2
        q = bd.Location(tuple(M[:3, 3]), ROT[g.ax])
        i = self.new("part", "配對齒輪", p, [*q.position], ROT[g.ax], color="#2a9d9a", material="pla")
        if self.ids:
            self.ids.add(i)
        self.eval()
        self.scan()

    # ---------- 修正參數 ----------
    def fix(self):
        d = next((g for g in self.gears if g.root == self.driver), None) or self.gears[0]
        changed = False
        for g in self.gears + list(self.planets.values()):
            if g is d or g.sec:
                continue
            p = self.raw_node(g.leaf)["p"]
            if not g.square:
                continue
            if abs(g.m - d.m) > 1e-6 and not any(abs(g.m - o.m) < 1e-6 and mates(g, o) for o in self.gears if o.root != g.root):
                if self.step(f"module:{g.leaf}", "修正", f"「{self.name(g.root)}」模數由 {g.m:g} 改成 {d.m:g}，否則無法與「{self.name(d.root)}」咬合（大小會改變）", False):
                    p["m"] = d.mraw
                    changed = True
                    self.touched.add(g.root)
            if g.part == "helical" and d.part == "helical" and abs(g.beta + d.beta) > 1e-6 and len(self.gears) == 2:
                if self.step(f"beta:{g.leaf}", "修正", f"「{self.name(g.root)}」螺旋方向改成相反（{-d.beta:g}°），兩顆斜齒輪才能平行咬合"):
                    p["beta"] = r4(-d.beta)
                    changed = True
                    self.touched.add(g.root)
        low = [g for g in self.gears + list(self.planets.values()) if g.back is not None and g.back < .1 - 1e-9 and not g.sec]
        if low and self.step("back", "修正", f"齒面背隙加大到 0.15 mm（{len(low)} 顆），太緊印出來會卡住"):
            for g in low:
                self.raw_node(g.leaf)["p"]["back"] = .15
                self.touched.add(g.root)
            changed = True
        if changed:
            self.eval()
            self.scan()

    # ---------- 移動 ----------
    def coax(self, root):
        """原本就與齒輪同軸的零件（軸、軸承、墊圈…），移動齒輪時一起帶走"""
        gs = self.of(root) or [self.planets[root]]
        g, out = gs[0], []
        rs = {q.root for q in self.gears} | set(self.planets)
        for n in self.roots():
            i = n["id"]
            if i in rs or self.ids and i not in self.ids:
                continue
            b = self.ev.vals[i].shape.bounding_box()
            lo, hi = np.array([*b.min]), np.array([*b.max])
            mid, size = (lo + hi) / 2, hi - lo
            if abs(mid[g.u] - g.c[0]) < .3 and abs(mid[g.v] - g.c[1]) < .3 and max(size[g.u], size[g.v]) < g.od * 1.3 \
                    and lo[g.ax] < g.hi + 40 and hi[g.ax] > g.lo - 40 and sum(np.hypot(*(o.c - g.c)) < .3 for o in self.gears if o.root != root) == 0:
                out.append(i)
        return out

    def apply(self, root, D, link=None):
        """世界變換 D 套到頂層物件；link = {欄位: 算式} 時改寫成算式"""
        n = self.raw_node(root)
        M = D @ assembly.mat(self.ev.vals[root].loc)
        pos, rot = list(n.get("pos") or (0, 0, 0)), list(n.get("rot") or (0, 0, 0))
        cur = assembly.mat(self.ev.vals[root].loc)
        flat = abs(D[2, 2] - 1) < 1e-9 and all(is_num(v or 0) and abs(float(v or 0)) < 1e-9 for v in rot[:2])
        if flat:
            rot[2] = add_to(rot[2], math.degrees(math.atan2(D[1, 0], D[0, 0])))
        elif np.abs(D[:3, :3] - np.eye(3)).max() > 1e-9:
            from .ai_claude import _loc
            rot = [r4(v) for v in _loc(M).orientation]
        for k in range(3):
            pos[k] = add_to(pos[k], M[k, 3] - cur[k, 3])
        n["pos"], n["rot"] = pos, rot
        if link:
            for k, e in link.get("pos", {}).items():
                n["pos"][k] = e
            if link.get("rot"):
                n["rot"][2] = link["rot"]
        self.touched.add(root)

    def placed(self, g, c, th, mid):
        """讓齒輪 g 的中心到 c、齒寬中央到 mid、中央角度為 th（mod 齒距）所需的世界變換，與轉角"""
        turn = wrap(th - g.th - g.lead, 360 / g.z)
        P = np.eye(4)
        P[g.u, 3], P[g.v, 3] = g.c
        Q = np.eye(4)
        Q[g.u, 3], Q[g.v, 3], Q[g.ax, 3] = c[0], c[1], mid - g.mid
        return Q @ spin(g.ax, turn) @ np.linalg.inv(P), turn

    def flip(self, g):
        """人字齒輪翻面，讓齒紋方向相反"""
        u = np.eye(3)[g.u]
        R = np.eye(4)
        R[:3, :3] = 2 * np.outer(u, u) - np.eye(3)
        p = np.zeros(3)
        p[g.u], p[g.v], p[g.ax] = *g.c, g.mid
        R[:3, 3] = p - R[:3, :3] @ p
        return R

    def shift_all(self, root, D):
        for g in self.of(root):
            g.refresh(D @ g.M)
        if root in self.planets:
            self.planets[root].refresh(D @ self.planets[root].M)

    def move(self, root, D, turn, text, link=None):
        """登記並套用一個移動；回傳是否已在正確位置或已套用"""
        g = (self.of(root) or [self.planets.get(root)])[0]
        p = np.array([g.M[0, 3], g.M[1, 3], g.M[2, 3], 1])
        dist = np.abs((D @ p - p)[:3]).max()
        if dist < .02 and abs(turn) * math.pi / 180 * g.m * g.z / 2 < .06 and abs(D[g.ax, g.ax] - 1) < 1e-6:
            return True
        if not self.step(f"move:{root}", "位置", text):
            return False
        for i in self.coax(root):
            T = np.eye(4)
            T[:3, 3] = (D @ p - p)[:3]
            self.apply(i, T)
        self.apply(root, D, link)
        self.shift_all(root, D)
        return True

    def linked(self, a, b, phi):
        """兩顆都是單純齒輪且用了設計變數時，把位置與角度寫成算式，改變數後仍會貼合"""
        if b.ax != 2 or b.leaf != b.root or a.leaf != a.root or b.sgn < 0 or a.sgn < 0 or a.beta or b.beta or all(map(is_num, (a.zraw, b.zraw, a.mraw))):
            return None
        A = self.raw_node(a.root)
        ra = A.get("rot") or [0, 0, 0]
        if any(not is_num(v or 0) or float(v or 0) for v in ra[:2]):
            return None
        za, zb, m, f = raw(a.zraw), raw(b.zraw), raw(a.mraw), r4(phi % 360)
        d = f"{m}*abs({za} - {zb})/2" if a.internal or b.internal else f"{m}*({za} + {zb})/2"
        pos = {}
        for k, t, name in ((0, math.cos(math.radians(phi)), "cos"), (1, math.sin(math.radians(phi)), "sin")):
            if abs(t) > 1e-9:
                q = d if abs(t - 1) < 1e-9 else f"-{d}" if abs(t + 1) < 1e-9 else f"{d}*{name}({f})"
                o = (A.get("pos") or [0, 0, 0])[k]
                pos[k] = q if is_num(o or 0) and not float(o or 0) else f"{raw(o)} + {q}"
        t = f"({raw(ra[2] or 0)})" if not is_num(ra[2] or 0) or float(ra[2] or 0) else ""
        rel = (lambda q: f"({q} - {t})" if t else f"{q}")
        q = r4((phi + 180) % 360)
        if a.internal:
            rot = f"{f} - {rel(f)}*{za}/{zb}"
        elif b.internal:
            rot = f"{q} - {rel(q)}*{za}/{zb}"
        else:
            rot = f"{q} - 180/{zb}" + (f" + {rel(f)}*{za}/{zb}" if t or f else "")
        return {"pos": pos, "rot": rot}

    # ---------- 傳動鏈 ----------
    def chain(self):
        """由主動齒輪出發，依「目前位置與正確中心距的差」最小者優先接上"""
        self.speed = {self.driver: (1.0, "1")}
        done, todo = [self.driver], [r for r in dict.fromkeys(g.root for g in self.gears) if r != self.driver]
        first = self.of(self.driver)[0]
        for r in list(todo):
            g = self.of(r)[0]
            if not g.square or g.ax != first.ax:
                todo.remove(r)
                self.problems.append(f"「{self.name(r)}」與主動齒輪的軸向不同，請先轉成同方向")
        if not first.square:
            self.problems.append(f"「{self.name(self.driver)}」的軸是斜的，目前只支援沿 X、Y、Z 方向")
            return
        start = {id(g): (g.c.copy(), g.lo, g.hi) for g in self.gears}
        while todo:
            best = None
            for r in todo:
                for b in self.of(r):
                    for a in (g for q in done for g in self.of(q)):
                        (ca, la, ha), (cb, lb, hb) = start[id(a)], start[id(b)]
                        d, over = float(np.hypot(*(cb - ca))), min(ha, hb) - max(la, lb)
                        if d < .5 and over < .05 and not a.internal and not b.internal:
                            cost, kind = max(0, -over) * .01, "coax"  # 同一根軸上的另一顆
                        elif abs(a.m - b.m) < 1e-6 and mates(a, b):
                            cost, kind = abs(d - center(a, b)) + (0 if over > 0 else a.m * 4 + abs(over) * .2), "mesh"  # 高度錯開的優先順序較低
                        else:
                            continue
                        if best is None or cost < best[0] - 1e-9:
                            best = (cost, kind, a, b)
            if not best:
                for r in todo:
                    b = self.of(r)[0]
                    self.problems.append(f"「{self.name(r)}」找不到能咬合的齒輪，模數、壓力角或齒形不同（目前模數 {b.m:g}、{b.z} 齒）")
                break
            _, kind, a, b = best
            todo.remove(b.root)
            s, e = self.speed[a.root]
            if kind == "coax":
                D = np.eye(4)
                D[a.u, 3], D[a.v, 3] = a.c - b.c
                self.move(b.root, D, 0, f"「{self.name(b.root)}」與「{self.name(a.root)}」放在同一根軸上")
                self.speed[b.root] = (s, e)
                done.append(b.root)
                continue
            if self.place(a, b, done):
                k = a.z / b.z * (1 if a.internal or b.internal else -1)
                za, zb = raw(a.zraw).strip("()"), raw(b.zraw).strip("()")
                lit = is_num(a.zraw) and is_num(b.zraw)
                ex = None if lit or e is None else f"{'' if k > 0 else '-'}{raw(a.zraw)}/{raw(b.zraw)}" if e == "1" else f"({e})*{'' if k > 0 else '-1*'}{raw(a.zraw)}/{raw(b.zraw)}"
                self.speed[b.root] = (s * k, ex)
                self.pairs.append((a, b))
                done.append(b.root)
            else:
                self.notes.append(f"「{self.name(b.root)}」維持原位，不加入連動")
        # 其他已經落在正確中心距的組合（迴路）也要檢查
        for i, a in enumerate(self.gears):
            for b in self.gears[:i]:
                if a.root != b.root and a.root in self.speed and b.root in self.speed and abs(a.m - b.m) < 1e-6 and mates(a, b) and min(a.hi, b.hi) - max(a.lo, b.lo) > .1 \
                        and abs(np.hypot(*(a.c - b.c)) - center(a, b)) < a.m * 1.5 and not any({a.root, b.root} == {p.root, q.root} for p, q in self.pairs):
                    self.pairs.append((b, a))

    def place(self, a, b, done):
        cd = center(a, b)
        if cd < 1e-6:
            self.problems.append(f"「{self.name(a.root)}」與「{self.name(b.root)}」齒數相同，內齒環內放不下")
            return False
        if (a.internal or b.internal) and abs(a.z - b.z) < 8:
            self.problems.append(f"內齒環與「{self.name(b.root if a.internal else a.root)}」齒數太接近，至少要差 8 齒才不會卡齒")
            return False
        flip = a.herr and b.herr and a.sgn == b.sgn
        F = np.eye(4)
        if flip:
            F = self.flip(b)
            self.shift_all(b.root, F)
        v = b.c - a.c
        phi0 = math.degrees(math.atan2(v[1], v[0])) if np.hypot(*v) > .05 else 0.0
        if abs(wrap(phi0, 90)) < 3:
            phi0 = round(phi0 / 90) * 90.0  # 幾乎水平或垂直就擺正
        others = [g for r in done for g in self.of(r) if g is not a]
        mine, near = self.of(b.root), others + [x for x in self.of(a.root) if x is not a]
        # 齒寬已大致重疊就不動高度，否則置中；置中會撞到旁邊的齒輪（例如雙聯齒輪的另一段）時，再試緊鄰它的高度
        mids = [a.mid if min(a.hi, b.hi) - max(a.lo, b.lo) < min(a.h, b.h) * .6 or flip or a.herr else b.mid]
        if not (flip or a.herr):
            side = [w for o in near if not o.internal for w in (o.hi + .5 + b.h / 2, o.lo - .5 - b.h / 2)]
            mids += sorted((w for w in [a.mid] + side if min(a.hi, w + b.h / 2) - max(a.lo, w - b.h / 2) >= min(a.h, b.h) * .6 - 1e-6), key=lambda w: abs(w - mids[0]))

        def free(phi, mid):
            shift = mid - b.mid
            c = a.c + cd * np.array([math.cos(math.radians(phi)), math.sin(math.radians(phi))])
            for q in mine:
                for o in near:
                    if o.internal or q.internal or min(o.hi, q.hi + shift) - max(o.lo, q.lo + shift) < .05:
                        continue
                    d = float(np.hypot(*(c - o.c)))
                    if d < (o.od + q.od) / 2 - 1e-6 and not (abs(d - center(o, q)) < .02 and abs(o.m - q.m) < 1e-6):
                        return False
            return True
        exact = abs(np.hypot(*v) - cd) < .02
        turns = [0] if exact else [s * k * 15 for k in range(13) for s in (1, -1)]
        phi, mid = next(((phi0 + t, w) for t in turns for w in mids if free(phi0 + t, w)), (phi0 if exact else None, mids[0]))
        if phi is None:
            self.problems.append(f"「{self.name(b.root)}」周圍放不下，會和其他齒輪重疊")
            self.shift_all(b.root, np.linalg.inv(F))
            return False
        if exact:
            phi = math.degrees(math.atan2(v[1], v[0]))
        phi = r4(phi)
        c = a.c + cd * np.array([math.cos(math.radians(phi)), math.sin(math.radians(phi))])
        D, turn = self.placed(b, c, mesh_angle(a, b, phi), mid)
        link = None if flip or exact else self.linked(a, b, phi)
        if flip:
            self.shift_all(b.root, np.linalg.inv(F))
        text = f"「{self.name(b.root)}」與「{self.name(a.root)}」咬合：中心距 {cd:g} mm，" + ("翻面並" if flip else "") + (f"轉 {abs(turn):.2g}° 讓齒對上齒槽" if abs(turn) > .01 else "齒已對齊")
        return self.move(b.root, D @ F, turn, text, link)

    # ---------- 行星齒輪 ----------
    def planetary(self):
        """內齒環＋太陽輪＋行星輪。成功時回傳 True"""
        ring = next(g for g in self.gears if g.internal)
        ext = [g for g in self.gears if not g.internal and g.root != ring.root and g.part != "double_gear" and abs(g.m - ring.m) < 1e-6 and mates(g, ring) and g.square]
        poly = [g for g in self.planets.values() if abs(g.m - ring.m) < 1e-6 and mates(g, ring)]
        if not ring.square or len(ext) + len(poly) < 2 or not ext:
            return False
        near = sorted(ext, key=lambda g: np.hypot(*(g.c - ring.c)))
        fit = lambda s, p: ring.z == s.z + 2 * p.z
        sun = next((s for s in near if any(p is not s and fit(s, p) for p in ext + poly)), None)
        if not sun:
            sun = near[0]
            p = next(q for q in poly + ext if q is not sun)
            want = sun.z + 2 * p.z
            if ring.leaf and self.step("ringz", "修正", f"「{self.name(ring.root)}」齒數由 {ring.z} 改成 {want}（太陽輪 {sun.z} + 2 × 行星輪 {p.z}），才能組成行星齒輪", False):
                self.raw_node(ring.leaf)["p"]["z"] = want
                self.touched.add(ring.root)
                self.off.discard("ringz")
                self.eval()
                self.scan()
                return self.planetary_with(sun.root, p.z)
            self.problems.append(f"行星齒輪的齒數不合：內齒環 {ring.z} 齒，應為太陽輪 {sun.z} + 2 × 行星輪 {p.z} = {want} 齒")
            self.speed = {self.driver: (1.0, "1")}
            return True
        return self.planetary_with(sun.root, (ring.z - sun.z) // 2)

    def planetary_with(self, sroot, zp):
        ring = next(g for g in self.gears if g.internal)
        sun = self.of(sroot)[0]
        solo = [g for g in self.gears if not g.internal and g.root not in (sun.root, ring.root) and g.z == zp and abs(g.m - ring.m) < 1e-6]
        poly = [g for g in self.planets.values() if g.z == zp and abs(g.m - ring.m) < 1e-6]
        if not solo and not poly:
            return False
        solo = [] if poly else solo
        cd, S = ring.m * (sun.z + zp) / 2, sun.z + ring.z
        self.driver = sun.root
        car = sun.z / S
        spin_ = car - (1 - car) * sun.z / zp
        self.speed = {sun.root: (1.0, "1")}
        # 第一顆行星輪的方位：已在正確半徑上就沿用，否則擺到最接近的 90 度
        v = (poly or solo)[0].c - ring.c
        base = math.degrees(math.atan2(v[1], v[0])) if np.hypot(*v) > .05 else 0.0
        if abs(np.hypot(*v) - cd) > .02:
            base = round(base / 90) * 90.0
        # 太陽輪：同心，角度要讓行星輪同時咬住內外
        ref = (180 * zp - 180 + base * S - (ring.th + ring.lead) * ring.z) / sun.z
        mid = ring.mid if min(sun.hi, ring.hi) - max(sun.lo, ring.lo) < min(sun.h, ring.h) * .6 else sun.mid
        D, turn = self.placed(sun, ring.c, ref, mid)
        if not self.move(sun.root, D, turn, f"太陽輪「{self.name(sun.root)}」移到內齒環正中央並對齒"):
            return True
        room = lambda n: 2 * cd * math.sin(math.pi / n) > ring.m * (zp + 2) + .3
        if poly:
            g = poly[0]
            n = self.raw_node(g.root)
            k = self.ev.count(n["p"], "count", 3)
            if S % k or sun.z % k:
                self.problems.append(f"「{self.name(g.root)}」無法均分成 {k} 顆：太陽輪齒數 {sun.z} 與內齒環 {ring.z} 都要能被 {k} 整除")
                return True
            v, phi = g.c - ring.c, base
            ok = abs(np.hypot(*v) - cd) < .02 and abs(wrap(mesh_angle(ring, g, phi) - g.th - g.lead, 360 / zp)) * math.pi / 180 * g.m * zp / 2 < .06
            pv = [self.ev.num(n["p"], q, 0) for q in ("cx", "cy", "cz")]
            ok = ok and abs(pv[g.u] - ring.c[0]) < .02 and abs(pv[g.v] - ring.c[1]) < .02
            if not ok:
                if n.get("p", {}).get("axis", "z") != "xyz"[g.ax] or np.abs(assembly.mat(self.ev.vals[g.root].loc) - np.eye(4)).max() > 1e-9:
                    self.problems.append(f"「{self.name(g.root)}」的環形陣列本身有移動或旋轉，請歸零後再試")
                    return True
                if not self.step(f"move:{g.root}", "位置", f"「{self.name(g.root)}」{k} 顆行星輪移到公轉半徑 {cd:g} mm 並對齒"):
                    return True
                c = ring.c + cd * np.array([math.cos(math.radians(phi)), math.sin(math.radians(phi))])
                D, turn = self.placed(g, c, mesh_angle(ring, g, phi), ring.mid)
                self.apply(g.leaf, D)
                for q, w in zip((g.u, g.v), ring.c):
                    n["p"]["c" + "xyz"[q]] = r4(w)
                self.touched.add(g.root)
                self.shift_all(g.root, D)
            items = [g]
            count = k
        else:
            count = len(solo)
            if count == 1:
                n = next((q for q in (3, 4, 2) if S % q == 0 and room(q)), 1)
                if n > 1 and self.step("planets", "補件", f"行星輪由 1 顆補成 {n} 顆，受力才會平均"):
                    src = self.raw_node(solo[0].root)
                    for _ in range(n - 1):
                        q = copy.deepcopy({k: v for k, v in src.items() if k not in ("id", "type", "name", "p", "in", "pos", "rot", "visible")})
                        i = self.new(src["type"], src["name"].split(" ")[0], copy.deepcopy(src["p"]), src.get("pos") or (0, 0, 0), src.get("rot") or (0, 0, 0), src.get("in", ()), **q)
                        if self.ids:
                            self.ids.add(i)
                        solo.append(self.copy_gear(solo[0], i))
                    count = n
            if S % count or count > 1 and not room(count):
                self.problems.append(f"{count} 顆行星輪無法均分：太陽輪 {sun.z} + 內齒環 {ring.z} = {S} 要能被 {count} 整除，且行星輪之間不能碰到")
                return True
            ang = lambda g: math.degrees(math.atan2(*(g.c - ring.c)[::-1])) if np.hypot(*(g.c - ring.c)) > .05 else 0.0
            slots, items = [base + 360 * i / count for i in range(count)], []
            for g in solo:
                phi = min(slots, key=lambda q: abs(wrap(q - ang(g))))
                slots.remove(phi)
                c = ring.c + cd * np.array([math.cos(math.radians(phi)), math.sin(math.radians(phi))])
                D, turn = self.placed(g, c, mesh_angle(ring, g, phi), ring.mid if min(g.hi, ring.hi) - max(g.lo, ring.lo) < min(g.h, ring.h) * .6 else g.mid)
                if g.root in {n["id"] for n in self.doc["nodes"]} and g.root not in self.ev.nodes:
                    self.eval()
                if self.move(g.root, D, turn, f"行星輪「{self.name(g.root)}」移到公轉半徑 {cd:g} mm、{phi % 360:.4g}° 的位置並對齒"):
                    items.append(g)
        self.planet = {"ring": ring, "sun": sun, "items": items, "cd": cd, "car": car, "spin": spin_, "count": count, "poly": bool(poly)}
        for g in items:
            self.pairs += [(sun, g), (ring, g)]
        return True

    def copy_gear(self, g, i):
        self.eval()
        q = Gear(self.ev, i, i if g.leaf == g.root else g.leaf, g.M.copy())
        self.gears.append(q)
        return q

    # ---------- 運動 ----------
    def motions(self):
        self.eval()
        want = {}
        d = (self.of(self.driver) or [None])[0]
        if d is None:
            return
        cur = self.node(self.driver).get("motion") or {}
        k0, e0 = 1.0, "1"
        try:
            if cur.get("kind") == "rotate" and abs(self.ev.num(cur, "ratio", 1)) > 1e-6:
                k0 = self.ev.num(cur, "ratio", 1)  # 沿用原本的主動轉速
        except (ExprError, FeatureError):
            pass
        P = getattr(self, "planet", None)
        for r, (s, e) in self.speed.items():
            want[r] = {"kind": "rotate", "ratio": (s * k0, e if k0 == 1 else None)}
        if P:
            for g in P["items"]:
                want[g.root] = {"kind": "planet", "ratio": (P["car"] * k0, None), "spin": P["spin"] * k0}
        self.want = want
        if len(want) < 2:
            return
        out = {}
        for r, w in want.items():
            g = P["ring"] if P and w["kind"] == "planet" else self.of(r)[0]
            m = {"kind": w["kind"], "axis": "xyz"[g.ax], "cx": 0, "cy": 0, "cz": 0}
            for k, v in zip((g.u, g.v), g.c):
                m["c" + "xyz"[k]] = r4(v)
            n = self.raw_node(r)
            if w["kind"] == "rotate" and self.of(r)[0].leaf == r:  # 位置是算式時，軸心跟著用同一條算式
                for k in (g.u, g.v):
                    e = (n.get("pos") or [0, 0, 0])[k]
                    if not is_num(e or 0):
                        m["c" + "xyz"[k]] = e
            s, e = w["ratio"]
            m["ratio"] = round(s, 8) + 0.0 if e in (None, "1") else e
            if "spin" in w:
                m["spin"] = round(w["spin"], 8)
            if not self.same(n.get("motion"), m):
                out[r] = m
        if not out:
            self.notes.append("運動設定已經正確")
            return
        lines = [f"「{self.name(r)}」{'公轉' if w['kind'] == 'planet' else '主動' if r == self.driver else '轉'} {w['ratio'][0]:.3g} 圈" for r, w in want.items()]
        if self.step("motion", "運動", "設定連動：" + "、".join(lines[:5]) + (f" 等 {len(lines)} 件" if len(lines) > 5 else "") + "（主動每轉一圈，負號為反向）"):
            for r, m in out.items():
                self.raw_node(r)["motion"] = m
                self.touched.add(r)

    def same(self, a, b):
        if not a or a.get("kind") != b["kind"] or (a.get("axis") or "z") != b["axis"]:
            return False
        try:
            f = lambda m, k, d=0: self.ev.num(m, k, d)
            ks = ["c" + k for k in "xyz" if k != b["axis"]]
            return all(abs(f(a, k) - f(b, k)) < .02 for k in ks) and all(abs(f(a, k, 1) - f(b, k, 1)) < 1e-4 for k in ("ratio", "spin") if k in b)
        except (ExprError, FeatureError):
            return False

    # ---------- 補件 ----------
    def faces_on(self, i, g, any_=False):
        """物件 i 與齒輪同軸的外圓柱面直徑（與齒寬有重疊者）；any_ 時孔壁也算、不限高度"""
        out = []
        for f in self.ev.vals[i].shape.faces():
            if f.geom_type.name != "CYLINDER":
                continue
            ax = f.axis_of_rotation
            d, p = np.array([*ax.direction]), np.array([*ax.position])
            b = f.bounding_box()
            pt = np.array([*f.position_at(.5, .5)]) - p
            if not any_ and np.array([*f.normal_at(f.position_at(.5, .5))]) @ (pt - d * (pt @ d)) < 0:
                continue  # 孔壁不是支撐
            if abs(abs(d[g.ax]) - 1) < 1e-4 and np.hypot(p[g.u] - g.c[0], p[g.v] - g.c[1]) < .3 and (any_ or min([*b.max][g.ax], g.hi) - max([*b.min][g.ax], g.lo) > .8):
                out.append(2 * f.radius)
        return out

    def loose(self):
        """畫面上可拿來用的軸與軸承：{id: (種類, d, D, B)}"""
        out = {}
        for n in self.roots():
            i, p = n["id"], n.get("p", {})
            if self.ids and i not in self.ids or i in self.touched and i.startswith("a") and n.get("auto"):
                continue
            q = p.get("part") if n["type"] == "part" else n["type"]
            try:
                if q == "bearing" and p.get("size", "608") in library.BRG:
                    out[i] = ("brg", *library.BRG[p.get("size", "608")])
                elif q == "cbearing":
                    out[i] = ("brg", self.ev.num(p, "d", 12), self.ev.num(p, "D", 28), self.ev.num(p, "w", 8))
                elif q == "shaft":
                    out[i] = ("shaft", self.ev.num(p, "d", 8), 0, self.ev.num(p, "L", 100))
                elif q == "cylinder" and self.ev.num(p, "h", 0) > 1.5 * self.ev.num(p, "d", 1):
                    out[i] = ("shaft", self.ev.num(p, "d", 8), 0, self.ev.num(p, "h", 10))
            except (ExprError, FeatureError):
                continue
        return out

    def choose(self, d, limit, thin):
        """軸徑最接近 d、外徑不超過 limit 的標準軸承：(型號, d, D, B)"""
        c = [(k, *v) for k, v in library.BRG.items() if v[1] <= limit]
        if thin:
            c.sort(key=lambda q: (abs(q[1] - d), q[2]))
        else:
            c.sort(key=lambda q: (abs(q[1] - d), abs(q[2] - 2.75 * q[1])))
        return c[0] if c and abs(c[0][1] - d) <= max(2.5, d * .3) else None

    def hardware(self):
        self.eval()
        P = getattr(self, "planet", None)
        live = [r for r in self.speed]
        if not live or len(getattr(self, "want", {})) < 2 and not any(s["id"] == "mate" for s in self.steps):
            return
        axes = []  # 同一根軸上的齒輪歸在一起
        for r in live:
            for g in self.of(r):
                a = next((q for q in axes if np.hypot(*(q[0].c - g.c)) < .3), None)
                a.append(g) if a else axes.append([g])
        loose, every = self.loose(), [n["id"] for n in self.roots()]
        sup, todo = [], []
        for a in axes + ([P["items"][:1]] if P and P["items"] else []):
            g = a[0]
            others = [i for i in every if i not in {q.root for q in a}]
            hold = [i for i in others if i not in loose and any(max(q.bore, .1) - 1.3 < d <= max(q.bore, .1) + .02 for q in a for d in self.faces_on(i, q))]
            if not hold and g.leaf != g.root and g.root not in self.planets:  # 已與其他形狀合併：看軸承或任何同軸支撐
                hold = [i for i in others if any(abs(d - q.bore) < 1.3 for q in a for d in self.faces_on(i, q))]
            if not hold and any(self.faces_on(i, g) for i in loose):  # 已有同軸的軸或軸承，而且插在別的零件裡
                hold = [i for i in others if i not in loose and self.faces_on(i, g, True)]
            (sup if hold else todo).append(a)
        if sup:
            self.notes.append("已有軸或支撐：" + "、".join(f"「{self.name(a[0].root)}」" for a in sup) + "，不重複補零件")
        if P and P["items"] and any(a[0].root == P["items"][0].root for a in sup) and todo:
            self.notes.append(f"已經有行星架，太陽輪「{self.name(P['sun'].root)}」的軸由你接馬達或手柄，不自動補")
            return
        busy = {i for i in loose for a in sup if self.faces_on(i, a[0])}
        pool = {i: v for i, v in loose.items() if i not in busy}
        bad = [a for a in todo if any(g.internal or g.leaf != g.root and g.root not in self.planets for g in a)]
        for a in bad:
            todo.remove(a)
            self.notes.append(f"「{self.name(a[0].root)}」" + ("是內齒環，需要自己設計支撐座" if a[0].internal else "已和其他形狀合併，請自行確認軸孔與支撐"))
        if not todo:
            return
        psun = P and any(g.root == P["sun"].root for a in todo for g in a)
        pcar = P and any(g.root == P["items"][0].root for a in todo for g in a)
        plan = [self.design(a, pool, axes, bool(P and a[0].root == P["sun"].root)) for a in todo if not (P and a[0].root in {g.root for g in P["items"]})]
        n_brg = sum(q["n"] for q in plan if q["brg"])
        kinds = lambda k: "、".join(f"{t} ×{c}" for t, c in {t: sum(q["n"] for q in plan if q["brg"] and q["brg"][0] == t) for t in {q["brg"][0] for q in plan if q["brg"]}}.items())
        planet_brg = None
        if pcar:
            g = P["items"][0]
            lim = min(g.m * (g.z - 2.5) - 2 * max(1.6, g.m * .6), g.m * g.z - 2.6 * g.m - .2)
            planet_brg = next((q for q in (self.choose(g.bore or 5, lim, False), self.choose(5, lim, False), self.choose(3, lim, False)) if q and q[3] <= g.h + .01), None)
        car_brg = plan and psun and pcar
        text = kinds(0)
        if planet_brg:
            text += ("、" if text else "") + f"{planet_brg[0]} ×{P['count']}（行星輪）"
        if car_brg and plan[0]["brg"]:
            text += f"、{plan[0]['brg'][0]} ×1（行星架）"
        reuse = sum(1 for q in plan for i in q["use"])
        use_b = bool(text) and self.step("bearing", "補件", f"軸承：{text}，外購件" + (f"（沿用畫面上的 {reuse} 顆）" if reuse else ""))
        use_s = bool(plan) and self.step("shaft", "補件", "軸：" + "、".join(f"直徑 {t:g} mm ×{sum(q['d'] == t for q in plan)}" for t in dict.fromkeys(q["d"] for q in plan)) + "，外購件" + ("（沿用畫面上的軸）" if any(q["rod"] for q in plan) else ""))
        use_k = bool(plan) and self.step("keep", "補件", "防脫：軸承與齒輪間加間隔套筒，軸端加固定環", True)
        use_c = bool(pcar) and self.step("carrier", "補件", f"行星架：帶 {P['count']} 支銷的圓盤，把行星輪連在一起")
        use_o = bool(plan) and not sup and self.step("base", "補件", "底座：含軸孔或軸承座的底板")
        if not plan and not use_c:
            return
        if use_s and not use_b:
            self.notes.append("不使用軸承時改為滑動配合，適合低速展示")
        gap = .6 if P else 1.5
        ax = todo[0][0].ax
        low = min([g.span[0] for q in plan for g in q["g"]] + [q["bz"][0] for q in plan if q["mode"] == "A" and q["brg"] and use_b] + ([P["ring"].lo, *(g.lo for g in P["items"])] if P else []))
        bt = low - gap
        if P and pcar:
            self.carrier(P, plan[0] if psun and plan else None, planet_brg if use_b else None, use_b, use_c)
        T = max([8.0] + [2 * q["brg"][3] + 3 for q in plan if q["mode"] == "B" and q["brg"] and use_b])
        tools = []
        for q in plan:
            k, use = len(self.doc["nodes"]), [*q["use"], q["rod"]]
            self.stack(q, bt, T, use_b, use_s, use_k, tools)
            made = [n["id"] for n in self.doc["nodes"][k:]] + [i for i in use if i in self.touched] + [g.root for g in q["g"][1:]]
            self.links += [("link", q["g"][0].root, i) for i in made]
        if use_o:
            self.base(plan, tools, ax, bt, T, P)
        if any(q["mode"] == "B" for q in plan) and use_s:
            self.notes.append("軸跟齒輪一起轉的部分是緊配合，建議點膠或加止付螺絲，避免打滑")
        if use_k:
            self.notes.append("固定環靠側邊的小螺絲鎖緊，不用在軸上開槽")

    def design(self, a, pool, axes, sun):
        """決定一根軸的做法。A：軸承在齒輪裡、軸固定；B：齒輪固定在軸上，軸承在底座"""
        g = a[0]
        far = min([float(np.hypot(*(q[0].c - g.c))) for q in axes if q is not a] or [1e9])
        dist = lambda i: float(np.linalg.norm(assembly.mat(self.ev.vals[i].loc)[:3, 3][[g.u, g.v]] - g.c))
        rod = min((i for i, v in pool.items() if v[0] == "shaft"), key=dist, default=None)
        want = pool[rod][1] if rod else g.bore or max(3, min(10, g.m * g.z * .25))
        lim = min(g.m * (g.z - 2.5) - 2 * max(2, g.m * .8), g.m * g.z - 2.6 * g.m - .2)
        inside = len(a) == 1 and not g.hub and not sun and g.leaf == g.root and g.part != "double_gear"
        own = sorted((i for i, v in pool.items() if v[0] == "brg" and (not rod or abs(v[1] - want) < .3)), key=dist)
        brg, mode, use = None, "B", []
        if inside:
            brg = next((("", *pool[i][1:]) for i in own if pool[i][2] <= lim), None) or self.choose(want, lim, False)
            if brg and brg[3] <= g.h + 4 and brg[2] > g.bore - 4:
                mode = "A"
            else:
                brg = None
        if not brg:
            side = min(2 * (far - 2) - 4, 200) if far < 1e8 else 200  # 相鄰軸承座之間要留肉
            brg = next((("", *pool[i][1:]) for i in own if pool[i][2] <= side), None) or self.choose(want, min(side, far * .85), True)
        if brg and not brg[0]:
            brg = (next((k for k, v in library.BRG.items() if v == tuple(brg[1:])), f"{brg[1]:g}×{brg[2]:g}×{brg[3]:g}"), *brg[1:])
        d = brg[1] if brg else (round(want * 2) / 2 if not rod else want)
        n = (2 if mode == "B" or g.h >= 2 * brg[3] + 2 else 1) if brg else 0
        if brg:
            use = [i for i in own if tuple(pool[i][1:]) == tuple(brg[1:])][:n]
            for i in use:
                pool.pop(i)
        if rod:
            pool.pop(rod) if abs(pool[rod][1] - d) < .3 else None
            rod = rod if rod not in pool else None
        lo, hi = min(q.span[0] for q in a), max(q.span[1] for q in a)
        bz = []
        if mode == "A":
            B = brg[3]
            bz = [lo, hi - B] if n == 2 else [g.mid - B / 2]
        return {"g": a, "brg": brg, "mode": mode, "d": d, "n": n, "use": use, "rod": rod, "bz": bz, "lo": lo, "hi": hi, "w": g.ax}

    def at(self, g, w):
        p = [0, 0, 0]
        p[g.u], p[g.v], p[g.ax] = g.c[0], g.c[1], w
        return p

    def put(self, i, pos, ax, **p):
        """沿用畫面上原有的零件：移到定位"""
        n = self.raw_node(i)
        n["pos"], n["rot"] = [r4(v) for v in pos], list(ROT[ax])
        n["p"].update({k: r4(v) for k, v in p.items()})
        self.touched.add(i)
        return i

    def bearing(self, b, g, w, use):
        pos = self.at(g, w)
        if use:
            return self.put(use.pop(0), pos, g.ax)
        p = {"part": "bearing", "size": b[0], "seal": "鐵蓋 ZZ"} if b[0] in library.BRG else {"part": "cbearing", "d": b[1], "D": b[2], "w": b[3]}
        return self.new("part", f"{b[0]} 軸承", p, pos, ROT[g.ax], material="steel", make="buy")

    def spacer(self, g, d, do, w0, w1, name="間隔套筒", **k):
        if w1 - w0 > .05:
            return self.new("part", name, {"part": "spacer", "do": r4(do), "di": r4(d + .2), "h": r4(w1 - w0)}, self.at(g, w0), ROT[g.ax], color=STEEL, make="print", **k)

    def stack(self, q, bt, T, use_b, use_s, use_k, tools):
        g, d, b, ax = q["g"][0], q["d"], q["brg"] if use_b else None, q["w"]
        race = d + (b[2] - b[1]) / 2 * .56 if b else d + 4  # 只碰到軸承內環
        mv = self.raw_node(g.root).get("motion")
        turn = {"motion": copy.deepcopy(mv)} if mv and q["mode"] == "B" else {}
        use, top = list(q["use"]), q["hi"]
        if q["mode"] == "A":
            self.raw_node(g.leaf)["p"]["bore"] = r4(b[2] + SEAT if b else d + SLIDE)
            self.touched.add(g.root)
            for w in q["bz"] if b else []:
                self.bearing(b, g, w, use)
            foot, bot = bt - (T - 2), q["bz"][0] if b else q["lo"]
            tools.append((g, d + PRESS, foot, bt + 1))
            if use_k:
                self.spacer(g, d, race, bt, bot)
                if b and len(q["bz"]) == 2:
                    self.spacer(g, d, race, q["bz"][0] + b[3], q["bz"][1])
                last = q["bz"][-1] + b[3] if b else top
                cap = max(top + .6, last)
                b and self.spacer(g, d, race, last, cap)
            else:
                cap = top + .6
        else:
            for a in q["g"]:
                p = self.raw_node(a.leaf)["p"]
                if not d - 1e-6 <= a.bore <= d + SLIDE + 1e-6:
                    p["bore"] = r4(d + PRESS)
                    self.touched.add(a.root)
            if b:
                foot = bt - 2 * b[3]
                self.bearing(b, g, foot, use)
                self.bearing(b, g, bt - b[3], use)
                tools += [(g, b[2] + SEAT, foot, bt + 1), (g, race + 2, bt - T - 1, foot + .5)]
            else:
                foot = bt - (T - 2)
                tools.append((g, d + SLIDE, foot, bt + 1))
            use_k and self.spacer(g, d, race, bt, q["lo"], **turn)
            cap = q.get("cap", top) + (.3 if q.get("cap") else .6)
        if use_s:
            L = cap + (6 if use_k else 1) - foot
            if q["rod"]:
                key = "L" if self.raw_node(q["rod"])["type"] == "part" else "h"
                self.put(q["rod"], self.at(g, foot), ax, **{key: L})
                n = self.raw_node(q["rod"])
                n.pop("motion", None)
                n.update(turn)
            else:
                self.new("part", f"{d:g} mm 軸", {"part": "shaft", "d": r4(d), "L": r4(L), "c": .5}, self.at(g, foot), ROT[ax], material="steel", make="buy", **turn)
            if use_k:
                if "shaft_collar" in library.PARTS:
                    self.new("part", "固定環", {"part": "shaft_collar", "bore": r4(d), "od": r4(max(d + 7, 11)), "w": 5}, self.at(g, cap), ROT[ax], color=DARK, **turn)
                else:
                    self.new("part", "固定環", {"part": "spacer", "do": r4(d + 7), "di": r4(d), "h": 5}, self.at(g, cap), ROT[ax], color=DARK, **turn)
        q["foot"] = foot

    def carrier(self, P, q, b, use_b, use_c):
        """行星架在上方，銷往下穿過行星輪；中心以軸承套在太陽軸上"""
        ring, sun, g0 = P["ring"], P["sun"], P["items"][0]
        ax = ring.ax
        wc = max([ring.hi, sun.span[1], *(g.span[1] for g in P["items"])]) + .8
        pin = b[1] - .1 if b else max(2, g0.bore - .4) if g0.bore else 4
        spots = []
        for g in P["items"]:
            p = self.raw_node(g.leaf)["p"]
            p["bore"] = r4(b[2] + SEAT if b else pin + .4)
            self.touched.add(g.root)
            for k in range(P["count"] if P["poly"] else 1):
                t = math.radians(360 * k / P["count"]) if P["poly"] else 0
                v = g.c - ring.c
                spots.append((g, ring.c + np.array([v[0] * math.cos(t) - v[1] * math.sin(t), v[0] * math.sin(t) + v[1] * math.cos(t)])))
        have = self.raw_node(sun.root).get("motion")
        turn = {"kind": "rotate", "axis": "xyz"[ax], "cx": 0, "cy": 0, "cz": 0}
        turn |= {"c" + "xyz"[k]: r4(v) for k, v in zip((ring.u, ring.v), ring.c)}
        ratio = self.want[g0.root]["ratio"][0]

        def spot(c, w):
            p = [0, 0, 0]
            p[ring.u], p[ring.v], p[ax] = c[0], c[1], w
            return p
        if b:
            for g, c in spots:
                m = {"motion": {**turn, "ratio": round(ratio, 8)}} if have else {}
                self.new("part", f"{b[0]} 軸承", {"part": "bearing", "size": b[0], "seal": "鐵蓋 ZZ"}, spot(c, g.mid - b[3] / 2), ROT[ax], material="steel", make="buy", **m)
        if not use_c:
            return
        cb = q["brg"] if q and use_b else None
        t, hole = (cb[3], cb[2] + SEAT) if cb else (6.0, (q["d"] if q else sun.bore) + SLIDE)
        disc = self.new("cylinder", "行星架盤", {"d": r4(2 * P["cd"] + pin + 12), "h": r4(t), "angle": 360}, spot(ring.c, wc), ROT[ax])
        pins = [self.new("cylinder", "行星銷", {"d": r4(pin), "h": r4(wc + .5 - g.lo), "angle": 360}, spot(c, g.lo), ROT[ax]) for g, c in spots]
        ins = [self.new("fuse", "行星架毛胚", {}, ins=[disc, *pins]), self.new("cylinder", "行星架中心孔", {"d": r4(hole), "h": r4(t + 2), "angle": 360}, spot(ring.c, wc - 1), ROT[ax])]
        self.new("cut", "行星架", {}, ins=ins, color="#e8b93a", material="pla", **({"motion": {**turn, "ratio": round(ratio, 8)}} if have else {}))
        if q:
            q["cap"] = wc + t
            m = {"motion": copy.deepcopy(have)} if have else {}
            if cb:
                self.new("part", f"{cb[0]} 軸承", {"part": "bearing", "size": cb[0], "seal": "鐵蓋 ZZ"} if cb[0] in library.BRG else {"part": "cbearing", "d": cb[1], "D": cb[2], "w": cb[3]},
                         spot(ring.c, wc), ROT[ax], material="steel", make="buy")
                self.spacer(sun, q["d"], q["d"] + (cb[2] - cb[1]) / 2 * .56, sun.span[1], wc, **m)

    def base(self, plan, tools, ax, bt, T, P):
        """底板；畫面上已有夠大的方塊就沿用"""
        g = plan[0]["g"][0]
        pts = [(q["g"][0].c, max([t[1] for t in tools if t[0] is q["g"][0]] or [q["d"]]) / 2 + 5, max(x.od for x in q["g"]) * .3) for q in plan]
        if P:
            pts.append((P["ring"].c, P["ring"].od / 2 + 6, 0))
        lo = np.min([c - max(a, b) for c, a, b in pts], axis=0)
        hi = np.max([c + max(a, b) for c, a, b in pts], axis=0)
        F = loc_mat((0, 0, 0), ROT[ax])[:3, :3]
        size, mid = np.zeros(3), np.zeros(3)
        size[g.u], size[g.v], size[ax] = *(hi - lo), T
        mid[g.u], mid[g.v], mid[ax] = *((hi + lo) / 2), bt - T
        L = np.abs(F.T @ size)
        old = None
        if ax == 2:
            for n in self.roots():
                if n["type"] != "box" or self.ids and n["id"] not in self.ids or any(float(evaluate(v or 0, self.ev.env)) for v in n.get("rot") or (0, 0, 0)):
                    continue
                b = self.ev.vals[n["id"]].shape.bounding_box()
                if all([*b.min][k] <= q["g"][0].c[k] <= [*b.max][k] for q in plan for k in (0, 1)) and b.size.Z < .6 * min(b.size.X, b.size.Y):
                    old = n["id"]
                    break
        if old:
            n, b = self.raw_node(old), self.ev.vals[old].shape.bounding_box()
            a0, a1 = np.minimum(lo, [b.min.X, b.min.Y]), np.maximum(hi, [b.max.X, b.max.Y])
            n["p"].update({"h": r4(T)} | ({"l": r4(a1[0] - a0[0]), "w": r4(a1[1] - a0[1])} if (a0 < [b.min.X - .01, b.min.Y - .01]).any() or (a1 > [b.max.X + .01, b.max.Y + .01]).any() else {}))
            if "l" in n["p"] and ((a1 - a0) - [b.size.X, b.size.Y] > .01).any():
                n["pos"] = [r4((a0[0] + a1[0]) / 2), r4((a0[1] + a1[1]) / 2), 0]
            n["pos"] = [*n["pos"][:2], r4(bt - T)]
            body = old
            keep = {k: n[k] for k in ("color", "material", "layer") if n.get(k)}
            self.touched.add(old)
            self.notes.append(f"底座沿用「{self.name(old)}」，調整厚度與高度後挖孔")
        else:
            body = self.new("box", "底板", {"l": r4(L[0]), "w": r4(L[1]), "h": r4(T)}, mid, ROT[ax])
            body = self.new("fillet", "底板圓角", {"r": 4, "edges": "vertical"}, ins=[body]) if ax == 2 else body
            keep = {"color": BASE, "material": "pla"}
        if P:
            r = P["ring"]
            c = np.zeros(3)
            c[r.u], c[r.v], c[ax] = r.c[0], r.c[1], bt - 1
            inner = r.m * (r.z + 2.5) + 1
            seat = self.new("tube", "內齒環承台", {"do": r4(r.od + 6), "di": r4(inner), "h": r4(r.lo - bt + 1)}, c, ROT[ax])
            rim = self.new("tube", "內齒環定位圈", {"do": r4(r.od + 6), "di": r4(r.od + .4), "h": r4(r.lo - bt + 4)}, c, ROT[ax])
            body = self.new("fuse", "底座毛胚", {}, ins=[body, seat, rim])
            self.notes.append("內齒環放進底座的定位圈後要點膠固定，運轉時才不會跟著轉")
        cuts = [self.new("cylinder", "底座孔", {"d": r4(d), "h": r4(w1 - w0), "angle": 360}, self.at(q, w0), ROT[ax]) for q, d, w0, w1 in tools]
        self.new("cut", "底座", {}, ins=[body, *cuts], **keep)
        self.holes = [(q.root, i) for (q, *_), i in zip(tools, cuts)]

    # ---------- 模擬運轉 ----------
    def outline(self, g):
        """齒形輪廓（局部座標的點）；內齒環為齒槽輪廓"""
        n = 9
        f = library.gear_face(g.m, g.z, add=1.25, ded=1.0, back=-(g.back or 0)) if g.internal else library.gear_face(g.m, g.z, g.pa, back=.2 if g.back is None else g.back)
        segs = [np.array([[v.X, v.Y] for v in (e.position_at(i / n) for i in range(n + 1))]) for e in f.outer_wire().edges()]
        pts = [segs.pop(0)]
        while segs:  # 依端點首尾相接
            ends = np.array([(q[0], q[-1]) for q in segs]) - pts[-1][-1]
            k, r = divmod(int(np.argmin((ends ** 2).sum(2))), 2)
            q = segs.pop(k)
            pts.append(q[::-1] if r else q)
        return np.vstack([q[:-1] for q in pts])

    def teeth(self, mo):
        """只用齒形輪廓檢查咬合：主動件轉過一個齒距的過程中，齒有沒有插進對方。回傳 {(名稱, 名稱): 深度}"""
        out, shape = {}, {}
        for a, b in self.pairs:
            za = a.z if a.root in mo and not a.internal else b.z
            worst = 0
            for t in [i / 12 / za for i in range(13)] if mo else [0]:
                if self.job != JOB[0]:
                    return out
                W = []
                for g in (a, b):
                    if id(g) not in shape:
                        shape[id(g)] = self.outline(g)
                    M = motion.pose(mo[g.root], 0, t) @ g.M if g.root in mo else g.M
                    k = math.radians(g.sgn * g.lead)
                    p = shape[id(g)] @ np.array([[math.cos(k), math.sin(k)], [-math.sin(k), math.cos(k)]])
                    P = p @ M[:3, :2].T + M[:3, 3]
                    W.append(P[:, [g.u, g.v]])
                for (x, gx), (y, gy) in (((W[0], a), (W[1], b)), ((W[1], b), (W[0], a))):
                    lo, hi = y.min(0), y.max(0)
                    q = x[((x > lo) & (x < hi)).all(1)] if not gy.internal else x
                    if not len(q):
                        continue
                    e0, e1 = y, np.roll(y, -1, 0)
                    d = e1 - e0
                    up = (e0[:, 1] > q[:, None, 1]) != (e1[:, 1] > q[:, None, 1])
                    with np.errstate(divide="ignore", invalid="ignore"):
                        xs = e0[:, 0] + (q[:, None, 1] - e0[:, 1]) / d[:, 1] * d[:, 0]
                    inside = (up & (q[:, None, 0] < xs)).sum(1) % 2 == 1
                    if gx.internal:
                        # 齒槽輪廓落在小齒輪內，代表小齒輪的齒插進內齒
                        bad = inside
                    else:
                        bad = ~inside if gy.internal else inside
                    if bad.any():
                        w = q[bad][:, None] - e0
                        s = np.clip((w * d).sum(2) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
                        worst = max(worst, float(np.sqrt(((w - s[..., None] * d) ** 2).sum(2)).min(1).max()))
            if worst > .02:
                out[tuple(sorted((self.name(a.root), self.name(b.root))))] = round(worst, 2)
        return out

    def check(self, limit=30):
        """齒形逐步轉過一個齒距，其他零件在幾個角度檢查互相穿透；只看這次動到的零件"""
        from .ai_claude import _loc
        ev, t0 = self.ev, time.monotonic()
        if any(i in ev.errors for i in self.touched):
            return {"ok": False, "done": True, "moving": False, "hits": []}
        if self.job != JOB[0]:  # 規劃期間選項又改了，這次的模擬已經沒人要看
            return {"ok": True, "done": False, "moving": False, "hits": []}
        mo, _, _ = motion.collect(ev)
        PROGRESS.update(step="檢查干涉", name="模擬齒輪咬合", i=0, n=4)
        hits = {k: f"齒插入 {v:g} mm" for k, v in self.teeth(mo).items()}
        items = [(n["id"], k, leaf, h, s, loc) for n in self.roots() for k, (leaf, (h, s, loc, _, _)) in enumerate(zip(assembly.leaves(ev, n["id"]), ev.parts(n["id"])))]
        std = {i for i in {q[2] for q in items} if assembly.info(ev, i)["std"]}
        bb, sizes, size = {}, {}, lambda q: sizes[q[3]] if q[3] in sizes else sizes.setdefault(q[3], q[4].volume)
        mesh, vols, done = {frozenset((a.root, b.root)) for a, b in self.pairs}, {}, True
        for n, t in enumerate((0, .17, .41) if mo else (0,)):
            PROGRESS.update(step="檢查干涉", name=f"模擬運轉 {n + 1}/3", i=n + 1, n=4)
            sh = [s.moved(_loc(motion.pose(mo[i], k, t)) * loc if i in mo and t else loc) for i, k, _, _, s, loc in items]
            for x, q in enumerate(items):
                if not t or q[0] in mo:  # 不動的零件沿用第一次的範圍
                    b = sh[x].bounding_box()
                    bb[x] = np.array([*b.min]), np.array([*b.max])
            for x in range(len(items)):
                for y in range(x):
                    a, b = items[x][0], items[y][0]
                    pair = frozenset((a, b))
                    if a == b or not (a in self.touched or b in self.touched or pair in mesh) or (np.minimum(bb[x][1], bb[y][1]) - np.maximum(bb[x][0], bb[y][0]) < .02).any():
                        continue
                    if t and (a not in mo and b not in mo or pair in mesh):
                        continue
                    rel = np.linalg.inv(assembly.mat(sh[x].location)) @ assembly.mat(sh[y].location)
                    key = (items[x][3], items[y][3], rel.round(4).tobytes())
                    v = _VOL.hit(key)
                    if v is None:
                        if time.monotonic() - t0 > limit or JOB[0] != self.job:
                            done = False
                            continue
                        r = sh[x].intersect(sh[y]) or []
                        v = sum(q.volume for q in r) if isinstance(r, (list, tuple)) else r.volume
                        _VOL.put(key, v)
                    if v > 1e-6 and v > (.1 * min(size(items[x]), size(items[y])) if {items[x][2], items[y][2]} & std else .5):
                        k = tuple(sorted((self.name(a), self.name(b))))
                        vols[k] = max(vols.get(k, 0), round(v, 1))
        hits |= {k: f"重疊 {v:g} mm³" for k, v in vols.items() if k not in hits}
        return {"ok": not hits, "done": done, "moving": bool(mo), "hits": [{"a": a, "b": b, "v": v} for (a, b), v in hits.items()]}


def plan(doc, ids=None, opts=None, job=None):
    return Planner(doc, ids, opts or {}, job).run()


# ---------- 拖曳吸附 ----------
_FEAT = LRU(300)


def features(h, shape):
    """局部座標的圓柱（軸、半徑、內外、範圍）與平面"""
    f = _FEAT.hit(h)
    if f is None:
        cyl, flat = {}, []
        for i, q in enumerate(shape.faces()):
            k = q.geom_type.name
            if k == "CYLINDER":
                ax = q.axis_of_rotation
                d, p = np.array([*ax.direction]), np.array([*ax.position])
                x = np.array([*q.position_at(.5, .5)]) - p
                out = bool(np.array([*q.normal_at(q.position_at(.5, .5))]) @ (x - d * (x @ d)) > 0)
                w = [(np.array([*v]) - p) @ d for v in q.vertices()] or [0]
                foot = p - d * (p @ d)
                sg = 1 if d[np.argmax(np.abs(d))] > 0 else -1
                key = (*foot.round(2), *(d * sg).round(3), round(q.radius, 3), out)
                lo, hi = min(w), max(w)
                a, b = (p + d * lo, p + d * hi)
                if key in cyl:
                    c = cyl[key]
                    ws = [(v - c["p"]) @ c["d"] for v in (a, b, c["a"], c["b"])]
                    c["a"], c["b"] = c["p"] + c["d"] * min(ws), c["p"] + c["d"] * max(ws)
                    c["area"] += q.area
                else:
                    cyl[key] = {"p": p, "d": d, "r": q.radius, "out": out, "a": a, "b": b, "i": i, "area": q.area}
            elif k == "PLANE" and q.area > 4:
                b = q.bounding_box()
                flat.append({"i": i, "n": np.array([*q.normal_at()]), "c": np.array([*q.center()]), "area": q.area, "lo": np.array([*b.min]), "hi": np.array([*b.max])})
        flat.sort(key=lambda q: -q["area"])
        _FEAT.put(h, f := (sorted(cyl.values(), key=lambda q: -np.linalg.norm(q["b"] - q["a"]) * q["r"])[:40], flat[:40]))
    return f


def _world(f, M):
    R, t = M[:3, :3], M[:3, 3]
    cyl = [{**c, "p": R @ c["p"] + t, "d": R @ c["d"], "a": R @ c["a"] + t, "b": R @ c["b"] + t} for c in f[0]]
    flat = []
    for q in f[1]:
        P = np.array([[x, y, z] for x in (q["lo"][0], q["hi"][0]) for y in (q["lo"][1], q["hi"][1]) for z in (q["lo"][2], q["hi"][2])]) @ R.T + t
        flat.append({**q, "n": R @ q["n"], "c": R @ q["c"] + t, "lo": P.min(0), "hi": P.max(0)})
    return cyl, flat


def _size(h, shape):
    """形狀的外框八個角與體積；依形狀雜湊快取，拖曳途中會反覆用到"""
    if (q := _VOL.hit(("size", h))) is None:
        b = shape.bounding_box()
        lo, hi = [*b.min], [*b.max]
        _VOL.put(("size", h), q := (np.array([[(lo, hi)[k >> j & 1][j] for j in range(3)] for k in range(8)]), shape.volume))
    return q


def _span(h, shape, M):
    """放在世界位置 M 時的外框 [最小, 最大]"""
    q = _size(h, shape)[0] @ M[:3, :3].T + M[:3, 3]
    return q.min(0), q.max(0)


def snap(doc, nid, M, r=3.0, skip=(), only=None):
    """把頂層物件 nid 放在世界位置 M（4x4）時，最近的吸附位置：齒輪咬合、軸孔同心、平面貼平。
    回傳 {m, text, with, motion?}；附近沒有可吸附的就回傳 {m: None}。only 指定只和某一件咬合。"""
    P = Planner(doc, [], {})
    ev, skip = P.ev, {nid, *skip}
    if nid not in ev.vals or nid in ev.errors:
        return {"m": None}
    P.scan()
    old, r = assembly.mat(ev.vals[nid].loc), min(max(float(r), .2), 15)
    D0 = M @ np.linalg.inv(old)
    P.shift_all(nid, D0)
    T, best, warn = np.eye(4), None, None
    for b in P.of(nid):
        for a in P.gears:
            if a.root in skip or only and a.root != only or not (a.square and b.square) or a.ax != b.ax:
                continue
            v = b.c - a.c
            d, cd, dm = float(np.hypot(*v)), center(a, b), abs(a.mid - b.mid)
            if dm > (a.h + b.h) / 2 + r or cd < 1:
                continue
            if abs(a.m - b.m) > 1e-6 or not mates(a, b) or a.beta and abs(a.beta + b.beta) > 1e-6:
                if not a.internal and not b.internal and abs(d - (a.m * a.z + b.m * b.z) / 2) < r:
                    warn = f"與「{P.name(a.root)}」無法咬合：" + (f"模數不同（{b.m:g} 與 {a.m:g}）" if abs(a.m - b.m) > 1e-6 else "齒形或螺旋方向不相配")
                continue
            if (a.internal or b.internal) and abs(a.z - b.z) < 8:
                continue
            if (abs(d - cd) < r or only) and (best is None or abs(d - cd) < best[0]):
                best = (abs(d - cd), a, b, d, cd)
    if best:
        _, a, b, d, cd = best
        v = b.c - a.c
        phi = math.degrees(math.atan2(v[1], v[0])) if d > .05 else 0.0
        q = round(phi / 90) * 90.0
        if not only and abs(wrap(phi - q)) * math.pi / 180 * cd < r * .5:
            phi = q
        F = np.eye(4)
        if a.herr and a.sgn == b.sgn:
            F = P.flip(b)
            b.refresh(F @ b.M)
        c = a.c + cd * np.array([math.cos(math.radians(phi)), math.sin(math.radians(phi))])
        D, _ = P.placed(b, c, mesh_angle(a, b, phi), a.mid if abs(a.mid - b.mid) < r or a.herr else b.mid)
        T = D @ F
        out = {"text": f"與「{P.name(a.root)}」咬合，中心距 {cd:g} mm", "with": a.root, "kind": "mesh", "center": a.M[:3, 3].tolist(), "axis": a.ax}
        m = P.node(a.root).get("motion") or {}
        if m.get("kind") == "rotate":
            k = P.ev.num(m, "ratio", 1) * a.z / b.z * (1 if a.internal or b.internal else -1)
            out["motion"] = {"kind": "rotate", "axis": "xyz"[b.ax], "cx": 0, "cy": 0, "cz": 0, "ratio": round(k, 8)} | {"c" + "xyz"[i]: r4(w) for i, w in zip((b.u, b.v), c)}
        return {"m": (T @ M).T.ravel().tolist(), **out}
    if only:
        return {"m": None, "warn": warn}
    mine = _world(features(ev.vals[nid].hash, ev.vals[nid].local), M)
    lo, hi = np.min([q["lo"] for q in mine[1]] or [[-1e9] * 3], axis=0) - r, np.max([q["hi"] for q in mine[1]] or [[1e9] * 3], axis=0) + r
    rest = []
    for n in P.roots():
        if n["id"] in skip or n["type"] == "sketch":
            continue
        v = ev.vals[n["id"]]
        b = _span(v.hash, v.local, assembly.mat(v.loc))
        if (b[1] < lo).any() or (b[0] > hi).any():
            continue
        rest.append((n["id"], _world(features(v.hash, v.local), assembly.mat(v.loc))))
    from .ai_claude import _loc
    me, screw = ev.vals[nid], {"螺絲", "螺帽"}
    cat = lambda i: library.PARTS.get((P.node(i).get("p") or {}).get("part"), {}).get("cat") if P.node(i)["type"] == "part" else None

    def through(T, fit):
        """放在這裡會不會插進別的零件（沒有孔可以容納）"""
        a = me.local.moved(_loc(T @ M))
        b0 = _span(me.hash, me.local, T @ M)
        for i, _ in rest:
            v = ev.vals[i]
            b = _span(v.hash, v.local, assembly.mat(v.loc))
            if (np.minimum(b0[1], b[1]) - np.maximum(b0[0], b[0])).min() < .02:
                continue
            key = (me.hash, v.hash, (np.linalg.inv(T @ M) @ assembly.mat(v.loc)).round(4).tobytes())
            if (q := _VOL.hit(key)) is None:
                x = a.intersect(v.shape) or []
                _VOL.put(key, q := sum(t.volume for t in x) if isinstance(x, (list, tuple)) else x.volume)
            least = min(_size(me.hash, me.local)[1], _size(v.hash, v.local)[1])
            if q > (max(.5, (.2 if {cat(nid), cat(i)} & screw else .03) * least) if i == fit else .5):  # 真的有孔時，容許螺紋與緊配合的少量重疊
                return True
        return False
    axes = []
    for i, (cs, _) in rest:
        for c in cs:
            for m in mine[0]:
                if abs(m["d"] @ c["d"]) < .9998:
                    continue
                w = c["p"] - m["p"]
                w = w - c["d"] * (w @ c["d"])
                gap = float(np.linalg.norm(w))
                if gap > r:
                    continue
                hole, rod = (m, c) if c["out"] and not m["out"] else (c, m)
                fit = m["out"] != c["out"] and -.02 <= hole["r"] - rod["r"] <= .8
                axes.append((gap if fit else gap * 3 + r * .5, len(axes), c["d"], w, i, fit, not c["out"]))

    def planes(T0, axis):
        """可以貼平的面，依距離排序；同軸時只沿軸向，先找面對面貼合，再找端面切齊"""
        out = []
        for flush in ((1, -1) if axis is not None else (1,)):
            for i, (_, fs) in rest:
                for f in fs:
                    if axis is not None and abs(abs(f["n"] @ axis) - 1) > 1e-3:
                        continue
                    k = int(np.argmax(np.abs(f["n"])))
                    for m in mine[1]:
                        if f["n"] @ m["n"] * flush > -.9998:
                            continue
                        s = float((f["c"] - m["c"] - T0[:3, 3]) @ f["n"])
                        over = np.delete(np.minimum(f["hi"], m["hi"] + T0[:3, 3]) - np.maximum(f["lo"], m["lo"] + T0[:3, 3]), k)
                        if abs(s) < r and ((over > .2).all() or flush < 0):
                            out.append((flush < 0, round(abs(s), 3), len(out), f["n"] * s, i, f, m, k))
        seen, few = set(), []
        for q in sorted(out, key=lambda q: q[:3]):  # 位移相同的只試一次
            if (key := tuple(q[3].round(2))) not in seen:
                seen.add(key)
                few.append(q)
        return few[:6]
    seen, tries = set(), []
    for q in sorted(axes, key=lambda q: q[:2]):
        if (key := tuple(q[3].round(2))) not in seen and len(tries) < 3:
            seen.add(key)
            tries.append(q)
    for q in [*tries, None]:
        T0, axis, text, who, kind, host = np.eye(4), None, [], None, None, None
        if q:
            _, _, axis, w, who, fit, hole = q
            T0[:3, 3], kind, host = w, "coax", who if fit else None
            text = [f"{'套入' if fit else '對齊'}「{P.name(who)}」的{'軸孔' if fit and hole else '軸心'}"]
        for face in [*planes(T0, axis), None]:
            if not face and not q:
                break
            T, say, w2 = T0.copy(), list(text), who
            if face:
                flush, _, _, v, i, f, m, k = face
                T[:3, 3] += v
                say.append(f"與「{P.name(i)}」端面切齊" if flush else f"貼平「{P.name(i)}」")
                w2 = who or i
                if axis is None:  # 接近置中時順便置中
                    C = T.copy()
                    more = []
                    for j in range(3):
                        e = (f["lo"][j] + f["hi"][j] - m["lo"][j] - m["hi"][j]) / 2 - T[j, 3]
                        if j != k and abs(abs(f["n"][k]) - 1) < 1e-6 and abs(e) < r * .6:
                            C[j, 3] += e
                            more.append(f"{'XYZ'[j]} 向置中")
                    if more and not through(C, host):
                        return {"m": (C @ M).T.ravel().tolist(), "text": "，".join(say + more), "with": w2, "kind": "face", "warn": warn}
            if not through(T, host):
                return {"m": (T @ M).T.ravel().tolist(), "text": "，".join(say), "with": w2, "kind": kind or "face", "warn": warn}
    return {"m": None, "warn": warn}
