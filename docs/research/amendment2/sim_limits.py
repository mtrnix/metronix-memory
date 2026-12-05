"""SIMULATED: P(held-out observed FRR > limit) for the H-corrected threshold, and against wrong corrections."""
import sys
sys.path.insert(0, "docs/research/amendment2")
import numpy as np
import sim_tolerance as st
import sim_bands as sb

base = dict(sd_w=0.0384, mean=0.6135)
models = {
    "ref (GEV -0.10, dev het., finite pool)": (st.fit_model(xi=-0.10, sd_b=0.0435, **base), 115.0),
    "Gumbel, dev het., finite pool": (st.fit_model(xi=0.0, sd_b=0.0435, **base), 115.0),
    "homogeneous, finite pool": (st.fit_model(xi=-0.10, sd_b=0.0, **base), 115.0),
    "t4 queries, finite pool": ({**st.fit_model(xi=-0.10, sd_b=0.0435, **base), "dist": "t4"}, 115.0),
}
reps = int(sys.argv[1])
for a, limits in ((0.05, {10: (0.075, 0.080), 100: (0.075, 0.090, 0.100)}), (0.10, {10: (0.15,), 100: (0.15, 0.18)})):
    for name, (model, me) in models.items():
        rng = np.random.default_rng(23)
        obs = {10: [], 100: []}; low = {10: [], 100: []}; half = []
        for _ in range(reps):
            mu_c = sb.draw_mu(rng, model, 199)
            cal = st.gev_sample(rng, mu_c[:, None], model["sigma"], model["xi"], (199, 194))
            mu_h = sb.draw_mu(rng, model, 301)
            for m in (10, 100):
                tau = st.h_tau(cal, a, m); mm = me if m == 100 else m
                pq = 1 - st.gev_cdf(np.full_like(mu_h, tau), mu_h, model["sigma"], model["xi"]) ** mm
                o = rng.binomial(5, pq).sum() / 1505
                obs[m].append(o)
            # wrong correction: tau for 10x applied at 100x
            tau = st.h_tau(cal, a, 10)
            pq = 1 - st.gev_cdf(np.full_like(mu_h, tau), mu_h, model["sigma"], model["xi"]) ** me
            half.append(rng.binomial(5, pq).sum() / 1505)
        msg = []
        for m, lims in limits.items():
            o = np.array(obs[m])
            msg.append(f"{m}x: " + ", ".join(f"P(>{L})={np.mean(o > L):.3f}" for L in lims) + f", P(<0.6a)={np.mean(o < 0.6*a):.3f}, P(<0.4a)={np.mean(o < 0.4*a):.3f}")
        h = np.array(half)
        print(f"alpha {a} | {name:40s} | " + " | ".join(msg) + f" | 10x-tau used at 100x: mean {h.mean():.3f}, P(<= {max(limits[100])})={np.mean(h <= max(limits[100])):.3f}")
