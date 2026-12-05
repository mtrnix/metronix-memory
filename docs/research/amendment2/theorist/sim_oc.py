"""SIMULATED operating characteristics of candidate confirmation rules for the Sidak-corrected
threshold, under the dev-like model (branch A or B from sim_devlike.py) with and without an A1
violation (pool hotter than the N0 haystacks by intensity factor kappa).
Calibration: 199 queries x 194 rows (pooled empirical quantile at alpha_m).
Confirmation: 301 fresh queries x 5 rows, finite pool P = 87,631, cluster bootstrap over queries (1,000).
Rules at size m:  R1 point > 1.5*alpha ;  R2 point > 1.5*alpha AND bootstrap 2.5% bound > alpha ;
                  R3 bootstrap 2.5% bound > alpha.
"""
import sys
import numpy as np
from scipy import special, optimize
src = open("sim_devlike.py").read()
head = src.split('print("\\nPopulation predictions')[0]
sys.argv = ["x", sys.argv[1]]
exec(head)
P_ITEMS, NQ, ROWS, BOOT, REPS = 87_631, 301, 5, 1000, 600

def frr_k(t, m, kappa, z1=Z1[:60000], z2=Z2[:60000]):
    mu, w = sb * z1, sw * z2
    lp = logPhi((t - mu) / np.sqrt(1 + sw**2))
    lg = N0 * logPhi(t - mu - w) + (m - 1) * N0 * np.log1p(-np.minimum(kappa * -np.expm1(lp), 1 - 1e-12))
    return 1 - np.mean(np.exp(lg))

def calibrate(level):
    mu = sb * rng.standard_normal((199, 1))
    w = sw * rng.standard_normal((199, 194))
    s = (mu + w + max_normal(N0, (199, 194))).ravel()
    j = int(np.floor((s.size + 1) * level))
    return np.partition(s, s.size - j)[s.size - j]

def confirm_counts(t, m, kappa):
    mu = sb * rng.standard_normal(NQ)
    w = sw * rng.standard_normal((NQ, ROWS))
    hay = rng.random((NQ, ROWS)) > np.exp(N0 * logPhi(t - mu[:, None] - w))
    p_pool = np.minimum(kappa * -np.expm1(logPhi((t - mu) / np.sqrt(1 + sw**2))), 1.0)
    K = rng.binomial(P_ITEMS, p_pool)
    inc = rng.hypergeometric(np.broadcast_to(K[:, None], (NQ, ROWS)),
                             np.broadcast_to((P_ITEMS - K)[:, None], (NQ, ROWS)), int((m - 1) * N0))
    return (hay | (inc > 0)).sum(axis=1)          # fires per query (of 5)

for m in (10, 100):
    am = 1 - (1 - ALPHA) ** (1 / m)
    t_ref = tau_at(am, 1, sb, sw)
    for target in (None, 0.075, 0.10):
        kappa = 1.0 if target is None else optimize.brentq(lambda k: frr_k(t_ref, m, k) - target, 1.0, 50.0)
        r1 = r2 = r3 = 0; obs_all = []
        for _ in range(REPS):
            t = calibrate(am)
            c = confirm_counts(t, m, kappa)
            obs = c.sum() / (NQ * ROWS); obs_all.append(obs)
            idx = rng.integers(0, NQ, (BOOT, NQ))
            bs = c[idx].sum(axis=1) / (NQ * ROWS)
            lo = np.percentile(bs, 2.5)
            r1 += obs > 1.5 * ALPHA; r2 += (obs > 1.5 * ALPHA) and (lo > ALPHA); r3 += lo > ALPHA
        lab = "Prop 3 holds (kappa=1)" if target is None else f"A1 violated, pop FRR {target} at tau_ref (kappa={kappa:.2f})"
        print(f"branch {sys.argv[1]} m={m:3d} {lab:48s}: mean obs {np.mean(obs_all):.4f}; P(fail) R1 {r1/REPS:.3f} R2 {r2/REPS:.3f} R3 {r3/REPS:.3f}")
