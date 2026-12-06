"""SIMULATED verification: Claim A operating characteristics from the verifier's fully independent code (vcore.py):
brute-force calibration rows and held-out memories, sweep thresholds, own F5 bootstrap. Only world.fit (sb, sw)
and world.frr (population FRR, cross-checked against vcore.pop_frr) come from the repository.
Seeds: data np.random.default_rng([SEED, code, d, 10]); bootstrap np.random.default_rng([SEED, code, d, 11]).
Usage (repo root): .venv/bin/python -I -B docs/research/amendment2/review1/claimA_oc/verify/indep_oc.py W START STOP B SEED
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
print(f"indep world {WORLD} sb {sb:.6f} sw {sw:.6f} draws {START}..{STOP - 1} B {NB} seed {SEED}; "
      f"numpy {np.__version__}", flush=True)
rec = []
t0 = time.time()
for d in range(START, STOP):
    rng = np.random.default_rng([SEED, code, d, 10])
    top = V.gen_cal_brute(rng, sb, sw)
    s, past = V.gen_heldout_brute(rng, sb, sw)
    rb = np.random.default_rng([SEED, code, d, 11])
    wd, wh = V.boot_weights(rb, NB, V.NQ), V.boot_weights(rb, NB, V.NQH)
    tau = {m: V.tau_sweep(top, m) for m in (1, 10, 100)}
    r = {"draw": d, "past": past, "tau1": tau[1], "tau10": tau[10], "tau100": tau[100],
         "guard_rows_tau1": int((top[:, -1] > tau[1]).sum())}
    for m in (10, 100):
        r[f"C_obs{m}"] = float((s[m] > tau[m]).mean())
        r[f"C_pop{m}"] = W.frr(tau[m], m, sb, sw)
        r[f"C_popv{m}"] = V.pop_frr(tau[m], m, sb, sw)
        r[f"C_popfin{m}"] = V.pop_frr(tau[m], m, sb, sw, finite_pool=True)
    pr = V.frr_many(top, np.array([tau[1]]), V.SIZES_U)
    for m in V.SIZES_U:
        r[f"U_pred{m}"] = float(pr[m][0])
        r[f"U_obs{m}"] = float((s[m] > tau[1]).mean())
        r[f"U_pop{m}"] = W.frr(tau[1], m, sb, sw)
    for m, (lo, hi, fl) in V.f5(top, s, wd, wh).items():
        r[f"F5_lo{m}"], r[f"F5_hi{m}"], r[f"F5_fail{m}"] = lo, hi, fl
    rec.append(r)
    if (d - START) % 25 == 0:
        print(f"draw {d} {time.time() - t0:.1f}s C {r['C_obs10']:.4f}/{r['C_obs100']:.4f} "
              f"F5 {''.join('x' if r[f'F5_fail{m}'] else '.' for m in V.SIZES_U)}", flush=True)
np.savez_compressed(os.path.join(HERE, f"indep_{WORLD}_{START}_{STOP}.npz"),
                    **{k: np.array([x[k] for x in rec]) for k in rec[0]})
print(f"wrote indep_{WORLD}_{START}_{STOP}.npz; {len(rec)} draws in {time.time() - t0:.1f} s", flush=True)
