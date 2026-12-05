"""SIMULATED: a two-parameter 'dev-like' heterogeneous null model, fitted to two READ-derived
dev statistics (ICC of s01 at N0 = 0.563; FRR10x/ceiling = 0.701 at alpha0 = 0.05), then used to
(a) check the shape of the drift ratio at other levels, (b) predict uncorrected / Sidak-corrected /
oracle FRR at 10x and 100x, (c) simulate calibration on 199 dev-like queries and confirmation on
301 fresh queries with a finite shared pool.  Model (scores in units of the item SD):
  item in haystack h of query q ~ N(mu_q + w_qh, 1); mu_q ~ N(0, sb^2); w_qh ~ N(0, sw^2)
  pool item for q ~ N(mu_q, 1 + sw^2) (pool = union of haystacks); N0 = 490.
Row (q,h) no-fire at m: Phi(t-mu-w)^N0 * Phi((t-mu)/sqrt(1+sw^2))^((m-1)N0).
"""
import numpy as np
from scipy import special, optimize

rng = np.random.default_rng(7)
N0, ALPHA = 490, 0.05
logPhi = special.log_ndtr
Z1, Z2 = rng.standard_normal(300_000), rng.standard_normal(300_000)

def max_normal(n, size):
    u = rng.random(size)
    return -special.ndtri(-np.expm1(np.log(u) / n))

M = max_normal(N0, 2_000_000)
varM = M.var()

def frr(t, m, sb, sw, z1=Z1, z2=Z2):
    mu, w = sb * z1, sw * z2
    lg = N0 * logPhi(t - mu - w) + (m - 1) * N0 * logPhi((t - mu) / np.sqrt(1 + sw**2))
    return 1 - np.mean(np.exp(lg))

def tau_at(level, m, sb, sw):
    return optimize.brentq(lambda t: frr(t, m, sb, sw) - level, -3, 12)

def ratio(a0, sb, sw, m=10.0111):
    t = tau_at(a0, 1, sb, sw)
    return frr(t, m, sb, sw) / (1 - (1 - a0) ** 10)

# Two fits to the READ-derived dev statistics (the data cannot tell them apart):
#  A: query-level heterogeneity only (sw = 0), sb fitted to ratio(0.05) = 0.701; ignores ICC
#  B: ICC = sb^2/(sb^2+sw^2+varM) = 0.563 and ratio(0.05) = 0.701 (larger-sb root)
ICC, R05 = 0.563, 0.701
def sw_of(sb):
    return np.sqrt(max(sb**2 * (1 - ICC) / ICC - varM, 0.0))
import sys
branch = sys.argv[1] if len(sys.argv) > 1 else "A"
if branch == "A":
    sw = 0.0
    sb = optimize.brentq(lambda s: ratio(0.05, s, 0.0) - R05, 0.2, 1.0)
else:
    sb = optimize.brentq(lambda s: ratio(0.05, s, sw_of(s)) - R05, 0.75, 1.2)
    sw = sw_of(sb)
print(f"branch {branch}: varM={varM:.4f} (sd of max of {N0} normals {np.sqrt(varM):.4f}); fitted sb={sb:.4f}, sw={sw:.4f}, "
      f"implied ICC {sb**2/(sb**2+sw**2+varM):.3f}")
print("drift ratio FRR10x/ceiling by alpha0: model vs dev (READ-derived, pilot_drift.py)")
dev = {0.005: (0.0342, 0.696), 0.009: (0.0905, 1.041), 0.02: (0.1307, 0.711), 0.05: (0.2824, 0.701), 0.10: (0.4372, 0.669), 0.20: (0.6231, 0.698)}
for a0, (obs, r) in dev.items():
    t = tau_at(a0, 1, sb, sw)
    f10 = frr(t, 10.0111, sb, sw)
    print(f"  alpha0={a0:.3f}: model FRR10x {f10:.4f} ratio {f10/(1-(1-a0)**10):.3f} | dev FRR10x {obs:.4f} ratio {r:.3f}")

print("\nPopulation predictions under the fitted dev-like model (alpha = 0.05)")
t1 = tau_at(ALPHA, 1, sb, sw)
res = {}
for m in (10, 100):
    am = 1 - (1 - ALPHA) ** (1 / m)
    tm = tau_at(am, 1, sb, sw)
    to = tau_at(ALPHA, m, sb, sw)
    res[m] = (tm, to)
    print(f"  m={m:3d}: uncorrected FRR {frr(t1, m, sb, sw):.4f} (ceiling {1-(1-ALPHA)**m:.4f}); "
          f"Sidak FRR {frr(tm, m, sb, sw):.4f} (tau_m - tau_1 = {tm-t1:.3f}); oracle tau_N - tau_1 = {to-t1:.3f}")
