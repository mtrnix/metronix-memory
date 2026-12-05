"""SIMULATED/exact: FRR when n items are drawn without replacement from a finite i.i.d. pool of P,
averaged over pools, vs the i.i.d. value 1-(1-p)^n, vs the 'effective m' rule -ln(1-f)/f."""
import numpy as np
from scipy import stats, special
for P, n in ((87631, 48906), (194000, 48906)):
    f = n / P
    for p in (1.05e-6, 1.05e-5):  # per-item exceedance giving FRR ~0.05 at n ~ 49k, and ~0.4
        k = np.arange(0, 200)
        w = stats.binom.pmf(k, P, p)
        nonfire = np.exp(special.gammaln(P - k + 1) - special.gammaln(P - k - n + 1) - special.gammaln(P + 1) + special.gammaln(P - n + 1))
        exact = 1 - np.sum(w * nonfire)
        iid = 1 - (1 - p) ** n
        meff = -np.log(1 - f) / f
        print(f"P={P} n={n} f={f:.3f} p={p:.2e}: pool-averaged FRR {exact:.5f}  iid {iid:.5f}  'effective m x{meff:.2f}' rule {1-(1-p)**(n*meff):.5f}  P(K=0)={w[0]:.3f}")
