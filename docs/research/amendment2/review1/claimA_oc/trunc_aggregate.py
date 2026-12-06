"""SIMULATED: aggregate trunc_<W>_0_400.npz (paired: 21 stored ranks vs L_EXT ranks). Monte Carlo SE in brackets.
Usage (repo root): .venv/bin/python -I docs/research/amendment2/review1/claimA_oc/trunc_aggregate.py
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import claimA_core as K  # noqa: E402


def p(x: np.ndarray) -> str:
    v = float(np.mean(x)); return f"{v:.4f} ({np.sqrt(v * (1 - v) / x.size):.4f})"


res = {}
for w in ("A", "B", "S"):
    z = np.load(os.path.join(HERE, f"trunc_{w}_0_400.npz"))
    print(f"=== world {w}: {z['draw'].size} draws")
    dec = {}
    res[w] = {}
    for v in ("t21", "ext"):
        g = lambda k: z[f"{v}__{k}"]
        o10, o100 = g("C_obs10"), g("C_obs100")
        met = (o10 >= K.BAND_LO) & (o10 <= K.BAND_HI) & (o100 >= K.BAND_LO) & (o100 <= K.BAND_HI)
        failed = (o10 > K.BAND_HI) | (o100 > K.BAND_HI)
        f5 = np.stack([g(f"F5_fail{m}") for m in K.SIZES_U], 1).sum(1) >= 2
        dec[v] = (met, f5)
        bias = {m: float(np.mean(g(f"U_pred{m}") - g(f"U_pop{m}"))) for m in K.SIZES_U}
        lawfail = {m: float(np.mean(g(f"F5_fail{m}"))) for m in K.SIZES_U}
        res[w][v] = {"C_met": float(met.mean()), "C_failed": float(failed.mean()), "F5_holds": float(f5.mean()),
                     "ClaimA_met": float((met & ~f5).mean()), "pred_minus_pop": bias, "law_fails": lawfail,
                     "C_pop10": float(g("C_pop10").mean()), "C_pop100": float(g("C_pop100").mean()),
                     "guard_draws_tau1": float((g("guard_rows_tau1") > 0).mean()),
                     "guard_rows_tau1_mean": float(g("guard_rows_tau1").mean())}
        print(f" [{v:3s}] C met {p(met)} failed {p(failed)} | F5 holds {p(f5)} | Claim A met {p(met & ~f5)} | "
              f"C pop10 {res[w][v]['C_pop10']:.4f} pop100 {res[w][v]['C_pop100']:.4f}")
        print(f"        U pred-pop " + ", ".join(f"{m}x {bias[m]:+.4f}" for m in K.SIZES_U)
              + " | P(law fails) " + ", ".join(f"{m}x {lawfail[m]:.4f}" for m in K.SIZES_U)
              + f" | draws with a row z_last > tau1 {res[w][v]['guard_draws_tau1']:.3f}, "
                f"mean rows {res[w][v]['guard_rows_tau1_mean']:.1f}")
    for i, name in ((0, "C met"), (1, "F5 holds")):
        diff = dec["t21"][i] != dec["ext"][i]
        print(f"   draws where '{name}' differs between 21 and {120} ranks: {int(diff.sum())} of {diff.size}")
    dt = {k: float(np.max(np.abs(z[f"t21__{k}"] - z[f"ext__{k}"]))) for k in ("tau1", "tau10", "tau100")}
    print(f"   max |threshold difference|: " + ", ".join(f"{k} {v:.2e}" for k, v in dt.items()))
    res[w]["max_abs_threshold_diff"] = dt
json.dump(res, open(os.path.join(HERE, "trunc_summary.json"), "w"), indent=1)
print("wrote docs/research/amendment2/review1/claimA_oc/trunc_summary.json")
