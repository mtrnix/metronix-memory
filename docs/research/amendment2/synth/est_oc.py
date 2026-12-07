"""SIMULATED (v3: POOL_U uses the exact leave-one-out hypergeometric non-fire probability): operating characteristics of estimator x tolerance pairs, in the worlds of the statistics review.
World (statcritic/world.py): item in haystack h of query q ~ N(mu_q + w_qh, 1); growth from the pool mixture
N(mu_q, 1+sw^2) (the 8.1 protocol); nested N0 < 10x < 100x; one finite pool per split.
Calibration: 199 dev queries x 194 foreign haystacks at N0 = 490, top-21 per row (exact order statistics).
Estimators: UNC (conformal at alpha), SIDAK (conformal at alpha_m), POOL (nonparametric Prop 3 with the
protocol's growth law: FRR(t;m) = 1 - mean_j 1{s1_j<=t} exp(-(m-1) N0 pbar_q(t)), pbar_q from top-21 counts),
SHIFT (correction design's P3-shift, methods2.ANCHOR-mixlocal), DIRECT (methods2.MIX-local), ORACLE_DEV.
Truth: population FRR by 2-D quadrature (world.frr). Held-out: 301 x 5 rows, pool P_EVAL.
Usage: python est_oc.py WORLD REPS P_EVAL SEED
"""
import sys, json, numpy as np
from scipy import special
sys.path.insert(0, "docs/research/amendment2/statcritic")
sys.path.insert(0, "docs/research/amendment2")
import world as W
from methods2 import Cal, solve, conformal_upper, alpha_m

WORLD, REPS, P_EVAL, SEED = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
ALPHA, N0, NQ_DEV, R_DEV, L = 0.05, W.N0, 199, 194, 21
sb, sw = W.fit(WORLD)
rng = np.random.default_rng(SEED)

def cal_rows():
    mu = sb * rng.standard_normal((NQ_DEV, 1)); w = sw * rng.standard_normal((NQ_DEV, R_DEV))
    E = rng.standard_exponential((NQ_DEV, R_DEV, L)); G = np.cumsum(E, axis=2)
    S = G[..., -1] + rng.gamma(N0 + 1 - L, size=(NQ_DEV, R_DEV))
    z = -special.ndtri(G / S[..., None])            # top-21 of N0 iid N(0,1), descending
    top = (mu[..., None] + w[..., None] + z).reshape(-1, L)
    q = np.repeat(np.arange(NQ_DEV), R_DEV)
    return top, q

def pool_est(top, q, ms, unbiased=False):
    s1 = top[:, 0]; nq = q.max() + 1; n_q = R_DEV * N0
    def frr(t, m):
        K = np.bincount(q, (top > t).sum(1), minlength=nq)
        d = (m - 1) * N0
        b = np.array([np.prod(1 - d / (n_q - N0 - np.arange(k))) if k else 1.0 for k in K]) if unbiased else np.exp(-d * K / n_q)
        return 1 - np.mean((s1 <= t) * b[q])
    lo, hi = s1.min() - 1, s1.max() + 5
    return {m: solve(lambda t: frr(t, m), ALPHA, lo, hi) for m in ms}

def estimators(top, q):
    c = Cal(top, q); out = {}
    t0 = conformal_upper(c.s1, ALPHA)
    ml1 = solve(lambda t: c.frr_mix(t, 1, c.lam_loc), ALPHA, c.lo, c.hi)
    pe = pool_est(top, q, (10, 100)); pu = pool_est(top, q, (10, 100), unbiased=True)
    for m in (10, 100):
        ml = solve(lambda t: c.frr_mix(t, m, c.lam_loc), ALPHA, c.lo, c.hi)
        out[("UNC", m)] = t0
        out[("SIDAK", m)] = conformal_upper(c.s1, alpha_m(ALPHA, m))
        out[("POOL", m)] = pe[m]
        out[("POOL_U", m)] = pu[m]
        out[("SHIFT", m)] = t0 + (ml - ml1)
        out[("DIRECT", m)] = ml
    return out

METH = ["UNC", "SIDAK", "POOL", "POOL_U", "SHIFT", "DIRECT", "ORACLE_DEV"]
pop = {k: {10: [], 100: []} for k in METH}; obs = {k: {10: [], 100: []} for k in METH}
for r in range(REPS):
    top, q = cal_rows(); th = estimators(top, q)
    _, d10, d100 = W.sample_split(rng, 199, 5, 87631, sb, sw)
    th[("ORACLE_DEV", 10)] = W.conformal(d10); th[("ORACLE_DEV", 100)] = W.conformal(d100)
    _, s10, s100 = W.sample_split(rng, 301, 5, P_EVAL, sb, sw)
    for k in METH:
        for m, s in ((10, s10), (100, s100)):
            t = th[(k, m)]
            pop[k][m].append(W.frr(t, m, sb, sw)); obs[k][m].append(float((s > t).mean()))

def rate(a): return float(np.mean(a))
res = {"world": WORLD, "sb": sb, "sw": sw, "reps": REPS, "P_eval": P_EVAL, "seed": SEED, "methods": {}}
for k in METH:
    p10, p100 = np.array(pop[k][10]), np.array(pop[k][100]); o10, o100 = np.array(obs[k][10]), np.array(obs[k][100])
    rules = {
        "band_025_080": rate((o10 >= .025) & (o10 <= .080) & (o100 >= .025) & (o100 <= .080)),
        "band_025_075": rate((o10 >= .025) & (o10 <= .075) & (o100 >= .025) & (o100 <= .075)),
        "band_030_075": rate((o10 >= .030) & (o10 <= .075) & (o100 >= .030) & (o100 <= .075)),
        "onesided_075": rate((o10 <= .075) & (o100 <= .075)),
        "fail_gt_080": rate((o10 > .080) | (o100 > .080)),
        "fail_gt_075": rate((o10 > .075) | (o100 > .075)),
        "below_025_any": rate((o10 < .025) | (o100 < .025)),
    }
    res["methods"][k] = {"pop10": [rate(p10), float(p10.std())], "pop100": [rate(p100), float(p100.std())],
                         "obs10": [rate(o10), float(o10.std())], "obs100": [rate(o100), float(o100.std())], **rules}
json.dump(res, open(f"docs/research/amendment2/synth/est_oc_{WORLD}_{P_EVAL}.json", "w"), indent=1)
print(f"world {WORLD} sb {sb:.3f} sw {sw:.3f} reps {REPS} P {P_EVAL}")
for k, v in res["methods"].items():
    print(f"{k:11s} pop10 {v['pop10'][0]:.4f}±{v['pop10'][1]:.4f} pop100 {v['pop100'][0]:.4f}±{v['pop100'][1]:.4f} | "
          f"[.025,.080] {v['band_025_080']:.3f} [.025,.075] {v['band_025_075']:.3f} [.030,.075] {v['band_030_075']:.3f} "
          f"<=.075 {v['onesided_075']:.3f} | fail>.080 {v['fail_gt_080']:.3f} below.025 {v['below_025_any']:.3f}")
