"""SIMULATED sensitivity: shared 'hub' items in the held-out pool (crossed query x item effect).
Pool item i score for query q = mu_q + g_i + sqrt(1 + sw^2 - sg^2) e_qi, g_i ~ N(0, sg^2) shared by all queries.
Marginal null per query unchanged; only cross-query dependence changes.  World B, P = 87,631, thresholds at the
population Sidak levels.  Compares the actual SD of observed FRR across replications with the mean one-way
query-cluster SE (what a query bootstrap estimates)."""
import sys, numpy as np, world as W
sb, sw = W.fit("B"); P, NQ, R, L = 87631, 301, 5, 700
t10 = W.tau_at(1 - 0.95 ** 0.1, 1, sb, sw); t100 = W.tau_at(1 - 0.95 ** 0.01, 1, sb, sw)
REPS = int(sys.argv[1])
for share in (0.0, 0.05, 0.15):
    rng = np.random.default_rng(int(share * 1000) + 5)
    sg = np.sqrt(share * (1 + sw**2)); se = np.sqrt(1 + sw**2 - sg**2)
    o10, o100, c10, c100 = [], [], [], []
    for _ in range(REPS):
        mu = sb * rng.standard_normal(NQ); w = sw * rng.standard_normal((NQ, R))
        base = mu[:, None] + w + W.max_normal(rng, W.N0, (NQ, R))
        g = sg * rng.standard_normal(P)
        top = np.empty((NQ, L))
        for q in range(NQ):
            s = mu[q] + g + se * rng.standard_normal(P)
            idx = np.argpartition(s, P - L)[P - L:]
            top[q] = np.sort(s[idx])[::-1]
        f10, f100 = 9 * W.N0 / P, 99 * W.N0 / P
        i100 = rng.geometric(f100, (NQ, R)) - 1
        same = rng.random((NQ, R)) < f10 / f100
        i10 = np.where(same, i100, i100 + rng.geometric(f10, (NQ, R)))
        qi = np.arange(NQ)[:, None]
        s10 = np.maximum(base, top[qi, np.minimum(i10, L - 1)]) > t10
        s100 = np.maximum(base, top[qi, np.minimum(i100, L - 1)]) > t100
        o10.append(s10.mean()); o100.append(s100.mean())
        c10.append(s10.mean(1).std(ddof=1) / np.sqrt(NQ)); c100.append(s100.mean(1).std(ddof=1) / np.sqrt(NQ))
    print(f"hub share {share:.2f}: 10x mean {np.mean(o10):.4f} actual SD {np.std(o10):.4f} query-cluster SE {np.mean(c10):.4f} ratio {np.std(o10)/np.mean(c10):.2f} | "
          f"100x mean {np.mean(o100):.4f} actual SD {np.std(o100):.4f} query-cluster SE {np.mean(c100):.4f} ratio {np.std(o100)/np.mean(c100):.2f}", flush=True)
