"""SIMULATED operating characteristics of the amended F4 rule drafted by the prereg design:
one cell, 301 queries x 5 rows, per-query firing probability ~ Beta(mean p, ICC rho);
p_F4 = (1 + #{FRR*_b <= alpha}) / (B + 1), cluster percentile bootstrap over queries (B = 2000);
F4 triggers in the cell if p_F4 < 0.05/6.  Also the point rule 'obs > alpha' and 'obs > 1.5 alpha'."""
import numpy as np
rng = np.random.default_rng(77)
NQ, R, B, REPS, A = 301, 5, 2000, 1000, 0.05
print("alpha 0.05 cell; P(trigger) by true FRR p and ICC rho")
for rho in (0.0, 0.1, 0.3):
    for p in (0.012, 0.03, 0.05, 0.06, 0.07, 0.075, 0.08, 0.10):
        trig = pt = pt15 = 0
        for _ in range(REPS):
            if rho == 0:
                pq = np.full(NQ, p)
            else:
                s = (1 - rho) / rho; pq = rng.beta(p * s, (1 - p) * s, NQ)
            c = rng.binomial(R, pq)
            obs = c.sum() / (NQ * R)
            bs = c[rng.integers(0, NQ, (B, NQ))].sum(1) / (NQ * R)
            pval = (1 + np.sum(bs <= A)) / (B + 1)
            trig += pval < 0.05 / 6; pt += obs > A; pt15 += obs > 1.5 * A
        print(f"  rho {rho:.1f} p {p:.3f}: Bonferroni-bootstrap trigger {trig/REPS:.3f} | point obs>alpha {pt/REPS:.3f} | point obs>1.5alpha {pt15/REPS:.3f}")
