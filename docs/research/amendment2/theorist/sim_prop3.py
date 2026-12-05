"""SIMULATED checks of Proposition 3 for an N-corrected top-score threshold.
No real data. Seeds fixed. Run: .venv/bin/python sim_prop3.py
"""
import numpy as np
from scipy import special, stats, optimize

RNG = np.random.default_rng(20261205)
ALPHA = 0.05
MS = (10, 100)

def logPhi(z):
    return special.log_ndtr(z)

def max_normal(n, size, rng):
    """Max of n iid N(0,1), exact via inverse CDF, stable for large n."""
    u = rng.random(size)
    eps = -np.expm1(np.log(u) / n)          # 1 - u^(1/n)
    return -special.ndtri(eps)

def sidak(alpha, m):
    return 1 - (1 - alpha) ** (1 / m)

# ---------------------------------------------------------------- Part 1
print("== Part 1: formula vs Monte Carlo, Gaussian nulls, N0=500, alpha=0.05 ==")
N0 = 500
Q = 400_000
mu = RNG.normal(0, 0.5, Q)
sc = np.exp(RNG.uniform(-0.5, 0.5, Q))
pops = {"homogeneous": (np.zeros(Q), np.ones(Q)), "heterogeneous(Step1)": (mu, sc)}
for name, (mq, sq) in pops.items():
    def loga(t):                      # log a_q(t) = N0 log Phi((t-mu)/s)
        return N0 * logPhi((t - mq) / sq)
    def frr(t, m):
        return 1 - np.mean(np.exp(m * loga(t)))
    t1 = optimize.brentq(lambda t: frr(t, 1) - ALPHA, -5, 10)
    print(f"{name}: tau_1 = {t1:.4f}")
    for m in MS:
        am = sidak(ALPHA, m)
        tm = optimize.brentq(lambda t: frr(t, 1) - am, -5, 12)
        to = optimize.brentq(lambda t: frr(t, m) - ALPHA, -5, 12)   # oracle at N
        # Monte Carlo: one fresh memory of m*N0 items per query (exact max sampling)
        mx = mq + sq * max_normal(m * N0, Q, RNG)
        mc_u, mc_c = np.mean(mx > t1), np.mean(mx > tm)
        f_u, f_c = frr(t1, m), frr(tm, m)
        se_u, se_c = np.sqrt(f_u*(1-f_u)/Q), np.sqrt(f_c*(1-f_c)/Q)
        print(f"  m={m:3d}: uncorrected FRR formula {f_u:.4f} MC {mc_u:.4f} (z {(mc_u-f_u)/se_u:+.2f}); "
              f"ceiling {1-(1-ALPHA)**m:.4f}")
        print(f"         Sidak alpha_m={am:.6f} tau_m={tm:.4f}: FRR formula {f_c:.4f} MC {mc_c:.4f} (z {(mc_c-f_c)/se_c:+.2f}); "
              f"bounds [{am:.5f}, {ALPHA}] ; oracle tau_N={to:.4f} (tau_1 <= oracle <= Sidak: {t1 <= to <= tm})")

# ---------------------------------------------------------------- Part 2
print("\n== Part 2: estimation error of the N0 quantile (i.i.d. rows, homogeneous) ==")
print("tau_hat = j-th largest of n calibration maxima, j = floor((n+1)*alpha_m); true N0 rate U ~ Beta(j, n+1-j)")
for n in (199, 995, 38_606):
    for m in MS:
        am = sidak(ALPHA, m)
        j = int(np.floor((n + 1) * am))
        if j == 0:
            print(f"  n={n:6d} m={m:3d}: (n+1)*alpha_m = {(n+1)*am:.3f} < 1 -> no finite threshold (never fires); need n >= {int(np.ceil(1/am))-1}")
            continue
        mean_frr = 1 - np.exp(np.sum(np.log((n + 1 - j + np.arange(m)) / (n + 1 + np.arange(m)))))
        lo, hi = stats.beta.ppf([0.025, 0.975], j, n + 1 - j)
        # MC check of the mean
        reps = 20_000 if n < 10_000 else 2_000
        U = stats.beta.rvs(j, n + 1 - j, size=reps, random_state=RNG)
        # brute-force check on a subset: sample n uniforms, take j-th largest
        B = 2000 if n < 10_000 else 300
        uu = RNG.random((B, n))
        tj = -np.sort(-uu, axis=1)[:, j - 1]
        Ubf = 1 - tj
        print(f"  n={n:6d} m={m:3d}: j={j:3d}, E[U]={j/(n+1):.5f} (alpha_m {am:.5f}); E[FRR_m] exact {mean_frr:.4f}, "
              f"MC {np.mean(1-(1-U)**m):.4f}, brute {np.mean(1-(1-Ubf)**m):.4f}; 95% range of FRR_m "
              f"[{1-(1-lo)**m:.4f}, {1-(1-hi)**m:.4f}]")
