"""SIMULATED: finite pool vs i.i.d. growth, seeds per query, and calibration-set size.

Model (moment-matched to the committed dev I-a s01 spreads, see rows_dependence.json):
query q has Gaussian null item scores N(mu_q, sigma_q^2); mu_q ~ N(0, SD_MU^2),
log sigma_q ~ N(log SIGMA, SD_LOGSIG^2). No real data is used.

S0: fit SD_MU, SD_LOGSIG so that the between-query SD of the N0 and 10x maxima match.
S1: fixed pool (P items per query, memory = 489 native + sample without replacement)
    against the i.i.d. formula; FRR estimator SD with D = 5 and D = 50 draws per query.
S2: corrected top-score threshold for 10x and 100x from three calibration sets
    C1 = 5 N0 maxima per query, C2 = 198 N0 maxima per query, C3 = per-query item-level
    tail of the ~198 * 489 foreign items; rules R-hom (invert the homogeneous bound) and
    R-het (per-query Prop 3). True FRR of the fitted threshold on the query population.
"""

from __future__ import annotations

import json
import sys

import numpy as np
from scipy import optimize, stats

RNG = np.random.default_rng(20261205)
N0 = 489
P = 87_000
SIGMA = 0.096
ALPHA = 0.05
TARGET_SD = {"N0": 0.0435, "10x": 0.0486}  # READ-derived from rows.csv.gz (rows_dependence.json)


def max_iid(mu, sig, n, rng):
    v = 1.0 - rng.random(mu.shape) ** (1.0 / n)  # Beta(1, n): smallest of n uniforms
    return mu + sig * stats.norm.isf(v)


def between_sd(sd_mu, sd_logsig, n, rng, q=40_000, reps=1):
    mu = rng.normal(0, sd_mu, q)
    sig = SIGMA * np.exp(rng.normal(0, sd_logsig, q))
    # expected max per query (Blom-type approx via median of many draws is noisy; use mean of 20)
    m = np.mean([max_iid(mu, sig, n, rng) for _ in range(20)], axis=0)
    return float(m.std())


def fit_model():
    rng = np.random.default_rng(1)

    def loss(x):
        a, b = np.abs(x)
        return (between_sd(a, b, N0, rng) - TARGET_SD["N0"]) ** 2 + (
            between_sd(a, b, 10 * N0, rng) - TARGET_SD["10x"]
        ) ** 2

    best = optimize.minimize(loss, x0=[0.03, 0.1], method="Nelder-Mead", options={"xatol": 1e-3, "fatol": 1e-9, "maxiter": 80})
    a, b = np.abs(best.x)
    return float(a), float(b)


def topk_from_n(mu, sig, n, k, rng):
    """Top-k order statistics of n i.i.d. N(mu, sig^2), per row (n large)."""
    e = rng.exponential(size=(mu.size, k))
    v = np.cumsum(e, axis=1) / n
    return mu[:, None] + sig[:, None] * stats.norm.isf(v)


def p_none_selected(m, pool, n):
    """P(no item among the top m of a pool of size `pool` is in a sample of size n)."""
    m = np.asarray(m)
    out = np.empty(m.shape)
    for i, mm in np.ndenumerate(m):
        idx = np.arange(int(mm))
        out[i] = float(np.prod((pool - n - idx) / (pool - idx))) if mm > 0 else 1.0
    return out


def population(sd_mu, sd_logsig, rng, q):
    return rng.normal(0, sd_mu, q), SIGMA * np.exp(rng.normal(0, sd_logsig, q))


def true_frr(tau, n, mu_pop, sig_pop):
    logf = stats.norm.logcdf((tau - mu_pop) / sig_pop)
    return float(1.0 - np.mean(np.exp(n * logf)))


