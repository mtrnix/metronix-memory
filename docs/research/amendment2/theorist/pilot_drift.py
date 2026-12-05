"""Exploratory re-reading of committed dev pilot rows (no new data).
Input: research/abstention/results/step2/rows.csv.gz (dev only).
"""
import sys
import numpy as np
import pandas as pd

ROWS = sys.argv[1]
df = pd.read_csv(ROWS)
ia = df[df.category == "I-a"]
n0 = ia[ia["size"] == "N0"].set_index(["query_id", "haystack_id"])
tx = ia[ia["size"] == "10x"].set_index(["query_id", "haystack_id"])
tx = tx.loc[n0.index]
m = tx["items"].to_numpy() / n0["items"].to_numpy()
print("rows", len(n0), "queries", n0.index.get_level_values(0).nunique())
print("N0 items: min %d median %d max %d" % (n0["items"].min(), n0["items"].median(), n0["items"].max()))
print("realised m = items10x/itemsN0: min %.4f mean %.4f max %.4f" % (m.min(), m.mean(), m.max()))
s0 = n0["s01"].to_numpy(); s1 = tx["s01"].to_numpy()
print("nested check (10x top >= N0 top): ", bool(np.all(s1 >= s0 - 1e-12)))
q = n0.index.get_level_values(0).to_numpy()
# variance components of s01 at N0
g = pd.Series(s0, index=q).groupby(level=0)
qmean = g.transform("mean").to_numpy()
within = np.mean((s0 - qmean) ** 2) * 5 / 4
between = np.var(g.mean().to_numpy(), ddof=1) - within / 5
print("s01 N0: total var %.5f, within-query var %.5f, between-query var (corrected) %.5f, ICC %.3f"
      % (np.var(s0, ddof=1), within, between, between / (between + within)))
# per-row tail scale from spacings 2..20 (k=20)
S0 = n0[[f"s{i:02d}" for i in range(1, 22)]].to_numpy()
D = (np.arange(1, 21)) * (S0[:, :-1] - S0[:, 1:])
sig = D[:, 1:].mean(axis=1)
print("per-row spacing scale sigma_hat (D2..D20): median %.4f IQR [%.4f, %.4f]" % (np.median(sig), *np.percentile(sig, [25, 75])))
shift = s1 - s0
print("observed s01(10x)-s01(N0): mean %.4f ; mean sigma_hat*log(m) %.4f" % (shift.mean(), np.mean(sig * np.log(m))))
# drift across thresholds: FRR_N0(tau), FRR_10x(tau), homogeneous ceiling with realised m
print("\n tau      fires_N0 FRR_N0  FRR_10x  ceiling(m=10) ceiling(row m)  ratio_obs/ceil  query-level-ceiling")
for alpha0 in [0.005, 0.009, 0.02, 0.05, 0.10, 0.20, 0.30]:
    tau = np.quantile(s0, 1 - alpha0)
    f0 = np.mean(s0 > tau); f1 = np.mean(s1 > tau)
    c10 = 1 - (1 - f0) ** 10
    crow = 1 - np.mean((1 - f0) ** m)
    # query-level: per-query no-fire fraction a_q over its 5 rows; prediction 1 - mean_q a_q * a_q^(m-1)
    aq = pd.Series(s0 <= tau, index=q).groupby(level=0).mean()
    qlev = 1 - np.mean(aq.to_numpy() ** 10)
    print(f"{tau:.4f}  {int(np.sum(s0>tau)):5d}   {f0:.4f}  {f1:.4f}   {c10:.4f}        {crow:.4f}        {f1/c10:.3f}         {qlev:.4f}")
