"""READ-derived (development, bge-small, committed rows): plain vs strict AR differences at 10x, matched FRR,
H-corrected threshold from the 995 N0 rows; paired cluster bootstrap re-fitting every threshold. Also P(top is evidence)."""
import gzip, csv, sys, math
import numpy as np
sys.path.insert(0, sys.argv[2])
from research.abstention.stats import block_pvalue, block_statistic
rows = list(csv.DictReader(gzip.open(sys.argv[1], "rt")))
cols = [f"s{i:02d}" for i in range(1, 22)]
cat = np.array([r["category"] for r in rows]); size = np.array([r["size"] for r in rows]); qid = np.array([r["query_id"] for r in rows])
top = np.array([[float(r[c]) for c in cols] for r in rows]); ev = np.array([r["top_is_evidence"] == "True" for r in rows])
p = block_pvalue(block_statistic(top, k=20, j=1), k=20, j=1)
s1 = top[:, 0]; margin = top[:, 0] - top[:, 1]; gap = -np.nan_to_num(p, nan=1.0)
cell = lambda c, s: np.flatnonzero((cat == c) & (size == s))
def matched(v, allowed):
    o = np.sort(v); c = np.unique(o); above = o.size - np.searchsorted(o, c, side="right"); return float(c[np.argmax(above <= allowed)])
print(f"P(top is evidence) on dev III: N0 {ev[cell('III','N0')].mean():.3f}, 10x {ev[cell('III','10x')].mean():.3f}")
clusters = sorted(set(qid)); pos = {q: i for i, q in enumerate(clusters)}
def groups(idx):
    g = [[] for _ in clusters]
    for r in idx: g[pos[qid[r]]].append(r)
    return [np.array(x, dtype=int) for x in g]
G = {k: groups(cell(*v)) for k, v in {"ia0": ("I-a", "N0"), "ia10": ("I-a", "10x"), "iii10": ("III", "10x")}.items()}
rng = np.random.default_rng(5)
for a in (0.05, 0.10):
    res = {(b, kind): [] for b in ("margin", "gap") for kind in ("plain", "strict")}
    for rep in range(2001):
        d = np.arange(len(clusters)) if rep == 0 else rng.integers(0, len(clusters), len(clusters))
        pk = {k: np.concatenate([G[k][i] for i in d]) for k in G}
        t10 = matched(s1[pk["ia0"]], math.floor(pk["ia0"].size * (1 - (1 - a) ** 0.1)))
        fc = s1[pk["iii10"]] > t10; allowed = int((s1[pk["ia10"]] > t10).sum())
        for b, stat in (("margin", margin), ("gap", gap)):
            t = matched(stat[pk["ia10"]], allowed); fb = stat[pk["iii10"]] > t
            res[(b, "plain")].append(fc.mean() - fb.mean())
            res[(b, "strict")].append((fc & ev[pk["iii10"]]).mean() - (fb & ev[pk["iii10"]]).mean())
    for key, v in res.items():
        v = np.array(v); pt, bs = v[0], v[1:]
        sd282 = bs.std() * math.sqrt(188 / 282)
        power = 0.5 * math.erfc(-(pt / sd282 - 1.96) / math.sqrt(2))
        print(f"alpha {a} 10x C - {key[0]:6s} {key[1]:6s}: point {pt:+.3f}, dev boot sd {bs.std():.3f}, 95% [{np.percentile(bs,2.5):+.3f},{np.percentile(bs,97.5):+.3f}], sd at 282 {sd282:.3f}, power(one-sided .025, true=point) {power:.2f}")
