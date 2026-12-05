"""INFORMAL development-only reading (bge-small, committed rows). Not the gate; sizes the design.

H correction: tau_m = matched_threshold(N0 I-a s01, allowed=floor(n*(1-(1-a)^(1/m)))).
Compares, at 10x on dev: corrected top score (C), uncorrected (U), margin (deployed and matched),
gap test (deployed and matched). Strict = fired and top item is evidence.
"""
import gzip, csv, sys, math
import numpy as np
sys.path.insert(0, sys.argv[2])
from research.abstention.stats import block_pvalue, block_statistic

rows = list(csv.DictReader(gzip.open(sys.argv[1], "rt")))
cols = [f"s{i:02d}" for i in range(1, 22)]
cat = np.array([r["category"] for r in rows]); size = np.array([r["size"] for r in rows])
qid = np.array([r["query_id"] for r in rows])
top = np.array([[float(r[c]) for c in cols] for r in rows])
ev = np.array([r["top_is_evidence"] == "True" for r in rows])
p = block_pvalue(block_statistic(top, k=20, j=1), k=20, j=1)
s1 = top[:, 0]; margin = top[:, 0] - top[:, 1]
neg_p = -np.nan_to_num(p, nan=1.0)  # larger = more evidence; fires if -p >= -alpha

def cell(c, s):
    return np.flatnonzero((cat == c) & (size == s))

def matched_threshold(null, allowed):
    o = np.sort(null); cand = np.unique(o)
    above = o.size - np.searchsorted(o, cand, side="right")
    return float(cand[np.argmax(above <= allowed)])

ALPHA = 0.05
ia0, ia10, iii0, iii10 = cell("I-a", "N0"), cell("I-a", "10x"), cell("III", "N0"), cell("III", "10x")
n = ia0.size
for a in (0.05, 0.10):
    print(f"--- alpha {a}")
    tau0 = matched_threshold(s1[ia0], math.floor(a * n))
    lvl10 = 1 - (1 - a) ** (1 / 10)
    allowed10 = math.floor(n * lvl10)
    tau10 = matched_threshold(s1[ia0], allowed10)
    print(f"tau0 {tau0:.4f} (N0 FRR {np.mean(s1[ia0] > tau0):.3f}); H level {lvl10:.5f} -> allowed {allowed10} of {n}; tau10 {tau10:.4f}")
    frr_c = np.mean(s1[ia10] > tau10); frr_u = np.mean(s1[ia10] > tau0)
    print(f"10x FRR: corrected {frr_c:.3f}, uncorrected {frr_u:.3f} (homog. ceiling {1-(1-np.mean(s1[ia0]>tau0))**10:.3f})")
    for name, idx in (("N0", iii0), ("10x", iii10)):
        t = tau0 if name == "N0" else tau10
        f = s1[idx] > t
        print(f"  C at {name}: AR plain {f.mean():.3f} strict {(f & ev[idx]).mean():.3f}")
    fu = s1[iii10] > tau0
    print(f"  U at 10x: AR plain {fu.mean():.3f} strict {(fu & ev[iii10]).mean():.3f}")
    # deployed margin: calibrated at N0 to FRR a, carried
    tm = matched_threshold(margin[ia0], math.floor(a * n))
    fm = margin[iii10] > tm
    print(f"  margin deployed (tau {tm:.4f}): 10x FRR {np.mean(margin[ia10] > tm):.3f}; AR plain {fm.mean():.3f} strict {(fm & ev[iii10]).mean():.3f}")
    fg = p[iii10] <= a
    print(f"  gap deployed: 10x FRR {np.mean(p[ia10] <= a):.3f}; AR plain {fg.mean():.3f} strict {(fg & ev[iii10]).mean():.3f}")
    # matched at 10x to C's realised 10x FRR (in-sample on 10x nulls)
    allowed = int((s1[ia10] > tau10).sum())
    for nm, stat in (("margin", margin), ("gap", neg_p)):
        t = matched_threshold(stat[ia10], allowed)
        f = stat[iii10] > t
        print(f"  {nm} matched at 10x (allowed {allowed}): FRR {np.mean(stat[ia10] > t):.3f}; AR plain {f.mean():.3f} strict {(f & ev[iii10]).mean():.3f}")
    # oracle top score at 10x
    to = matched_threshold(s1[ia10], math.floor(a * n))
    fo = s1[iii10] > to
    print(f"  oracle top score at 10x (tau {to:.4f}): FRR {np.mean(s1[ia10] > to):.3f}; AR plain {fo.mean():.3f} strict {(fo & ev[iii10]).mean():.3f}")

# paired cluster bootstrap of strict-AR differences at 10x, alpha 0.05, C vs matched margin / gap
rng = np.random.default_rng(20261205)
a = 0.05
clusters = sorted(set(qid[ia0]))
pos = {q: i for i, q in enumerate(clusters)}
def groups(idx):
    g = [[] for _ in clusters]
    for r in idx: g[pos[qid[r]]].append(r)
    return [np.array(x, dtype=int) for x in g]
G = {k: groups(v) for k, v in (("ia0", ia0), ("ia10", ia10), ("iii10", iii10))}
diffs = {"margin": [], "gap": []}
for b in range(2000):
    d = rng.integers(0, len(clusters), len(clusters))
    pick = {k: np.concatenate([G[k][i] for i in d]) for k in G}
    i0, i10, a10 = pick["ia0"], pick["ia10"], pick["iii10"]
    t10 = matched_threshold(s1[i0], math.floor(i0.size * (1 - (1 - a) ** 0.1)))
    fc = (s1[a10] > t10) & ev[a10]
    allowed = int((s1[i10] > t10).sum())
    for nm, stat in (("margin", margin), ("gap", neg_p)):
        t = matched_threshold(stat[i10], allowed)
        fb = (stat[a10] > t) & ev[a10]
        diffs[nm].append(fc.mean() - fb.mean())
for nm, v in diffs.items():
    v = np.array(v)
    print(f"dev 10x strict-AR difference C - {nm} (matched, tau re-fitted per resample): mean {v.mean():.3f} sd {v.std():.3f} 95% [{np.percentile(v,2.5):.3f}, {np.percentile(v,97.5):.3f}] ; P(<=0) {np.mean(v<=0):.4f}; sd scaled to 282 answerable {v.std()*math.sqrt(188/282):.3f}")
