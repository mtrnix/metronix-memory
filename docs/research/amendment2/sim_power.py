"""SIMULATED illustration: answer rate at matched in-sample FRR (F3-style), pilot-shaped tables.
III rows carry ONE planted related item (lambda ~ logU(1e-3, 30)); real III rows can carry several."""
from __future__ import annotations
import sys, json
import numpy as np
sys.path.insert(0, ".")
import variant_rho as vr
import invariant as iv
import shape_variant as sv
from synth_table import build

fams = sys.argv[2:] or ["gaussian", "power g=5", "cos d=384", "beta(2,5)"]
seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 8
res = {}
for fam in fams:
    acc = {"rho_PI": [], "rho_plain": [], "rho_CP": [], "gamma": [], "frr10_PI": [], "frr10_plain": [], "frr10_margin": [], "fires_margin": []}
    for seed in range(seeds):
        cat, size, qid, top, ev = build(fam, 100 + seed)
        out = vr.analyse(cat, size, qid, top, ev)
        acc["rho_PI"].append(out["rho"]); acc["rho_plain"].append(out["plain_recalibrated"]["rho"])
        acc["gamma"].append(out["gamma"]); acc["frr10_PI"].append(out["carried_10x"]["frr_variant"])
        acc["frr10_margin"].append(out["carried_10x"]["frr_margin"]); acc["fires_margin"].append(out["fires_margin"])
        # CP statistic at the same gamma, same conformal wrapper and margin matching
        w, m, valid = iv.invariants(top)
        p = iv.conditional_p(iv.shape_sum(w), w, m, out["gamma"])
        s = np.where(valid, -np.log(np.maximum(p, 1e-300)), np.nan)
        ia0 = np.flatnonzero((cat == "I-a") & (size == "N0")); iii0 = np.flatnonzero((cat == "III") & (size == "N0"))
        ia10 = np.flatnonzero((cat == "I-a") & (size == "10x"))
        t = sv.conformal_threshold(s[ia0]); fire = np.nan_to_num(s, nan=-np.inf) > t
        tau = sv.matched_threshold(top[ia0, 0] - top[ia0, 1], int(fire[ia0].sum()))
        fm = int(((top[:, 0] - top[:, 1]) > tau)[iii0].sum())
        acc["rho_CP"].append(fire[iii0].sum() / fm)
        pl = vr.precompute(top)  # plain carried 10x
        st = pl["stat"][:, -1]; tp = sv.conformal_threshold(st[ia0])
        acc["frr10_plain"].append(float((np.nan_to_num(st[ia10], nan=-np.inf) > tp).mean()))
    res[fam] = {k: [round(float(np.mean(v)), 3), round(float(np.std(v)), 3)] for k, v in acc.items()}
    print(fam, json.dumps(res[fam]), flush=True)
json.dump({"seeds": seeds, "results": res}, open("sim_power.json", "w"), indent=1)
