"""SIMULATED: operating characteristics of Claim A (C's FRR component AND not F5 for U), one scorer, one world.

Per draw d (0-based): data stream np.random.default_rng([BASE_SEED, WORLD_CODE, d, 0]) (calibration rows, then
held-out split), bootstrap stream np.random.default_rng([BASE_SEED, WORLD_CODE, d, 1]). A draw's numbers do not
depend on how the draws are split into runs. Writes raw_<WORLD>_<START>_<STOP>.npz next to this file.
Usage (repo root): .venv/bin/python -I docs/research/amendment2/review1/claimA_oc/claimA_oc.py WORLD START STOP N_BOOT BASE_SEED
"""
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import claimA_core as K  # noqa: E402

WORLD, START, STOP, N_BOOT, BASE_SEED = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
code = K.WORLD_CODE[WORLD]
sb, sw = K.W.fit(WORLD)
print(f"world {WORLD} (code {code}) sb {sb:.6f} sw {sw:.6f}; draws {START}..{STOP - 1}; B {N_BOOT}; "
      f"base seed {BASE_SEED}; P_eval {K.P_EVAL}; L_pool {K.L_POOL}; numpy {np.__version__}", flush=True)
t0 = time.time()
recs = []
for d in range(START, STOP):
    rng_data = np.random.default_rng([BASE_SEED, code, d, 0])
    rng_boot = np.random.default_rng([BASE_SEED, code, d, 1])
    r = K.one_draw(sb, sw, rng_data, rng_boot, N_BOOT)
    r["draw"] = d
    recs.append(r)
    if (d - START) % 25 == 0 or d == STOP - 1:
        fails = "".join("x" if r[f"F5_fail{m}"] else "." for m in K.SIZES_U)
        print(f"draw {d:4d} {time.time() - t0:7.1f}s C obs10 {r['C_obs10']:.4f} obs100 {r['C_obs100']:.4f} | "
              f"U pred/obs 10x {r['U_pred10']:.3f}/{r['U_obs10']:.3f} 100x {r['U_pred100']:.3f}/{r['U_obs100']:.3f} "
              f"F5 fails[3,10,30,100] {fails} | guard rows tau1 {r['guard_rows_tau1']}", flush=True)
keys = list(recs[0].keys())
out = os.path.join(HERE, f"raw_{WORLD}_{START}_{STOP}.npz")
np.savez_compressed(out, **{k: np.array([r[k] for r in recs]) for k in keys},
                    meta=np.array([WORLD, str(sb), str(sw), str(N_BOOT), str(BASE_SEED), str(K.P_EVAL)]))
print(f"wrote {os.path.relpath(out)}; {len(recs)} draws in {time.time() - t0:.1f} s "
      f"({(time.time() - t0) / len(recs):.2f} s/draw)", flush=True)
