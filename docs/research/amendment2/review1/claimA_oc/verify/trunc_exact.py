"""SIMULATED verification: effect of storing only 21 ranks (8.2.3), against EXACT counts (all N0 = 490 ranks per
calibration row), paired on the same data, weights and held-out split. The reviewed diagnostic used 120 ranks,
which still truncates counts in worlds B and S. Verifier's own code (vcore.py), brute-force data.
Seeds: data np.random.default_rng([SEED, code, d, 20]); bootstrap np.random.default_rng([SEED, code, d, 21]).
Usage (repo root): .venv/bin/python -I -B docs/research/amendment2/review1/claimA_oc/verify/trunc_exact.py W START STOP B SEED
"""
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "statcritic"))
import vcore as V  # noqa: E402
import world as W  # noqa: E402

WORLD, START, STOP, NB, SEED = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
code = {"A": 1, "B": 2, "S": 3}[WORLD]
sb, sw = W.fit(WORLD)
print(f"trunc_exact world {WORLD} draws {START}..{STOP - 1} B {NB} seed {SEED}", flush=True)


def procedure(top: np.ndarray, s: dict, wd: np.ndarray, wh: np.ndarray) -> dict:
    tau = {m: V.tau_sweep(top, m) for m in (1, 10, 100)}
    r = {"tau1": tau[1], "tau10": tau[10], "tau100": tau[100]}
    for m in (10, 100):
        r[f"C_obs{m}"] = float((s[m] > tau[m]).mean())
    pr = V.frr_many(top, np.array([tau[1]]), V.SIZES_U)
    for m in V.SIZES_U:
        r[f"U_pred{m}"] = float(pr[m][0])
        r[f"U_pop{m}"] = W.frr(tau[1], m, sb, sw)
    for m, (lo, hi, fl) in V.f5(top, s, wd, wh).items():
        r[f"F5_lo{m}"], r[f"F5_hi{m}"], r[f"F5_fail{m}"] = lo, hi, fl
    return r


out = {"t21": [], "exact": []}
t0 = time.time()
for d in range(START, STOP):
    rng = np.random.default_rng([SEED, code, d, 20])
    full = V.gen_cal_brute(rng, sb, sw, L=V.N0)
    s, _ = V.gen_heldout_brute(rng, sb, sw)
    rb = np.random.default_rng([SEED, code, d, 21])
    wd, wh = V.boot_weights(rb, NB, V.NQ), V.boot_weights(rb, NB, V.NQH)
    out["t21"].append(procedure(np.ascontiguousarray(full[:, :21]), s, wd, wh))
    out["exact"].append(procedure(full, s, wd, wh))
    if (d - START) % 10 == 0:
        a, b = out["t21"][-1], out["exact"][-1]
        print(f"draw {d} {time.time() - t0:.1f}s pred3 {a['U_pred3']:.4f}/{b['U_pred3']:.4f} "
              f"tau10 {a['tau10']:.4f}/{b['tau10']:.4f}", flush=True)
np.savez_compressed(os.path.join(HERE, f"trunc_exact_{WORLD}_{START}_{STOP}.npz"), draw=np.arange(START, STOP),
                    **{f"{v}__{k}": np.array([r[k] for r in out[v]]) for v in out for k in out[v][0]})
print(f"wrote trunc_exact_{WORLD}_{START}_{STOP}.npz in {time.time() - t0:.1f} s", flush=True)
