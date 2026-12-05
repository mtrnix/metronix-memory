"""SIMULATED: noise of the held-out FRR of a Prop-3-corrected top-score threshold.

Generative model of the N0 null maximum per (query, foreign memory), fitted to DEVELOPMENT
bge-small rows (dev_structure.py): block max ~ GEV(mu_q, sigma, xi), mu_q ~ Normal(m0, sd_b).
Max over m independent blocks ~ G^m (Prop 3 premise A1).

Calibration: 199 dev queries x n_b blocks. Evaluation: 301 held-out queries x 5 rows.
Corrections:
  H: tau_m = pooled quantile at level (1-a)^(1/m) (smallest value with <= floor(n*(1-(1-a)^(1/m))) above)
  P: tau_m = smallest tau with 1 - mean_q C(n_q - e_q, m)/C(n_q, m) <= a (U-statistic plug-in of Prop 3)
  U: tau_0 (H at m = 1), carried unchanged.
"""
import math, sys, json
import numpy as np
from scipy import special, stats

GAMMA = 0.5772156649

def gev_cdf(x, mu, sigma, xi):
    if xi == 0:
        return np.exp(-np.exp(-(x - mu) / sigma))
    t = 1 + xi * (x - mu) / sigma
    t = np.maximum(t, 0.0)
    with np.errstate(divide="ignore"):
        out = np.exp(-np.power(t, -1 / xi, where=t > 0, out=np.full_like(t, np.inf if xi < 0 else 0.0)))
    out = np.where(t <= 0, 1.0 if xi < 0 else 0.0, out)
    return out

def gev_sample(rng, mu, sigma, xi, size):
    u = rng.random(size)
    e = -np.log(u)
    if xi == 0:
        return mu - sigma * np.log(e)
    return mu + sigma * (np.power(e, -xi) - 1) / xi

def gev_sd(sigma, xi):
    if xi == 0:
        return sigma * math.pi / math.sqrt(6)
    g1, g2 = special.gamma(1 - xi), special.gamma(1 - 2 * xi)
    return sigma * math.sqrt(g2 - g1 ** 2) / abs(xi)

def gev_mean_offset(sigma, xi):
    if xi == 0:
        return sigma * GAMMA
    return sigma * (special.gamma(1 - xi) - 1) / xi

GH_X, GH_W = np.polynomial.hermite_e.hermegauss(120)
GH_W = GH_W / GH_W.sum()

def true_frr(tau, m, model):
    mu = model["m0"] + model["sd_b"] * GH_X
    a = gev_cdf(np.full_like(mu, tau), mu, model["sigma"], model["xi"])
    return float(1 - np.sum(GH_W * a ** m))

def matched(values, allowed):
    o = np.sort(values)
    cand = np.unique(o)
    above = o.size - np.searchsorted(o, cand, side="right")
    return float(cand[np.argmax(above <= allowed)])

def h_tau(cal, a, m):
    flat = cal.ravel()
    return matched(flat, math.floor(flat.size * (1 - (1 - a) ** (1 / m))))

def ustat_nonfire(n, e, m):
    # C(n-e, m) / C(n, m) = prod_{i<e} (n-m-i)/(n-i); 0 if n-e < m
    e = np.asarray(e)
    out = np.ones_like(e, dtype=float)
    maxe = int(e.max()) if e.size else 0
    for i in range(maxe):
        f = max(n - m - i, 0) / (n - i)
        out = np.where(e > i, out * f, out)
    return out

def p_frr_hat(cal, tau, m):
    n = cal.shape[1]
    e = (cal > tau).sum(axis=1)
    return float(1 - ustat_nonfire(n, e, m).mean())

def p_tau(cal, a, m):
    cand = np.unique(cal.ravel())
    lo, hi = 0, cand.size - 1   # frr_hat decreasing in tau
    while lo < hi:
        mid = (lo + hi) // 2
        if p_frr_hat(cal, cand[mid], m) <= a:
            hi = mid
        else:
            lo = mid + 1
    return float(cand[lo])

