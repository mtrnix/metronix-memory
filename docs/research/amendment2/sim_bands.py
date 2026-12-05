"""SIMULATED bands for the held-out FRR of the H-corrected threshold (1,000 reps per model).

Adds a heavy-tailed query population (Student t, 4 df, same SD) to the models of sim_tolerance.py.
"""
import sys, json
import numpy as np
from scipy import stats
sys.path.insert(0, "docs/research/amendment2")
import sim_tolerance as st

def nodes(model):
    if model.get("dist") == "t4":
        u = (np.arange(4000) + 0.5) / 4000
        z = stats.t.ppf(u, 4) / np.sqrt(2.0)   # unit variance
        return z, np.full(z.size, 1 / z.size)
    x, w = np.polynomial.hermite_e.hermegauss(120)
    return x, w / w.sum()

def true_frr(tau, m, model):
    z, w = nodes(model)
    mu = model["m0"] + model["sd_b"] * z
    a = st.gev_cdf(np.full_like(mu, tau), mu, model["sigma"], model["xi"])
    return float(1 - np.sum(w * a ** m))
st.true_frr = true_frr

def draw_mu(rng, model, n):
    if model.get("dist") == "t4":
        return model["m0"] + model["sd_b"] * rng.standard_t(4, n) / np.sqrt(2.0)
    return model["m0"] + model["sd_b"] * rng.standard_normal(n)

def run(model, a, reps, m_eff100, seed, n_b=194):
    rng = np.random.default_rng(seed)
    out = {k: [] for k in ("t1", "t10", "t100", "o1", "o10", "o100", "u10", "u100", "pu10", "pu100", "ph10", "ph100")}
    for _ in range(reps):
        mu_c = draw_mu(rng, model, 199)
        cal = st.gev_sample(rng, mu_c[:, None], model["sigma"], model["xi"], (199, n_b))
        mu_h = draw_mu(rng, model, 301)
        tau = {m: st.h_tau(cal, a, m) for m in (1, 10, 100)}
        for m in (1, 10, 100):
            me = m_eff100 if m == 100 else m
            out[f"t{m}"].append(true_frr(tau[m], me, model))
            pq = 1 - st.gev_cdf(np.full_like(mu_h, tau[m]), mu_h, model["sigma"], model["xi"]) ** me
            out[f"o{m}"].append(rng.binomial(5, pq).sum() / 1505)
        for m in (10, 100):
            me = m_eff100 if m == 100 else m
            pq = 1 - st.gev_cdf(np.full_like(mu_h, tau[1]), mu_h, model["sigma"], model["xi"]) ** me
            out[f"u{m}"].append(rng.binomial(5, pq).sum() / 1505)
            out[f"pu{m}"].append(st.p_frr_hat(cal, tau[1], m))
            out[f"ph{m}"].append(st.p_frr_hat(cal, tau[m], m))
    return {k: np.array(v) for k, v in out.items()}

if __name__ == "__main__":
    reps = int(sys.argv[1])
    base = dict(sd_w=0.0384, mean=0.6135)
    models = {
        "ref: GEV xi=-0.10, sd_b 0.0435, finite pool": (st.fit_model(xi=-0.10, sd_b=0.0435, **base), 115.0),
        "GEV xi=-0.10, sd_b 0.0435, iid": (st.fit_model(xi=-0.10, sd_b=0.0435, **base), 100.0),
        "Gumbel, sd_b 0.0435, finite pool": (st.fit_model(xi=0.0, sd_b=0.0435, **base), 115.0),
        "GEV xi=-0.10, homogeneous, finite pool": (st.fit_model(xi=-0.10, sd_b=0.0, **base), 115.0),
        "GEV xi=-0.10, sd_b x1.5, finite pool": (st.fit_model(xi=-0.10, sd_b=0.0653, **base), 115.0),
        "GEV xi=-0.10, t4 queries, finite pool": ({**st.fit_model(xi=-0.10, sd_b=0.0435, **base), "dist": "t4"}, 115.0),
    }
    summary = {}
    for a in (0.05, 0.10):
        print(f"\n===== alpha {a}, reps {reps}")
        for name, (model, me) in models.items():
            r = run(model, a, reps, me, seed=11)
            row = {}
            for m in (1, 10, 100):
                t, o = r[f"t{m}"], r[f"o{m}"]
                q = np.percentile(o, [0.5, 2.5, 50, 97.5, 99.5])
                row[m] = dict(true_mean=t.mean(), true_sd=t.std(), obs_sd=o.std(), q=q.tolist())
                print(f"{name:45s} H m={m:3d}: true {t.mean():.4f}±{t.std():.4f}  obs sd {o.std():.4f}  "
                      f"obs pct 0.5/2.5/50/97.5/99.5 = {q[0]:.4f} {q[1]:.4f} {q[2]:.4f} {q[3]:.4f} {q[4]:.4f}  "
                      f"dev-predicted (U-stat) {r['ph'+str(m)].mean() if m>1 else float('nan'):.4f}")
            for m in (10, 100):
                d = r[f"u{m}"] - r[f"pu{m}"]
                print(f"{'':45s} U m={m:3d}: obs mean {r['u'+str(m)].mean():.4f}; pred {r['pu'+str(m)].mean():.4f}; obs-pred sd {d.std():.4f}; 99% [{np.percentile(d,0.5):+.4f}, {np.percentile(d,99.5):+.4f}]")
            summary[f"{a}|{name}"] = row
    json.dump(summary, open("sim_bands.json", "w"), indent=1, default=float)
