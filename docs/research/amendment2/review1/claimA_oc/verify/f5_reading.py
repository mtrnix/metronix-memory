"""SIMULATED sensitivity of F5 to the reading of "two-sample bootstrap interval" (8.2.10), on the reviewed run's own
data and bootstrap weights (claimA_core generators, seeds [20261206, code, d, 0|1], B = 2000):
- refit: tau_1 refitted in every resample, observed and predicted both at tau_1* (the reviewed reading);
- frozen: tau_1 frozen at its full-data value (as U is frozen in the 8.2.7 bootstrap); development ids resampled
  for FRRhat(tau_1; m), held-out ids for the observed FRR.
Usage (repo root): .venv/bin/python -I -B docs/research/amendment2/review1/claimA_oc/verify/f5_reading.py W START STOP
"""
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import vcore as V  # noqa: E402
import claimA_core as K  # noqa: E402

WORLD, START, STOP = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
BASE, NB = 20261206, 2000
code = {"A": 1, "B": 2, "S": 3}[WORLD]
sb, sw = K.W.fit(WORLD)
raw = np.load(os.path.join(os.path.dirname(HERE), f"raw_{WORLD}_0_400.npz"))
res = {"refit": [], "frozen": [], "met": []}
t0 = time.time()
for d in range(START, STOP):
    rng = np.random.default_rng([BASE, code, d, 0])
    top, _ = K.cal_rows(rng, sb, sw)
    s, _ = K.sample_heldout(rng, sb, sw)
    rb = np.random.default_rng([BASE, code, d, 1])
    wd, wh = V.boot_weights(rb, NB, V.NQ), V.boot_weights(rb, NB, V.NQH)
    res["refit"].append([V.f5(top, s, wd, wh)[m][2] for m in V.SIZES_U])
    t1 = V.tau_sweep(top, 1)
    pred = V.frr_many(top, np.full(NB, t1), V.SIZES_U, wd)
    row = []
    for m in V.SIZES_U:
        cnt = (s[m] > t1).sum(axis=1)
        obs = (wh * cnt[None, :]).sum(axis=1) / (wh.sum(axis=1) * V.RH)
        lo, hi = np.percentile(obs - pred[m], [2.5, 97.5])
        row.append(bool(lo > 0 or hi < 0))
    res["frozen"].append(row)
    tau = {m: V.tau_sweep(top, m) for m in (10, 100)}
    o = [float((s[m] > tau[m]).mean()) for m in (10, 100)]
    res["met"].append(all(V.LO <= x <= V.HI for x in o))
refit, frozen, met = np.array(res["refit"]), np.array(res["frozen"]), np.array(res["met"])
sel = np.isin(raw["draw"], np.arange(START, STOP))
same = all((refit[:, i] == raw[f"F5_fail{m}"][sel]).all() for i, m in enumerate(V.SIZES_U))
print(f"world {WORLD} draws {START}..{STOP - 1}: refit reading reproduces raw F5 decisions: {same}")
for nm, x in (("refit", refit), ("frozen", frozen)):
    f5 = x.sum(axis=1) >= 2
    print(f"  [{nm:6s}] law fails by size " + ", ".join(f"{m}x {x[:, i].mean():.4f}" for i, m in enumerate(V.SIZES_U))
          + f" | F5 holds {f5.mean():.4f} | Claim A met {(met & ~f5).mean():.4f}")
print(f"done in {time.time() - t0:.1f} s")