def run(model, a=0.05, reps=1000, n_cal_q=199, n_b=194, n_ho_q=301, rows=5, m_eff100=100.0, seed=1):
    rng = np.random.default_rng(seed)
    res = {k: [] for k in ("H10", "H100", "P10", "P100", "U10", "U100", "oH10", "oH100", "oP10", "oP100",
                           "oU10", "oU100", "predU10", "predU100", "H1", "oH1")}
    for _ in range(reps):
        mu_c = model["m0"] + model["sd_b"] * rng.standard_normal(n_cal_q)
        cal = gev_sample(rng, mu_c[:, None], model["sigma"], model["xi"], (n_cal_q, n_b))
        taus = {"H1": h_tau(cal, a, 1), "H10": h_tau(cal, a, 10), "H100": h_tau(cal, a, 100),
                "P10": p_tau(cal, a, 10), "P100": p_tau(cal, a, 100)}
        taus["U10"] = taus["U100"] = taus["H1"]
        mu_h = model["m0"] + model["sd_b"] * rng.standard_normal(n_ho_q)
        for key, tau in taus.items():
            m = 1 if key.endswith("1") and not key.endswith("10") and not key.endswith("100") else (10 if key.endswith("10") else m_eff100)
            res[key].append(true_frr(tau, m, model))
            pq = 1 - gev_cdf(np.full_like(mu_h, tau), mu_h, model["sigma"], model["xi"]) ** m
            res["o" + key].append(rng.binomial(rows, pq).sum() / (rows * n_ho_q))
        res["predU10"].append(p_frr_hat(cal, taus["H1"], 10))
        res["predU100"].append(p_frr_hat(cal, taus["H1"], 100))
    return {k: np.array(v) for k, v in res.items()}

def fit_model(sd_w, sd_b, mean, xi):
    # sigma such that GEV sd = sd_w; m0 such that mean of block max = mean
    sigma = sd_w / (gev_sd(1.0, xi))
    m0 = mean - gev_mean_offset(sigma, xi)
    return {"sigma": sigma, "xi": xi, "sd_b": sd_b, "m0": m0}

if __name__ == "__main__":
    reps = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    base = dict(sd_w=0.0384, mean=0.6135)   # READ-derived: dev N0 I-a s01 (dev_structure.py)
    models = {
        "gumbel, dev heterogeneity (sd_b 0.0435)": fit_model(xi=0.0, sd_b=0.0435, **base),
        "GEV xi=-0.10, dev heterogeneity": fit_model(xi=-0.10, sd_b=0.0435, **base),
        "GEV xi=-0.10, homogeneous (sd_b 0)": fit_model(xi=-0.10, sd_b=0.0, **base),
        "GEV xi=-0.10, 1.5x heterogeneity": fit_model(xi=-0.10, sd_b=0.0653, **base),
    }
    band = (0.03, 0.075)
    for alpha in (0.05, 0.10):
        lo, hi = 0.6 * alpha, 1.5 * alpha
        print(f"\n===== alpha {alpha}; band [{lo:.3f}, {hi:.3f}]; reps {reps}")
        for name, model in models.items():
            for m100, tag in ((100.0, "iid"), (115.0, "finite-pool m_eff=115")):
                if tag != "iid" and not name.startswith("GEV xi=-0.10, dev"):
                    continue
                r = run(model, a=alpha, reps=reps, m_eff100=m100, seed=7)
                print(f"-- {name} [{tag}]")
                for key in ("H1", "H10", "H100", "P10", "P100", "U10", "U100"):
                    t, o = r[key], r["o" + key]
                    inside = np.mean((o >= lo) & (o <= hi))
                    print(f"   {key:5s} true FRR mean {t.mean():.4f} sd {t.std():.4f} | held-out obs mean {o.mean():.4f} sd {o.std():.4f} "
                          f"[2.5%,97.5%]=[{np.percentile(o,2.5):.4f},{np.percentile(o,97.5):.4f}] [0.5%,99.5%]=[{np.percentile(o,0.5):.4f},{np.percentile(o,99.5):.4f}] P(in band) {inside:.3f}")
                for m in ("10", "100"):
                    d = r["oU" + m] - r["predU" + m]
                    print(f"   drift law U{m}: pred mean {r['predU'+m].mean():.4f}; obs-pred mean {d.mean():+.4f} sd {d.std():.4f} 95% [{np.percentile(d,2.5):+.4f},{np.percentile(d,97.5):+.4f}] 99% [{np.percentile(d,0.5):+.4f},{np.percentile(d,99.5):+.4f}]")
