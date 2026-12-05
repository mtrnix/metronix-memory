import sys
import numpy as np
src = open("sim_devlike.py").read().split('print("\\nPopulation predictions')[0]
sys.argv = ["x", sys.argv[1]]
exec(src)
for m in (10, 100):
    am = 1 - (1 - ALPHA) ** (1 / m)
    t = tau_at(am, 1, sb, sw)
    mu = sb * Z1
    # per-query FRR at m averaged over its haystacks (pool part shared): use pool formula with w integrated
    wq = sw * Z2[:2000]
    pq = []
    for x in mu[:20000]:
        lg = N0 * logPhi(t - x - wq) + (m - 1) * N0 * logPhi((t - x) / np.sqrt(1 + sw**2))
        pq.append(1 - np.mean(np.exp(lg)))
    pq = np.asarray(pq)
    print(f"branch {sys.argv[1]} m={m}: per-query FRR at Sidak tau: mean {pq.mean():.4f}, median {np.median(pq):.5f}, "
          f"share of queries with FRR>0.2: {np.mean(pq>0.2):.3f}, share with FRR<0.01: {np.mean(pq<0.01):.3f}, "
          f"share of all fires from top 5% of queries: {np.sort(pq)[-1000:].sum()/pq.sum():.2f}")
