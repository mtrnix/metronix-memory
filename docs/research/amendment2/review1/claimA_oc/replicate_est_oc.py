"""SIMULATED sanity check: replay synth/est_oc.py's random stream for one world and recompute C (POOL_U).

est_oc draws, per rep, from one np.random.default_rng(SEED): cal_rows, then world.sample_split for the
development oracle (199 x 5, P 87,631; consumed, unused here), then world.sample_split for held-out (301 x 5,
P_EVAL). Its estimators use no random numbers, so replaying those three calls reproduces its held-out rows.
C is computed two ways: est_oc's own pool_est(unbiased=True) bisection (solve), and the 8.2.3 exact rule
(claimA_core.Calib.tau_exact). Both are scored as est_oc scores them and compared with est_oc_<W>_<P>.json.
Usage (repo root): .venv/bin/python -I docs/research/amendment2/review1/claimA_oc/replicate_est_oc.py WORLD REPS P_EVAL SEED
"""
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import claimA_core as K  # noqa: E402
from claimA_core import W  # noqa: E402
from methods2 import solve  # noqa: E402

WORLD, REPS, P_EVAL, SEED = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
sb, sw = W.fit(WORLD)
rng = np.random.default_rng(SEED)
N0, R_DEV, ALPHA = K.N0, K.R_DEV, K.ALPHA


def pool_u_solve(top, q, m):
    """est_oc.pool_est(..., unbiased=True) for one m, verbatim logic."""
    s1 = top[:, 0]; nq = q.max() + 1; n_q = R_DEV * N0; d = (m - 1) * N0

    def frr(t):
        Kq = np.bincount(q, (top > t).sum(1), minlength=nq)
        b = np.array([np.prod(1 - d / (n_q - N0 - np.arange(k))) if k else 1.0 for k in Kq])
        return 1 - np.mean((s1 <= t) * b[q])
    return solve(frr, ALPHA, s1.min() - 1, s1.max() + 5)


t0 = time.time()
res = {v: {10: [], 100: [], "p10": [], "p100": []} for v in ("solve", "exact")}
max_dtau = 0.0
for r in range(REPS):
    top, q = K.cal_rows(rng, sb, sw)
    cal = K.Calib(top, q)
    th = {"solve": {m: pool_u_solve(top, q, m) for m in (10, 100)},
          "exact": {m: cal.tau_exact(m) for m in (10, 100)}}
    max_dtau = max(max_dtau, *(abs(th["solve"][m] - th["exact"][m]) for m in (10, 100)))
    W.sample_split(rng, 199, 5, 87631, sb, sw)                      # est_oc's ORACLE_DEV split (consumed)
    _, s10, s100 = W.sample_split(rng, 301, 5, P_EVAL, sb, sw)
    for v in res:
        for m, s in ((10, s10), (100, s100)):
            res[v][m].append(float((s > th[v][m]).mean()))
            res[v][f"p{m}"].append(W.frr(th[v][m], m, sb, sw))

ref = json.load(open(os.path.join(K.AM2, "synth", f"est_oc_{WORLD}_{P_EVAL}.json")))["methods"]["POOL_U"]
print(f"world {WORLD} sb {sb:.6f} sw {sw:.6f} reps {REPS} P {P_EVAL} seed {SEED}; "
      f"max |tau_solve - tau_exact| {max_dtau:.2e}; {time.time() - t0:.1f} s")
print(f"{'':8s} {'met[.025,.075]':>15s} {'fail>.075':>10s} {'below.025':>10s} {'obs10':>8s} {'obs100':>8s} {'pop10':>8s} {'pop100':>8s}")
print(f"{'est_oc':8s} {ref['band_025_075']:15.4f} {ref['fail_gt_075']:10.4f} {ref['below_025_any']:10.4f} "
      f"{ref['obs10'][0]:8.5f} {ref['obs100'][0]:8.5f} {ref['pop10'][0]:8.5f} {ref['pop100'][0]:8.5f}")
for v in res:
    o10, o100 = np.array(res[v][10]), np.array(res[v][100])
    met = np.mean((o10 >= .025) & (o10 <= .075) & (o100 >= .025) & (o100 <= .075))
    fail = np.mean((o10 > .075) | (o100 > .075)); below = np.mean((o10 < .025) | (o100 < .025))
    print(f"{v:8s} {met:15.4f} {fail:10.4f} {below:10.4f} {o10.mean():8.5f} {o100.mean():8.5f} "
          f"{np.mean(res[v]['p10']):8.5f} {np.mean(res[v]['p100']):8.5f}")
