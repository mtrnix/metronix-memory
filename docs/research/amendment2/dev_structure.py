"""Read committed DEVELOPMENT rows only; measure heterogeneity and clustering of bge-small null maxima.

Input: research/abstention/results/step2/rows.csv.gz (development split, committed at 53c513f).
No embeddings, no model, no held-out data.
"""
import gzip, csv, sys, math
import numpy as np
from collections import defaultdict

PATH = sys.argv[1]
rows = list(csv.DictReader(gzip.open(PATH, "rt")))
cols = [f"s{i:02d}" for i in range(1, 22)]
def sel(cat, size):
    return [r for r in rows if r["category"] == cat and r["size"] == size]

ia0, ia10 = sel("I-a", "N0"), sel("I-a", "10x")
iii0, iii10 = sel("III", "N0"), sel("III", "10x")
print("rows", len(ia0), len(ia10), len(iii0), len(iii10))

def by_query(rs):
    d = defaultdict(list)
    for r in rs:
        d[r["query_id"]].append(r)
    return d

q0 = by_query(ia0)
s01 = {q: np.array([float(r["s01"]) for r in v]) for q, v in q0.items()}
allv = np.concatenate(list(s01.values()))
means = np.array([v.mean() for v in s01.values()])
within = np.mean([v.var(ddof=1) for v in s01.values()])
between = means.var(ddof=1) - within / 5
print(f"N0 I-a s01: mean {allv.mean():.4f} sd {allv.std(ddof=1):.4f}; within-query var {within:.6f} (sd {math.sqrt(within):.4f}); between-query var {between:.6f} (sd {math.sqrt(max(between,0)):.4f}); ICC {between/(between+within):.3f}")
items = np.array([int(r["items"]) for r in ia0])
print("N0 items: min", items.min(), "median", np.median(items), "max", items.max())
items10 = np.array([int(r["items"]) for r in ia10])
print("10x items: min", items10.min(), "median", np.median(items10), "max", items10.max())
# pairing N0 <-> 10x by (query, haystack)
k0 = {(r["query_id"], r["haystack_id"]): float(r["s01"]) for r in ia0}
k10 = {(r["query_id"], r["haystack_id"]): float(r["s01"]) for r in ia10}
shift = np.array([k10[k] - k0[k] for k in k0])
print(f"10x - N0 s01 shift: mean {shift.mean():.4f} median {np.median(shift):.4f}; frac equal {np.mean(shift==0):.3f}")
# Gumbel moment fit to within-query maxima: var = beta^2 pi^2/6
beta = math.sqrt(within * 6) / math.pi
print(f"Gumbel scale from within-query var: beta {beta:.4f}; beta*ln10 {beta*math.log(10):.4f}; beta*ln100 {beta*math.log(100):.4f}")
# within-query var at 10x
q10 = by_query(ia10)
s10 = {q: np.array([float(r["s01"]) for r in v]) for q, v in q10.items()}
w10 = np.mean([v.var(ddof=1) for v in s10.values()])
m10 = np.array([v.mean() for v in s10.values()])
b10 = m10.var(ddof=1) - w10 / 5
print(f"10x I-a s01: mean {np.concatenate(list(s10.values())).mean():.4f}; within var {w10:.6f} (sd {math.sqrt(w10):.4f}); between var {b10:.6f} (sd {math.sqrt(max(b10,0)):.4f}); ICC {b10/(b10+w10):.3f}")

# firing concentration at the pilot tau' = 0.7561 (READ readings.json top_score tau)
tau = 0.7561113018440864
for name, d in (("N0", s01), ("10x", s10)):
    fires = {q: int((v > tau).sum()) for q, v in d.items()}
    tot = sum(fires.values()); nq = sum(1 for f in fires.values() if f)
    dist = defaultdict(int)
    for f in fires.values():
        dist[f] += 1
    print(f"{name} fires at tau'={tau:.4f}: {tot} rows in {nq} queries; per-query count distribution {dict(sorted(dist.items()))}")

def icc_binary(d, thr):
    y = {q: (v > thr).astype(float) for q, v in d.items()}
    p = np.mean(np.concatenate(list(y.values())))
    w = np.mean([v.var(ddof=1) for v in y.values()])
    b = np.array([v.mean() for v in y.values()]).var(ddof=1) - w / 5
    return p, b / (b + w) if b + w > 0 else float('nan')

for name, d in (("N0", s01), ("10x", s10)):
    for target in (0.05, 0.10, 0.30):
        v = np.sort(np.concatenate(list(d.values())))
        thr = v[int(math.ceil((1 - target) * len(v))) - 1]
        p, icc = icc_binary(d, thr)
        de = 1 + 4 * icc
        print(f"{name}: threshold at FRR~{target:.2f} (thr {thr:.4f}) realised {p:.3f}, fire ICC {icc:.3f}, design effect {de:.2f}")
