"""SIMULATED verification of the reviewed run's data generators against brute force.
1. cal_rows (Renyi/order-statistic construction) vs N0 explicit normals per row: KS tests on ranks 1, 2, 10, 21
   with mu = w = 0, and the rank-21 minus rank-1 gap.
2. sample_heldout (geometric chain + world.pool_top approximation, L 3000) vs vcore.gen_heldout_brute (explicit
   120,000-item pool per question, one uniform per (row, pool item)): fire rates at fixed thresholds per size,
   joint nested rates, and the within-question pair agreement, over N_SPLIT splits per world.
Usage (repo root): .venv/bin/python -I -B docs/research/amendment2/review1/claimA_oc/verify/gen_check.py SEED N_SPLIT
"""
import os
import sys
import time

import numpy as np
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import vcore as V  # noqa: E402
import claimA_core as K  # noqa: E402

SEED, N_SPLIT = int(sys.argv[1]), int(sys.argv[2])
t0 = time.time()
print(f"gen_check seed {SEED}, splits {N_SPLIT}")
# 1. calibration rows, world with sb = sw = 0
ra, rb = np.random.default_rng([SEED, 1]), np.random.default_rng([SEED, 2])
top_k, _ = K.cal_rows(ra, 0.0, 0.0)
top_b = V.gen_cal_brute(rb, 0.0, 0.0)
for i in (0, 1, 9, 20):
    ks = stats.ks_2samp(top_k[:, i], top_b[:, i])
    print(f"  cal rank {i + 1:2d}: mean {top_k[:, i].mean():.5f} vs brute {top_b[:, i].mean():.5f}; KS p {ks.pvalue:.3f}")
g_k, g_b = top_k[:, 0] - top_k[:, 20], top_b[:, 0] - top_b[:, 20]
print(f"  cal gap r1-r21: KS p {stats.ks_2samp(g_k, g_b).pvalue:.3f}; monotone rows {bool((np.diff(top_k, axis=1) <= 0).all())}")

# 2. held-out sampler
TH = {1: 3.6, 3: 3.9, 10: 4.3, 30: 4.6, 100: 5.0}
for kind in ("A", "S"):
    sb, sw = K.W.fit(kind)
    rk, rbr = np.random.default_rng([SEED, 3, ord(kind)]), np.random.default_rng([SEED, 4, ord(kind)])
    acc = {"k": [], "b": []}
    for _ in range(N_SPLIT):
        for tag, gen in (("k", lambda: K.sample_heldout(rk, sb, sw)[0]), ("b", lambda: V.gen_heldout_brute(rbr, sb, sw)[0])):
            s = gen()
            f = {m: s[m] > TH[m] for m in TH}
            row = [f[m].mean() for m in TH]
            row += [(f[10] & ~f[3]).mean(), (f[100] & ~f[30]).mean(), (f[30] & ~f[10]).mean()]
            # within-question agreement of two rows at 100x (pool shared by the question's rows)
            row += [(f[100][:, 0] == f[100][:, 1]).mean(), (f[3][:, 0] == f[3][:, 1]).mean()]
            # rank-type statistic: mean s(1) at each size
            row += [s[m].mean() for m in (3, 10, 30, 100)]
            acc[tag].append(row)
    names = [f"fire@{m}x t={TH[m]}" for m in TH] + ["fire10&~fire3", "fire100&~fire30", "fire30&~fire10",
                                                     "agree rows0,1 @100x", "agree rows0,1 @3x"] + \
            [f"mean s(1) {m}x" for m in (3, 10, 30, 100)]
    a, b = np.array(acc["k"]), np.array(acc["b"])
    print(f"world {kind} (sb {sb:.4f} sw {sw:.4f}), {N_SPLIT} splits each: reviewed sampler vs brute force")
    for j, nm in enumerate(names):
        se = np.sqrt(a[:, j].var(ddof=1) / N_SPLIT + b[:, j].var(ddof=1) / N_SPLIT)
        print(f"  {nm:22s} {a[:, j].mean():.5f} vs {b[:, j].mean():.5f}  z = {(a[:, j].mean() - b[:, j].mean()) / se:+.2f}")
print(f"done in {time.time() - t0:.1f} s")
