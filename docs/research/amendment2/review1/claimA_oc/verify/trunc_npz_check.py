"""Verification: recompute the supplementary truncation rows of the reviewed table from trunc_<W>_0_400.npz with the
verifier's own decision code, and the half-width figures quoted in the reviewed text from claimA_oc_main.json.
Usage (repo root): .venv/bin/python -I -B docs/research/amendment2/review1/claimA_oc/verify/trunc_npz_check.py
"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(HERE)
for w in ("A", "B", "S"):
    z = np.load(os.path.join(PARENT, f"trunc_{w}_0_400.npz"))
    out, dec = [], {}
    for v in ("t21", "ext"):
        o10, o100 = z[f"{v}__C_obs10"], z[f"{v}__C_obs100"]
        met = (o10 >= .025) & (o10 <= .075) & (o100 >= .025) & (o100 <= .075)
        f5 = sum(z[f"{v}__F5_fail{m}"].astype(int) for m in (3, 10, 30, 100)) > 1
        dec[v] = (met, f5)
        out.append(f"{v}: C met {met.mean():.4f} F5 holds {f5.mean():.4f} Claim A {(met & ~f5).mean():.4f}; "
                   f"draws with a row z_last (21 or 120) > tau1 {np.mean(z[f'{v}__guard_rows_tau1'] > 0):.3f}")
    print(f"world {w}: " + " | ".join(out) + f" | changed C met {int((dec['t21'][0] != dec['ext'][0]).sum())}, "
          f"F5 {int((dec['t21'][1] != dec['ext'][1]).sum())}")
j = json.load(open(os.path.join(PARENT, "claimA_oc_main.json")))
for w in ("A", "B", "S"):
    hw = {m: j["worlds"][w]["U_ci_width"][m][0] / 2 for m in ("3", "10", "30", "100")}
    print(f"world {w} F5 interval half-widths: " + ", ".join(f"{m}x {v:.4f}" for m, v in hw.items()))
