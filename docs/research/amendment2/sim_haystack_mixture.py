"""SIMULATED: growth from a pool mixture when foreign haystacks differ within a query.

Query q: mu_q ~ N(0, 0.0288^2), sigma_q = 0.096 exp(N(0, 0.108^2)) (fit of sim_pool_calibration).
Haystack h (198 per query): extra location shift delta_qh ~ N(0, s^2). Pool = mixture of
the 198 haystacks. tau set so FRR at N0 (489) = 0.009 over (q, h). 10x memory = native
haystack h (489) + 9*489 pool-mixture items. Compares the realised 10x FRR with
(a) the homogeneous ceiling 1-(1-0.009)^10, (b) Prop 3 from N0 maxima per (q, h)
[C2-type: 1 - mean a_qh^10], (c) Prop 3 from the pool item tail [C3-type].
"""
import numpy as np
from scipy import stats, optimize
rng = np.random.default_rng(11)
Q, H, N0, SIGMA = 4000, 198, 489, 0.096
mu = rng.normal(0, 0.0288, Q)[:, None]
sig = (SIGMA * np.exp(rng.normal(0, 0.108, Q)))[:, None]
for s in (0.0, 0.010, 0.016, 0.025):
    d = rng.normal(0, s, (Q, H)) if s > 0 else np.zeros((Q, H))
    def parts(t):
        logF = stats.norm.logcdf((t - mu - d) / sig)          # per (q,h)
        Fbar = np.exp(logF).mean(axis=1, keepdims=True)       # pool mixture per q
        return logF, Fbar
    def frr_n0(t):
        logF, _ = parts(t)
        return 1 - np.exp(N0 * logF).mean()
    t = optimize.brentq(lambda x: frr_n0(x) - 0.009, -1, 2)
    logF, Fbar = parts(t)
    real10 = 1 - (np.exp(N0 * logF) * Fbar ** (9 * N0)).mean()
    c2 = 1 - np.exp(10 * N0 * logF).mean()
    c3 = 1 - (Fbar ** (10 * N0)).mean()
    real100 = 1 - (np.exp(N0 * logF) * Fbar ** (99 * N0)).mean()
    c2_100 = 1 - np.exp(100 * N0 * logF).mean()
    print(f"s={s:.3f}: N0 0.009 -> 10x realised {real10:.3f} | ceiling {1-(1-0.009)**10:.3f} | "
          f"Prop3 from N0 maxima {c2:.3f} | from pool tail {c3:.3f} || 100x realised {real100:.3f} "
          f"from N0 maxima {c2_100:.3f} ceiling {1-(1-0.009)**100:.3f}")
