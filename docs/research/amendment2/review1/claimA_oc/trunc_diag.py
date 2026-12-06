"""SIMULATED diagnostic (supplementary, not part of the requested OC): how much of the Claim A numbers comes from
counting K_q only over the 21 stored ranks (8.2.3), i.e. from rows that break the 8.2.3 guard.

Each draw generates calibration rows with the top L_EXT ranks (exact order statistics; the first 21 columns have
exactly the law of est_oc's top-21), one held-out split and one set of bootstrap weights, and runs the whole
Claim A procedure twice on them: with the 21 stored ranks (as specified) and with L_EXT ranks (counts exact
wherever z_{j,L_EXT} <= t). Paired, so the difference is the truncation effect alone.
Seeds: data np.random.default_rng([BASE_SEED, WORLD_CODE, d, 2]); bootstrap ([BASE_SEED, WORLD_CODE, d, 3]),
re-created identically for both versions.
Usage (repo root): .venv/bin/python -I docs/research/amendment2/review1/claimA_oc/trunc_diag.py WORLD START STOP N_BOOT BASE_SEED L_EXT
"""
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import claimA_core as K  # noqa: E402

WORLD, START, STOP, N_BOOT, BASE_SEED, L_EXT = (sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]),
                                                int(sys.argv[5]), int(sys.argv[6]))
code = K.WORLD_CODE[WORLD]
sb, sw = K.W.fit(WORLD)
print(f"world {WORLD} sb {sb:.6f} sw {sw:.6f}; draws {START}..{STOP - 1}; B {N_BOOT}; base seed {BASE_SEED}; "
      f"L_EXT {L_EXT}", flush=True)


def procedure(cal: K.Calib, s: dict, seed_boot: list[int]) -> dict:
    ones = np.ones((1, K.NQ_DEV), np.int64)
    tau = {m: cal.tau_exact(m) for m in K.SIZES_C}
    tau1 = float(cal.tau1_weighted(ones)[0])
    pred = cal.frr_hat(np.array([tau1]), K.SIZES_U)
    r = {"tau1": tau1, "tau10": tau[10], "tau100": tau[100],
         "guard_rows_tau1": int((cal.zlast > tau1).sum()),
         "guard_rows_tau10": int((cal.zlast > tau[10]).sum()),
         "guard_rows_tau100": int((cal.zlast > tau[100]).sum())}
    for m in K.SIZES_C:
        r[f"C_obs{m}"] = float((s[m] > tau[m]).mean()); r[f"C_pop{m}"] = K.W.frr(tau[m], m, sb, sw)
    for m in K.SIZES_U:
        r[f"U_pred{m}"] = float(pred[m][0]); r[f"U_obs{m}"] = float((s[m] > tau1).mean())
        r[f"U_pop{m}"] = K.W.frr(tau1, m, sb, sw)
    for m, (lo, hi, fail) in K.f5_bootstrap(cal, s, np.random.default_rng(seed_boot), N_BOOT).items():
        r[f"F5_fail{m}"] = fail
    return r


t0 = time.time()
out = {"t21": [], "ext": []}
for d in range(START, STOP):
    rng = np.random.default_rng([BASE_SEED, code, d, 2])
    top, q = K.cal_rows(rng, sb, sw, L=L_EXT)
    s, _ = K.sample_heldout(rng, sb, sw)
    seed_boot = [BASE_SEED, code, d, 3]
    out["t21"].append(procedure(K.Calib(top[:, :K.L_TOP], q), s, seed_boot))
    out["ext"].append(procedure(K.Calib(top, q), s, seed_boot))
    if (d - START) % 25 == 0:
        a, b = out["t21"][-1], out["ext"][-1]
        print(f"draw {d:4d} {time.time() - t0:6.1f}s pred100 t21 {a['U_pred100']:.4f} ext {b['U_pred100']:.4f} "
              f"pop {a['U_pop100']:.4f}; guard rows tau1 t21 {a['guard_rows_tau1']} ext {b['guard_rows_tau1']}",
              flush=True)
fn = os.path.join(HERE, f"trunc_{WORLD}_{START}_{STOP}.npz")
np.savez_compressed(fn, **{f"{v}__{k}": np.array([r[k] for r in out[v]]) for v in out for k in out[v][0]},
                    draw=np.arange(START, STOP))
print(f"wrote {os.path.relpath(fn)} in {time.time() - t0:.1f} s ({(time.time() - t0) / (STOP - START):.2f} s/draw)")
