"""SIMULATED world for the statistics critique (scores in item-SD units).
item in haystack h of query q ~ N(mu_q + w_qh, 1), mu_q ~ N(0, sb^2), w_qh ~ N(0, sw^2);
growth pool item for q ~ N(mu_q, 1 + sw^2) (mixture of haystacks), finite pool of P items, one pool per split.
Memory of size m*N0 = base haystack (N0 items) + each pool item included w.p. f_m = (m-1)N0/P, nested 10x in 100x.
Fits follow the dev-like model of theorist/sim_devlike.py (READ-derived targets: ICC of s01 at N0 0.563, FRR10x/ceiling 0.701
at alpha0 0.05; stress world W_S fits the pilot point 0.009 -> 0.0905 instead).
"""
import numpy as np
from scipy import special, optimize
N0, ALPHA = 490, 0.05
logPhi = special.log_ndtr
_r = np.random.default_rng(12345)
_GH_x, _GH_w = np.polynomial.hermite_e.hermegauss(64); _GH_w = _GH_w / _GH_w.sum()

def max_normal(rng, n, size):
    u = rng.random(size)
    return -special.ndtri(-np.expm1(np.log(u) / n))

varM = max_normal(_r, N0, 2_000_000).var()

def frr(t, m, sb, sw):
    """population FRR of 'fire iff s(1) > t' at size m (nested, pool = mixture), 2-D Gauss-Hermite"""
    mu = sb * _GH_x[:, None]; w = sw * _GH_x[None, :]
    lg = N0 * logPhi(t - mu - w) + (m - 1) * N0 * logPhi((t - mu) / np.sqrt(1 + sw**2))
    return float(1 - (_GH_w[:, None] * _GH_w[None, :] * np.exp(lg)).sum())

def tau_at(level, m, sb, sw):
    return optimize.brentq(lambda t: frr(t, m, sb, sw) - level, -5, 15)

def fit(kind):
    ICC = 0.563
    sw_of = lambda sb: np.sqrt(max(sb**2 * (1 - ICC) / ICC - varM, 0.0))
    def ratio(a0, sb, sw, m=10.0111):
        t = tau_at(a0, 1, sb, sw); return frr(t, m, sb, sw) / (1 - (1 - a0) ** 10)
    if kind == "A":     # query-level heterogeneity only
        return optimize.brentq(lambda s: ratio(0.05, s, 0.0) - 0.701, 0.2, 1.0), 0.0
    if kind == "B":     # ICC + drift ratio
        sb = optimize.brentq(lambda s: ratio(0.05, s, sw_of(s)) - 0.701, 0.75, 1.2); return sb, sw_of(sb)
    if kind == "S":     # stress: ICC + pilot point (0.009 -> 0.0905 at 10x), mixture growth strong
        def g(s):
            sw = sw_of(s); t = tau_at(0.009, 1, s, sw); return frr(t, 10.0111, s, sw) - 0.0905
        sb = optimize.brentq(g, 0.45, 2.0); return sb, sw_of(sb)

def pool_top(rng, mu, sp, P, L):
    """top-L order statistics of P iid N(mu, sp^2) items, per query (rows of mu)"""
    G = np.cumsum(rng.standard_exponential((mu.size, L)), axis=1)
    return mu[:, None] - sp * special.ndtri(np.minimum(G / P, 0.5))

def sample_split(rng, nq, rows, P, sb, sw, L=700):
    """returns s(1) at N0, 10x, 100x for nq x rows I-a memories (nested), one pool per split"""
    mu = sb * rng.standard_normal(nq)
    w = sw * rng.standard_normal((nq, rows))
    base = mu[:, None] + w + max_normal(rng, N0, (nq, rows))
    top = pool_top(rng, mu, np.sqrt(1 + sw**2), P, L)
    f10, f100 = 9 * N0 / P, 99 * N0 / P
    i100 = rng.geometric(f100, (nq, rows)) - 1
    same = rng.random((nq, rows)) < f10 / f100
    i10 = np.where(same, i100, i100 + rng.geometric(f10, (nq, rows)))
    q = np.arange(nq)[:, None]
    s10 = np.maximum(base, top[q, np.minimum(i10, L - 1)])
    s100 = np.maximum(base, top[q, np.minimum(i100, L - 1)])
    return base, s10, s100

def sidak_tau(rng, sb, sw, nq=199, R=194, alpha=ALPHA):
    mu = sb * rng.standard_normal((nq, 1)); w = sw * rng.standard_normal((nq, R))
    s = (mu + w + max_normal(rng, N0, (nq, R))).ravel(); n = s.size
    out = {}
    for m in (1, 10, 100):
        j = int(np.floor((n + 1) * (1 - (1 - alpha) ** (1 / m))))
        out[m] = np.partition(s, n - j)[n - j]
    return out

def conformal(x, alpha=ALPHA):
    x = np.sort(np.ravel(x)); n = x.size; k = int(np.ceil((n + 1) * (1 - alpha)))
    return x[min(k, n) - 1]
