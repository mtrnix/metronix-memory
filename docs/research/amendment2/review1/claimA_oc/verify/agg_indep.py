"""SIMULATED verification: aggregate the independent OC of indep_oc.py (indep_<W>_0_200.npz + indep_<W>_200_400.npz) and
compare with the reviewed run (raw_<W>_0_400.npz) and the committed est_oc table (two-sample z).
Usage (repo root): .venv/bin/python -I -B docs/research/amendment2/review1/claimA_oc/verify/agg_indep.py
"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(HERE)
AM2 = os.path.dirname(os.path.dirname(PARENT))
LO, HI = 0.025, 0.075
SIZES = (3, 10, 30, 100)


def decisions(z: dict) -> dict:
    o10, o100 = z["C_obs10"], z["C_obs100"]
    met = (o10 >= LO) & (o10 <= HI) & (o100 >= LO) & (o100 <= HI)
    failed = (o10 > HI) | (o100 > HI)
    f5 = sum(np.asarray(z[f"F5_fail{m}"], int) for m in SIZES) >= 2
    return {"C met": met, "C failed": failed, "C not met": ~met & ~failed, "F5 holds": f5,
            "Claim A met": met & ~f5, "C met & F5 holds": met & f5}


def zp(p1: float, n1: int, p2: float, n2: int) -> float:
    se = np.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    return (p1 - p2) / se if se > 0 else 0.0


for w in ("A", "B", "S"):
    parts = [np.load(os.path.join(HERE, f"indep_{w}_{a}_{b}.npz")) for a, b in ((0, 200), (200, 400))]
    mine = {k: np.concatenate([p[k] for p in parts]) for k in parts[0].files}
    theirs = dict(np.load(os.path.join(PARENT, f"raw_{w}_0_400.npz")))
    n = mine["draw"].size
    dm, dt = decisions(mine), decisions(theirs)
    print(f"=== world {w}: verifier independent {n} draws (memories past 3000 pool items: {int(mine['past'].sum())})")
    for k in dm:
        pm, pt = dm[k].mean(), dt[k].mean()
        print(f"  {k:18s} verifier {pm:.4f} ({np.sqrt(pm * (1 - pm) / n):.4f}) | reviewed {pt:.4f} | z {zp(pm, n, pt, 400):+.2f}")
    for m in SIZES:
        pm, pt = mine[f"F5_fail{m}"].mean(), theirs[f"F5_fail{m}"].mean()
        print(f"  law fails {m:3d}x     verifier {pm:.4f} | reviewed {pt:.4f} | z {zp(pm, n, pt, 400):+.2f}; "
              f"pred-pop verifier {np.mean(mine[f'U_pred{m}'] - mine[f'U_pop{m}']):+.4f} "
              f"reviewed {np.mean(theirs[f'U_pred{m}'] - theirs[f'U_pop{m}']):+.4f}")
    ref = json.load(open(os.path.join(AM2, "synth", f"est_oc_{w}_120000.json")))["methods"]["POOL_U"]
    for m in (10, 100):
        x = mine[f"C_pop{m}"]
        mu_r, sd_r = ref[f"pop{m}"]
        y = theirs[f"C_pop{m}"]
        print(f"  C pop{m}: verifier {x.mean():.5f} (SD {x.std(ddof=1):.5f}) | reviewed {y.mean():.5f} | committed "
              f"{mu_r:.5f}; z verifier-committed {(x.mean() - mu_r) / np.sqrt(x.var(ddof=1) / n + sd_r ** 2 / 400):+.2f}; "
              f"max |world.frr - verifier quadrature| {np.max(np.abs(x - mine[f'C_popv{m}'])):.1e}; "
              f"finite-pool form minus world.frr mean {np.mean(mine[f'C_popfin{m}'] - x):+.1e}")
    print(f"  C met in committed table {ref['band_025_075']:.4f}: z verifier-committed "
          f"{zp(dm['C met'].mean(), n, ref['band_025_075'], 400):+.2f}; pooled verifier+reviewed C met "
          f"{(dm['C met'].sum() + dt['C met'].sum()) / (n + 400):.4f}, Claim A met "
          f"{(dm['Claim A met'].sum() + dt['Claim A met'].sum()) / (n + 400):.4f}")
    print(f"  guard rows tau1 mean verifier {mine['guard_rows_tau1'].mean():.1f} | reviewed {theirs['guard_rows_tau1'].mean():.1f}")
