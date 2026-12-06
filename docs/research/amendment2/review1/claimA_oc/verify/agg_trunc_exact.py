"""SIMULATED verification: aggregate trunc_exact_<W>_*.npz (paired: 21 stored ranks vs exact counts).
Usage (repo root): .venv/bin/python -I -B docs/research/amendment2/review1/claimA_oc/verify/agg_trunc_exact.py
"""
import glob
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
LO, HI = 0.025, 0.075
SIZES = (3, 10, 30, 100)

for w in ("B", "S"):
    files = sorted(glob.glob(os.path.join(HERE, f"trunc_exact_{w}_*.npz")))
    zs = [np.load(f) for f in files]
    z = {k: np.concatenate([x[k] for x in zs]) for k in zs[0].files}
    n = z["draw"].size
    assert np.unique(z["draw"]).size == n
    print(f"=== world {w}: {n} paired draws from {len(files)} files")
    dec = {}
    for v in ("t21", "exact"):
        o10, o100 = z[f"{v}__C_obs10"], z[f"{v}__C_obs100"]
        met = (o10 >= LO) & (o10 <= HI) & (o100 >= LO) & (o100 <= HI)
        f5 = sum(z[f"{v}__F5_fail{m}"].astype(int) for m in SIZES) >= 2
        dec[v] = {"C met": met, "F5 holds": f5, "Claim A met": met & ~f5}
        print(f"  [{v:5s}] C met {met.mean():.4f}  F5 holds {f5.mean():.4f}  Claim A met {(met & ~f5).mean():.4f}  | "
              "pred-pop " + ", ".join(f"{m}x {np.mean(z[f'{v}__U_pred{m}'] - z[f'{v}__U_pop{m}']):+.4f}" for m in SIZES)
              + " | law fails " + ", ".join(f"{m}x {np.mean(z[f'{v}__F5_fail{m}']):.4f}" for m in SIZES))
    for k in dec["t21"]:
        print(f"  draws where '{k}' differs (21 ranks vs exact): {int((dec['t21'][k] != dec['exact'][k]).sum())} of {n}")
    for m in SIZES:
        print(f"  law-fails decision differs at {m}x: {int((z[f't21__F5_fail{m}'] != z[f'exact__F5_fail{m}']).sum())} of {n}")
    for k in ("tau1", "tau10", "tau100"):
        dt = np.abs(z[f"t21__{k}"] - z[f"exact__{k}"])
        print(f"  {k}: draws with a different threshold {int((dt > 0).sum())}, max |diff| {dt.max():.3e}")
    d3 = z["exact__U_pred3"] - z["t21__U_pred3"]
    print(f"  U_pred3 exact minus 21-rank: mean {d3.mean():+.4f}, SD {d3.std(ddof=1):.4f}, max {d3.max():+.4f}")
