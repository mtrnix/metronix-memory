"""SIMULATED (analytic, population): truth under the protocol's mixture growth vs the limit of the per-query
U-statistic prediction (m distinct foreign haystacks, prereg 8.2.5) vs own-haystack Proposition 3, at Sidak thresholds."""
import numpy as np, world as W
from scipy import special
x, w = W._GH_x, W._GH_w
for k in "ABS":
    sb, sw = W.fit(k); sp = np.sqrt(1 + sw**2)
    for m in (10, 100):
        t = W.tau_at(1 - 0.95 ** (1 / m), 1, sb, sw)
        mu = sb * x[:, None]; ww = sw * x[None, :]
        a = np.exp(W.N0 * special.log_ndtr(t - mu - ww))            # a_qh
        Ea = (a * w[None, :]).sum(1)                                 # E_h a_qh per query node
        b = np.exp(W.N0 * special.log_ndtr((t - mu[:, 0]) / sp))      # b_q (pool mixture)
        truth = 1 - (w * Ea * b ** (m - 1)).sum()
        ustat = 1 - (w * Ea ** m).sum()                              # m distinct haystacks, per query
        own = 1 - (w[:, None] * w[None, :] * a ** m).sum()           # own-haystack growth
        print(f"world {k} m={m:3d}: truth (mixture growth) {truth:.4f} | U-stat limit {ustat:.4f} | own-haystack Prop3 {own:.4f} | Sidak target alpha 0.05")
print("uncorrected tau_1 (N0 level 0.05):")
for k in "ABS":
    sb, sw = W.fit(k); sp = np.sqrt(1 + sw**2); t = W.tau_at(0.05, 1, sb, sw)
    for m in (10, 100):
        mu = sb * x[:, None]; ww = sw * x[None, :]
        a = np.exp(W.N0 * special.log_ndtr(t - mu - ww)); Ea = (a * w[None, :]).sum(1)
        b = np.exp(W.N0 * special.log_ndtr((t - mu[:, 0]) / sp))
        print(f"world {k} m={m:3d}: truth {1 - (w * Ea * b ** (m - 1)).sum():.4f} | U-stat limit {1 - (w * Ea ** m).sum():.4f} | homogeneous {1-0.95**m:.4f}")