# also the no-heterogeneity-within-query variant: row-only Jensen (treat rows as independent units)
def frr_rowonly(t, m):
    mu, w = sb * Z1, sw * Z2
    return 1 - np.mean(np.exp(m * N0 * logPhi(t - mu - w)))
for m in (10, 100):
    am = 1 - (1 - ALPHA) ** (1 / m)
    tm = tau_at(am, 1, sb, sw)
    print(f"  [row-as-unit formula, ignores pooled additions] m={m}: uncorrected {frr_rowonly(t1, m):.4f}, Sidak {frr_rowonly(tm, m):.4f}")

# ------------------------------------------------ calibration transfer + confirmation sampling
print("\nCalibration on 199 dev-like queries x R rows (pooled empirical quantile at level alpha_m,"
      " j = floor((n+1)alpha_m)), confirmation on 301 fresh queries x 5 rows, finite pool")
P_ITEMS = 87_631
def calibrate(R, level):
    mu = sb * rng.standard_normal((199, 1))
    w = sw * rng.standard_normal((199, R))
    s = (mu + w + max_normal(N0, (199, R))).ravel()
    n = s.size
    j = int(np.floor((n + 1) * level))
    if j < 1:
        return np.inf
    return np.partition(s, n - j)[n - j]          # j-th largest

def confirm(t, m, nq=301, rows=5, pool=P_ITEMS):
    mu = sb * rng.standard_normal(nq)
    w = sw * rng.standard_normal((nq, rows))
    hay_fire = rng.random((nq, rows)) > np.exp(N0 * logPhi(t - mu[:, None] - w))
    if m == 1:
        return hay_fire.mean(), None
    n_add = int(round((m - 1) * N0))
    p_pool = -np.expm1(logPhi((t - mu) / np.sqrt(1 + sw**2)) * 1.0)   # per-item exceedance in pool
    K = rng.binomial(pool, p_pool)                                   # pool items above t, per query
    inc = rng.hypergeometric(np.broadcast_to(K[:, None], (nq, rows)),
                             np.broadcast_to((pool - K)[:, None], (nq, rows)), n_add)
    fire = hay_fire | (inc > 0)
    return fire.mean(), fire

B = 1000
for R in (5, 194):
    for m in (10, 100):
        am = 1 - (1 - ALPHA) ** (1 / m)
        pop, obs, n0obs = [], [], []
        for b in range(B):
            t = calibrate(R, am)
            if not np.isfinite(t):
                break
            pop.append(frr(t, m, sb, sw, Z1[:40000], Z2[:40000]))
            o, _ = confirm(t, m)
            obs.append(o)
            n0obs.append(confirm(t, 1)[0])
        if not pop:
            print(f"  R={R:3d} m={m:3d}: n={199*R} rows, (n+1)alpha_m<1 -> threshold infinite")
            continue
        pop, obs, n0obs = map(np.asarray, (pop, obs, n0obs))
        q = lambda x: np.percentile(x, [2.5, 50, 97.5])
        print(f"  R={R:3d} m={m:3d}: population FRR given tau_hat: mean {pop.mean():.4f}, 95% {q(pop)[[0,2]].round(4)}; "
              f"observed on 301x5: mean {obs.mean():.4f}, 95% {q(obs)[[0,2]].round(4)}; P(obs>0.05) {np.mean(obs>0.05):.2f}, "
              f"P(obs>0.075) {np.mean(obs>0.075):.3f}, P(obs>0.10) {np.mean(obs>0.10):.3f}; N0 rate of tau_hat on test mean {n0obs.mean():.5f}")

# within-query dependence at 100x induced by the shared finite pool
t = tau_at(1 - (1 - ALPHA) ** 0.01, 1, sb, sw)
_, fire = confirm(t, 100, nq=200_000)
rowc = np.corrcoef(fire[:, 0], fire[:, 1])[0, 1]
print(f"\nWithin-query correlation of fire indicators at 100x (Sidak tau, f = {99*N0/P_ITEMS:.3f}): {rowc:.3f}; "
      f"design effect for 5 rows ~ {1+4*rowc:.2f}")
_, fire = confirm(tau_at(1 - (1 - ALPHA) ** 0.1, 1, sb, sw), 10, nq=200_000)
print(f"Same at 10x (f = {9*N0/P_ITEMS:.3f}): corr {np.corrcoef(fire[:,0], fire[:,1])[0,1]:.3f}")
