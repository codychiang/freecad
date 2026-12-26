"""產生 examples/ 101 號以後的範例目錄。用法：make_catalog.py [編號、101~199 或類別…] [--shard k n]"""
import importlib, re, sys, traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalog  # noqa: E402

for f in sorted((Path(__file__).parent / "catalog").glob("[a-z]_*.py")):
    importlib.import_module("catalog." + f.stem)

if __name__ == "__main__":
    a = sys.argv[1:]
    k, n = 0, 1
    if "--shard" in a:
        i = a.index("--shard"); k, n = int(a[i + 1]), int(a[i + 2]); del a[i:i + 3]
    span = [tuple(map(int, x.split("~"))) for x in a if "~" in x]
    todo = [r for r in catalog.REG if not a or str(r[0]) in a or r[1] in a or any(lo <= r[0] <= hi for lo, hi in span)][k::n]
    bad = 0
    for no, cat, name, desc, fn, params, opts in todo:
        try:
            d = catalog.E(name, desc, cat, **params)
            fn(d, **opts)
            d.save(f"{no}-" + re.sub(r'[\\*?"<>|]', "", name.replace(":", "比").replace("/", "／")))
        except (Exception, SystemExit) as e:
            bad += 1; print("FAIL", no, name, repr(e)[:300]); "-v" in a and traceback.print_exc()
    sys.exit(min(bad, 100))
