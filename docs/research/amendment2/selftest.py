"""Sanity checks of shape_variant on synthetic rows."""
import numpy as np, sys
sys.path.insert(0, ".")
import shape_variant as sv
sys.path.insert(0, ".")
from research.abstention.stats import block_statistic

rng = np.random.default_rng(1)
top = np.sort(rng.normal(size=(500, 500)), axis=1)[:, ::-1][:, :21]
delta, m, valid = sv.normalise(top)
# plain limit equals committed statistic
_, ll = sv.fit_endpoint(delta, np.inf)
r_inf = sv.statistic(delta, m, np.full(500, np.inf))
print("plain-limit max abs diff vs committed:", np.nanmax(np.abs(r_inf - block_statistic(top, k=20, j=1))))
# large gamma approaches plain
v, l = sv.fit_endpoint(delta, 1e4)
r = sv.statistic(delta, m, v)
print("gamma=1e4 vs plain, median rel diff:", np.median(np.abs(r - r_inf) / r_inf))
print("loglik gamma=1e4 - exp limit, median:", np.median(l - ll))
# grid MLE vs fine brute force on a few rows
for gamma in (1.5, 5.0, 40.0):
    v, l = sv.fit_endpoint(delta[:50], gamma)
    th = np.linspace(-10, 12, 200001)
    best = []
    for i in range(5):
        vals = sv.loglik(th[None, :], gamma, delta[i:i+1])[0]
        best.append(th[np.argmax(vals)])
    print(gamma, "golden vs brute theta:", np.round(np.log(v[:5]), 4), np.round(best, 4))
# invariance: affine transform of scores
top2 = 3.0 * top + 7.0
d2, m2, _ = sv.normalise(top2)
print("affine invariance:", np.allclose(d2, delta), np.allclose(m2, m))