def s1(sd_mu, sd_logsig, q=199, reps=400):
    rng = np.random.default_rng(2)
    mu_pop, sig_pop = population(sd_mu, sd_logsig, rng, 400_000)
    n = 100 * N0
    # threshold with true FRR 0.05 at 100x (i.i.d. formula)
    tau = optimize.brentq(lambda t: true_frr(t, n, mu_pop, sig_pop) - ALPHA, -1, 2)
    results = {"tau_true_005_at_100x": tau}
    for d in (5, 50):
        est, est_iid = [], []
        for _ in range(reps):
            mu, sig = population(sd_mu, sd_logsig, rng, q)
            top = topk_from_n(mu, sig, P, 400, rng)
            m = (top > tau).sum(axis=1)
            a_native = np.exp(N0 * stats.norm.logcdf((tau - mu) / sig))
            p_q = 1.0 - a_native * p_none_selected(m, P, n - N0)
            est.append(rng.binomial(d, p_q).sum() / (d * q))
            p_iid = 1.0 - np.exp(n * stats.norm.logcdf((tau - mu) / sig))
            est_iid.append(rng.binomial(d, p_iid).sum() / (d * q))
        results[f"D{d}"] = {
            "fixed_pool_mean": float(np.mean(est)),
            "fixed_pool_sd": float(np.std(est)),
            "iid_mean": float(np.mean(est_iid)),
            "iid_sd": float(np.std(est_iid)),
        }
    return results


def matched(null, allowed):
    ordered = np.sort(null)
    cand = np.unique(ordered)
    above = ordered.size - np.searchsorted(ordered, cand, side="right")
    return float(cand[np.argmax(above <= allowed)])


def bisect(fn, lo, hi, it=60):
    """Smallest t (to tolerance) with fn(t) <= 0 for a non-increasing fn."""
    for _ in range(it):
        mid = 0.5 * (lo + hi)
        if fn(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return hi


def s2(sd_mu, sd_logsig, q=199, reps=300):
    rng = np.random.default_rng(3)
    mu_pop, sig_pop = population(sd_mu, sd_logsig, rng, 400_000)
    out = {}
    for factor in (1, 10, 100):
        n = factor * N0
        alpha0 = 1.0 - (1.0 - ALPHA) ** (1.0 / factor)
        recs = {k: [] for k in ("C1_hom", "C2_hom", "C2_het", "C3_het", "C1_uncorrected")}
        for _ in range(reps):
            mu, sig = population(sd_mu, sd_logsig, rng, q)
            maxima5 = max_iid(np.repeat(mu, 5), np.repeat(sig, 5), N0, rng).reshape(q, 5)
            maxima198 = max_iid(np.repeat(mu, 198), np.repeat(sig, 198), N0, rng).reshape(q, 198)
            items = topk_from_n(mu, sig, 198 * N0, 600, rng)  # C3 tail
            n_items = 198 * N0
            t1 = matched(maxima5.ravel(), int(np.floor(alpha0 * maxima5.size)))
            t2 = matched(maxima198.ravel(), int(np.floor(alpha0 * maxima198.size)))
            t_unc = matched(maxima5.ravel(), int(np.floor(ALPHA * maxima5.size)))

            def het_c2(t):
                a = (maxima198 <= t).mean(axis=1)
                return 1.0 - np.mean(a ** factor) - ALPHA

            def het_c3(t):
                m = (items > t).sum(axis=1)
                f = 1.0 - m / n_items
                return 1.0 - np.mean(f ** n) - ALPHA

            t_het2 = bisect(het_c2, mu.min(), mu.max() + 10 * SIGMA)
            t_het3 = bisect(het_c3, mu.min(), mu.max() + 10 * SIGMA)
            recs["C1_hom"].append(true_frr(t1, n, mu_pop, sig_pop))
            recs["C2_hom"].append(true_frr(t2, n, mu_pop, sig_pop))
            recs["C2_het"].append(true_frr(t_het2, n, mu_pop, sig_pop))
            recs["C3_het"].append(true_frr(t_het3, n, mu_pop, sig_pop))
            recs["C1_uncorrected"].append(true_frr(t_unc, n, mu_pop, sig_pop))
        out[f"{factor}x"] = {
            "alpha0": alpha0,
            **{
                k: {
                    "mean": float(np.mean(v)),
                    "p05": float(np.percentile(v, 5)),
                    "p95": float(np.percentile(v, 95)),
                }
                for k, v in recs.items()
            },
        }
    return out


def main():
    sd_mu, sd_logsig = fit_model()
    rng = np.random.default_rng(9)
    check = {
        "N0": between_sd(sd_mu, sd_logsig, N0, rng),
        "10x": between_sd(sd_mu, sd_logsig, 10 * N0, rng),
    }
    res = {"fit": {"sd_mu": sd_mu, "sd_logsig": sd_logsig, "between_sd_check": check}}
    res["S1"] = s1(sd_mu, sd_logsig)
    res["S2"] = s2(sd_mu, sd_logsig)
    json.dump(res, sys.stdout, indent=2)


if __name__ == "__main__":
    main()
