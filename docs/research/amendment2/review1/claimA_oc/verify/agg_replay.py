"""SIMULATED verification: aggregate the replay values of replay_check.py (replay_<W>_0_400.npz) with this script's own
decision code, and z-tests of the reviewed run's C numbers against the committed est_oc table.
Usage (repo root): .venv/bin/python -I -B docs/research/amendment2/review1/claimA_oc/verify/agg_replay.py
"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
AM2 = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
LO, HI = 0.025, 0.075
SIZES = (3, 10, 30, 100)


def pr(x: np.ndarray) -> str:
    p = float(np.mean(x))
    return f"{p:.4f} ({np.sqrt(p * (1 - p) / x.size):.4f})"


for w in ("A", "B", "S"):
    z = np.load(os.path.join(HERE, f"replay_{w}_0_400.npz"))
    o10, o100 = z["C_obs10"], z["C_obs100"]
    met = (o10 >= LO) & (o10 <= HI) & (o100 >= LO) & (o100 <= HI)
    failed = (o10 > HI) | (o100 > HI)
    notmet = ~met & ~failed
    nfail = sum(z[f"F5_fail{m}"].astype(int) for m in SIZES)
    f5 = nfail > 1
    guard_any = (z["guard_rows_tau1_a10"] > 0) | (z["guard_rows_tau1"] > 0) | (z["guard_rows_tau10"] > 0) | \
                (z["guard_rows_tau100"] > 0)
    print(f"=== world {w} (verifier's replay, {o10.size} draws)")
    print(f"  C met {pr(met)} failed {pr(failed)} not met {pr(notmet)}; check met+failed+notmet = "
          f"{met.mean() + failed.mean() + notmet.mean():.4f}")
    print(f"  F5 holds {pr(f5)}; Claim A met {pr(met & ~f5)}; C met & F5 holds {pr(met & f5)}")
    print("  law fails by size: " + ", ".join(f"{m}x {pr(z[f'F5_fail{m}'])}" for m in SIZES))
    print("  100x side low/high: " + f"{np.mean(z['F5_hi100'] < 0):.4f} / {np.mean(z['F5_lo100'] > 0):.4f}")
    print(f"  guard any {np.mean(guard_any):.4f}; Claim A & guard holds {pr(met & ~f5 & ~guard_any)}")
    hw = {m: float(np.mean(z[f"F5_hi{m}"] - z[f"F5_lo{m}"]) / 2) for m in SIZES}
    print("  mean F5 interval HALF-width: " + ", ".join(f"{m}x {hw[m]:.4f}" for m in SIZES))
    ref = json.load(open(os.path.join(AM2, "synth", f"est_oc_{w}_120000.json")))["methods"]["POOL_U"]
    for key, refkey in (("C_pop10", "pop10"), ("C_pop100", "pop100"), ("C_obs10", "obs10"), ("C_obs100", "obs100")):
        x = z[key]
        mu_r, sd_r = ref[refkey]
        se = np.sqrt(x.var(ddof=1) / x.size + sd_r ** 2 / 400)
        print(f"  {key}: reviewed-run mean {x.mean():.5f} vs committed {mu_r:.5f}; diff {x.mean() - mu_r:+.5f}, "
              f"z = {(x.mean() - mu_r) / se:+.2f}")
