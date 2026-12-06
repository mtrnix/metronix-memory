"""SIMULATED verification: regenerate the reviewed run's data (its own generators and seeds) for draws START..STOP-1,
recompute every per-draw quantity with the verifier's independent code (vcore.py), and compare draw by draw with
raw_<W>_0_400.npz. Saves verify/replay_<W>_<START>_<STOP>.npz with the verifier's values.
Usage (repo root): .venv/bin/python -I -B docs/research/amendment2/review1/claimA_oc/verify/replay_check.py W START STOP
"""
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import vcore as V  # noqa: E402
import claimA_core as K  # noqa: E402  (data generators only: cal_rows, sample_heldout)

WORLD, START, STOP = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
BASE, NB = 20261206, 2000
code = {"A": 1, "B": 2, "S": 3}[WORLD]
sb, sw = K.W.fit(WORLD)
raw = np.load(os.path.join(os.path.dirname(HERE), f"raw_{WORLD}_0_400.npz"))
print(f"replay world {WORLD} sb {sb:.6f} sw {sw:.6f} draws {START}..{STOP - 1}; seeds [{BASE},{code},d,0|1]; B {NB}",
      flush=True)
keys = ["tau1", "tau10", "tau100", "tau1_a10", "C_obs10", "C_obs100", "C_pop10", "C_pop100"] + \
       [f"U_pred{m}" for m in V.SIZES_U] + [f"U_obs{m}" for m in V.SIZES_U] + \
       [f"F5_lo{m}" for m in V.SIZES_U] + [f"F5_hi{m}" for m in V.SIZES_U] + [f"F5_fail{m}" for m in V.SIZES_U] + \
       ["guard_rows_tau1", "guard_rows_tau10", "guard_rows_tau100", "guard_rows_tau1_a10"]
mine = {k: [] for k in keys}
t0 = time.time()
for d in range(START, STOP):
    rng = np.random.default_rng([BASE, code, d, 0])
    top, _ = K.cal_rows(rng, sb, sw)
    s, _ = K.sample_heldout(rng, sb, sw)
    rb = np.random.default_rng([BASE, code, d, 1])
    wd = V.boot_weights(rb, NB, V.NQ)
    wh = V.boot_weights(rb, NB, V.NQH)
    tau = {1: V.tau_sweep(top, 1), 10: V.tau_sweep(top, 10), 100: V.tau_sweep(top, 100)}
    t1a10 = V.tau_sweep(top, 1, 0.10)
    r = {"tau1": tau[1], "tau10": tau[10], "tau100": tau[100], "tau1_a10": t1a10}
    for m in (10, 100):
        r[f"C_obs{m}"] = float((s[m] > tau[m]).mean())
        r[f"C_pop{m}"] = K.W.frr(tau[m], m, sb, sw)
    pr = V.frr_many(top, np.array([tau[1]]), V.SIZES_U)
    for m in V.SIZES_U:
        r[f"U_pred{m}"] = float(pr[m][0])
        r[f"U_obs{m}"] = float((s[m] > tau[1]).mean())
    for m, (lo, hi, fl) in V.f5(top, s, wd, wh).items():
        r[f"F5_lo{m}"], r[f"F5_hi{m}"], r[f"F5_fail{m}"] = lo, hi, fl
    for nm, t in (("tau1", tau[1]), ("tau10", tau[10]), ("tau100", tau[100]), ("tau1_a10", t1a10)):
        r[f"guard_rows_{nm}"] = int((top[:, -1] > t).sum())
    for k in keys:
        mine[k].append(r[k])
    if (d - START) % 20 == 0:
        print(f"draw {d} {time.time() - t0:.1f}s", flush=True)
np.savez_compressed(os.path.join(HERE, f"replay_{WORLD}_{START}_{STOP}.npz"), draw=np.arange(START, STOP),
                    **{k: np.array(v) for k, v in mine.items()})
sel = np.isin(raw["draw"], np.arange(START, STOP))
print(f"compare with raw_{WORLD}_0_400.npz on {sel.sum()} draws:")
for k in keys:
    a, b = np.array(mine[k], dtype=float), raw[k][sel].astype(float)
    if k.startswith("F5_fail"):
        print(f"  {k:18s} decisions differing: {int((a != b).sum())}")
    else:
        print(f"  {k:18s} max |diff| {np.max(np.abs(a - b)):.3e}")
print(f"done in {time.time() - t0:.1f} s", flush=True)
