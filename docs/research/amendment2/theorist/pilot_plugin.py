"""Exploratory: does a heterogeneity-aware Prop-3 prediction built from N0 rows alone
reproduce the dev 10x top-score FRR?  Dev committed rows only.

Per row (q,h): local exponential tail above s21 fitted from the top 20 exceedances,
  sigma_qh = mean_{i=1..20}(s_i - s21)   (exponential MLE)
  lambda_qh(t) = 20 * exp(-(t - s21)/sigma_qh)   expected # of N0 items above t (t >= s21)
Prop 3 with nested growth from a shared pool:
  P(no fire at m) = exp(-lambda_qh(t)) * exp(-(m-1) * lambar_q(t)),  lambar_q = mean_h lambda_qh
Also the 'row-only' version: exp(-m*lambda_qh) (ignores that additions come from the pool).
"""
import sys
import numpy as np
import pandas as pd

df = pd.read_csv(sys.argv[1])
ia = df[df.category == "I-a"]
n0 = ia[ia["size"] == "N0"].set_index(["query_id", "haystack_id"])
tx = ia[ia["size"] == "10x"].set_index(["query_id", "haystack_id"]).loc[n0.index]
S = n0[[f"s{i:02d}" for i in range(1, 22)]].to_numpy()
s0, s1 = S[:, 0], tx["s01"].to_numpy()
m_row = tx["items"].to_numpy() / n0["items"].to_numpy()
q = n0.index.get_level_values(0).to_numpy()
sig_mle = (S[:, :20] - S[:, [20]]).mean(axis=1)
D = np.arange(1, 21) * (S[:, :-1] - S[:, 1:])
sig_gap = D[:, 1:].mean(axis=1)

def lam(t, sig):
    return 20.0 * np.exp(-(t - S[:, 20]) / sig)

def predict(t, sig, m):
    l = lam(t, sig)
    lbar = pd.Series(l, index=q).groupby(level=0).transform("mean").to_numpy()
    nested = 1 - np.mean(np.exp(-l - (m - 1) * lbar))
    rowonly = 1 - np.mean(np.exp(-m * l))
    n0pred = 1 - np.mean(np.exp(-l))
    return n0pred, nested, rowonly

print("alpha0  tau     obsN0   predN0(mle)  obs10x  pred10x_nested(mle) pred10x_rowonly(mle) pred10x_nested(gapsig) ceiling")
for a0 in [0.005, 0.009, 0.02, 0.05, 0.10, 0.20]:
    t = np.quantile(s0, 1 - a0)
    f0, f1 = np.mean(s0 > t), np.mean(s1 > t)
    p0, pn, pr = predict(t, sig_mle, m_row)
    _, pn2, _ = predict(t, sig_gap, m_row)
    print(f"{a0:.3f}  {t:.4f}  {f0:.4f}  {p0:.4f}       {f1:.4f}  {pn:.4f}              {pr:.4f}               {pn2:.4f}               {1-(1-f0)**10:.4f}")

# implied 100x predictions for thresholds (exploratory, model-based; no 100x data exist)
print("\nModel-implied (mle plug-in, nested pool) FRR at m for thresholds set at N0 by the plug-in itself")
def solve(target, m):
    lo, hi = 0.3, 1.5
    for _ in range(80):
        mid = (lo + hi) / 2
        if predict(mid, sig_mle, m)[1] > target: lo = mid
        else: hi = mid
    return (lo + hi) / 2
alpha = 0.05
t1 = solve(alpha, 1.0)
for m in [1, 10, 100]:
    am = 1 - (1 - alpha) ** (1 / m)
    tm = solve(am, 1.0)                     # Sidak-corrected: N0 level alpha_m
    tstar = solve(alpha, float(m))          # heterogeneity-exact: FRR(m)=alpha under the plug-in
    print(f"m={m:3d}: uncorrected tau1={t1:.4f} FRR={predict(t1,sig_mle,m)[1]:.4f} (ceiling {1-(1-alpha)**m:.4f}); "
          f"Sidak tau_m={tm:.4f} (alpha_m={am:.5f}) FRR={predict(tm,sig_mle,m)[1]:.4f}; hetero-exact tau*={tstar:.4f}")
# empirical Sidak at 10x on dev (in-sample, exploratory)
am10 = 1 - 0.95 ** 0.1
t = np.quantile(s0, 1 - am10)
print(f"\nEmpirical Sidak tau_10 (quantile of 995 N0 maxima at 1-{am10:.5f}) = {t:.4f}: N0 fires {int(np.sum(s0>t))}, FRR_N0 {np.mean(s0>t):.4f}, FRR_10x {np.mean(s1>t):.4f}")
# answer rates on III (dev committed rows) for these thresholds, exploratory
iii = df[df.category == "III"]
for size in ["N0", "10x"]:
    r = iii[iii["size"] == size]
    for name, tt in [("tau1(emp a=.05)", np.quantile(s0, 0.95)), ("tau10(emp Sidak)", t), ("tau100(plug-in)", solve(1-(0.95)**0.01, 1.0))]:
        fired = r["s01"].to_numpy() > tt
        strict = fired & r["top_is_evidence"].to_numpy().astype(bool)
        print(f"III {size:3s} {name:18s} tau={tt:.4f} fire {fired.mean():.3f} strict {strict.mean():.3f}")
