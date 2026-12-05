"""SIMULATED operating characteristics of the proposed FRR confirmation rules.
Held-out: 301 queries x 5 I-a rows, nested N0 < 10x < 100x, one shared finite pool per split.
Part 1 (conditional): thresholds whose population FRR is exactly p* at BOTH 10x and 100x.
Part 2 (with calibration): Sidak inversion on 199x194 dev rows; dev-recalibrated oracle (199x5 dev rows at each
size, dev pool 87,631); Sidak shifted so its mean population FRR is 0.02 or 0.09 (biased methods with calibration noise).
Usage: python sim_oc.py WORLD P_EVAL REPS
"""
import sys, json, numpy as np, world as W
world, P_EVAL, REPS = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
sb, sw = W.fit(world)
rng = np.random.default_rng(abs(hash((world, P_EVAL))) % 2**32 if False else 1000 + "ABS".index(world) * 10 + (P_EVAL > 100000))
NQ, R = 301, 5

def rules(o10, o100):
    corr_conf = (o10 >= 0.025) & (o10 <= 0.080) & (o100 >= 0.025) & (o100 <= 0.080)
    corr_fail = (o10 > 0.080) | (o100 > 0.080)
    pre_pass = (o10 <= 0.075) & (o100 <= 0.090)
    pre_cons = pre_pass & ((o10 < 0.030) | (o100 < 0.030))
    th_pass = (o10 <= 0.075) & (o100 <= 0.075)
    return dict(corr_confirmed=corr_conf, corr_failed=corr_fail, pre_pass=pre_pass, pre_pass_conservative=pre_cons,
                th_pass=th_pass,
                pre10=o10 <= 0.075, pre100=o100 <= 0.090, th10=o10 <= 0.075, th100=o100 <= 0.075,
                corr10=(o10 >= 0.025) & (o10 <= 0.080), corr100=(o100 >= 0.025) & (o100 <= 0.080))

def summarize(o10, o100):
    o10, o100 = np.asarray(o10), np.asarray(o100)
    r = {k: float(v.mean()) for k, v in rules(o10, o100).items()}
    r.update(mean10=float(o10.mean()), sd10=float(o10.std()), mean100=float(o100.mean()), sd100=float(o100.std()),
             q10=np.percentile(o10, [2.5, 50, 97.5]).round(4).tolist(), q100=np.percentile(o100, [2.5, 50, 97.5]).round(4).tolist(),
             corr=float(np.corrcoef(o10, o100)[0, 1]))
    return r

out = {"world": world, "sb": sb, "sw": sw, "P_eval": P_EVAL, "reps": REPS}
# ---------------- Part 1: conditional on population FRR
grid = [0.015, 0.02, 0.025, 0.03, 0.04, 0.05, 0.06, 0.07, 0.075, 0.08, 0.09, 0.10]
T = {p: (W.tau_at(p, 10, sb, sw), W.tau_at(p, 100, sb, sw)) for p in grid}
obs = {p: ([], []) for p in grid}
se_est = {p: ([], []) for p in grid}
for _ in range(REPS):
    b, s10, s100 = W.sample_split(rng, NQ, R, P_EVAL, sb, sw)
    for p, (t10, t100) in T.items():
        f10, f100 = s10 > t10, s100 > t100
        obs[p][0].append(f10.mean()); obs[p][1].append(f100.mean())
        se_est[p][0].append(f10.mean(1).std(ddof=1) / np.sqrt(NQ)); se_est[p][1].append(f100.mean(1).std(ddof=1) / np.sqrt(NQ))
out["conditional"] = {}
for p in grid:
    s = summarize(*obs[p])
    s["mean_clusterSE10"] = float(np.mean(se_est[p][0])); s["mean_clusterSE100"] = float(np.mean(se_est[p][1]))
    # one-sided Wald-type rule 'fail iff obs - 1.96*SE > alpha' (approximates percentile-bootstrap lower bound > alpha)
    lo10 = np.array(obs[p][0]) - 1.96 * np.array(se_est[p][0]); lo100 = np.array(obs[p][1]) - 1.96 * np.array(se_est[p][1])
    s["lb_gt_alpha_any"] = float(np.mean((lo10 > 0.05) | (lo100 > 0.05)))
    out["conditional"][p] = s

# ---------------- Part 2: with calibration noise
pre = [W.sidak_tau(rng, sb, sw) for _ in range(300)]
def mean_pop(delta, m):
    return np.mean([W.frr(t[m] + delta, m, sb, sw) for t in pre])
from scipy import optimize
shift = {}
for target in (0.02, 0.09):
    for m in (10, 100):
        shift[(target, m)] = optimize.brentq(lambda d: mean_pop(d, m) - target, -3, 3)
meth = ["sidak", "oracle_dev", "exact_alpha", "bias_0.02", "bias_0.09", "uncorrected"]
o = {k: ([], []) for k in meth}; popv = {k: ([], []) for k in ["sidak", "oracle_dev"]}
ta = (W.tau_at(0.05, 10, sb, sw), W.tau_at(0.05, 100, sb, sw))
for _ in range(REPS):
    ts = W.sidak_tau(rng, sb, sw)
    _, d10, d100 = W.sample_split(rng, 199, 5, 87631, sb, sw)
    to = (W.conformal(d10), W.conformal(d100))
    thr = {"sidak": (ts[10], ts[100]), "oracle_dev": to, "exact_alpha": ta,
           "bias_0.02": (ts[10] + shift[(0.02, 10)], ts[100] + shift[(0.02, 100)]),
           "bias_0.09": (ts[10] + shift[(0.09, 10)], ts[100] + shift[(0.09, 100)]),
           "uncorrected": (ts[1], ts[1])}
    b, s10, s100 = W.sample_split(rng, NQ, R, P_EVAL, sb, sw)
    for k, (t10, t100) in thr.items():
        o[k][0].append((s10 > t10).mean()); o[k][1].append((s100 > t100).mean())
    for k in popv:
        popv[k][0].append(W.frr(thr[k][0], 10, sb, sw)); popv[k][1].append(W.frr(thr[k][1], 100, sb, sw))
out["calibrated"] = {k: summarize(*o[k]) for k in meth}
for k in popv:
    out["calibrated"][k]["pop10"] = [float(np.mean(popv[k][0])), float(np.std(popv[k][0]))]
    out["calibrated"][k]["pop100"] = [float(np.mean(popv[k][1])), float(np.std(popv[k][1]))]
out["shifts"] = {f"{a}|{m}": v for (a, m), v in shift.items()}
json.dump(out, open(f"oc_{world}_{P_EVAL}.json", "w"), indent=1)
np.savez(f"raw_{world}_{P_EVAL}.npz", **{f"cond|{p}|10": np.array(obs[p][0]) for p in grid}, **{f"cond|{p}|100": np.array(obs[p][1]) for p in grid}, **{f"cal|{k}|10": np.array(o[k][0]) for k in meth}, **{f"cal|{k}|100": np.array(o[k][1]) for k in meth})
print("done", world, P_EVAL)
