"""SIMULATED: development gate for the POOL_U estimator (2-fold cross-fit by query on dev 10x/100x I-a rows).
Same world as est_oc.py; dev I-a base memories are 5 of each query's calibration rows; growth from the pool mixture
(P = 87,631), nested. Reports the pooled cross-fit FRR distribution at 10x and 100x.
Usage: python gate_oc.py WORLD REPS SEED
"""
import sys, json, numpy as np
from scipy import special
sys.path.insert(0, "docs/research/amendment2/statcritic")
sys.path.insert(0, "docs/research/amendment2")
import world as W
from methods2 import solve
WORLD, REPS, SEED = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
ALPHA, N0, NQ, R, L, P = 0.05, W.N0, 199, 194, 21, 87631
sb, sw = W.fit(WORLD); rng = np.random.default_rng(SEED)

def pool_u(top, q, m):
    s1 = top[:, 0]; uq, qi = np.unique(q, return_inverse=True); n_q = R * N0; d = (m - 1) * N0
    def frr(t):
        K = np.bincount(qi, (top > t).sum(1), minlength=uq.size)
        b = np.array([np.prod(1 - d / (n_q - N0 - np.arange(k))) if k else 1.0 for k in K])
        return 1 - np.mean((s1 <= t) * b[qi])
    return solve(frr, ALPHA, s1.min() - 1, s1.max() + 5)

res = {10: [], 100: []}
for _ in range(REPS):
    mu = sb * rng.standard_normal(NQ); w = sw * rng.standard_normal((NQ, R))
    E = rng.standard_exponential((NQ, R, L)); G = np.cumsum(E, 2); S = G[..., -1] + rng.gamma(N0 + 1 - L, size=(NQ, R))
    top3 = mu[:, None, None] + w[..., None] - special.ndtri(G / S[..., None])
    top = top3.reshape(-1, L); q = np.repeat(np.arange(NQ), R)
    base = top3[:, :5, 0]                                   # 5 dev I-a rows per query at N0
    ptop = W.pool_top(rng, mu, np.sqrt(1 + sw**2), P, 700)
    f10, f100 = 9 * N0 / P, 99 * N0 / P
    i100 = rng.geometric(f100, (NQ, 5)) - 1; same = rng.random((NQ, 5)) < f10 / f100
    i10 = np.where(same, i100, i100 + rng.geometric(f10, (NQ, 5)))
    qq = np.arange(NQ)[:, None]
    s10 = np.maximum(base, ptop[qq, np.minimum(i10, 699)]); s100 = np.maximum(base, ptop[qq, np.minimum(i100, 699)])
    fold = rng.permutation(NQ) % 2
    for m, s in ((10, s10), (100, s100)):
        fires = 0
        for k in (0, 1):
            tr = fold[q] == k; t = pool_u(top[tr], q[tr], m)
            fires += (s[fold == 1 - k] > t).sum()
        res[m].append(fires / (NQ * 5))
a10, a100 = np.array(res[10]), np.array(res[100])
print(f"world {WORLD} reps {REPS}: crossfit 10x mean {a10.mean():.4f} sd {a10.std():.4f} q[1,2.5,97.5,99] {np.percentile(a10,[1,2.5,97.5,99]).round(4)}")
print(f"   100x mean {a100.mean():.4f} sd {a100.std():.4f} q[1,2.5,97.5,99] {np.percentile(a100,[1,2.5,97.5,99]).round(4)}")
for lo, hi in ((0.02, 0.10), (0.015, 0.11), (0.025, 0.09)):
    print(f"   P(both in [{lo},{hi}]) = {np.mean((a10>=lo)&(a10<=hi)&(a100>=lo)&(a100<=hi)):.3f}")
json.dump({"world": WORLD, "reps": REPS, "x10": a10.tolist(), "x100": a100.tolist()}, open(f"gate_oc_{WORLD}.json", "w"))
