"""Exploratory: Category III answer rates (dev, committed rows) at the thresholds a Sidak
correction would use. Dev only; N0 and 10x rows exist; no 100x rows exist."""
import sys
import numpy as np
import pandas as pd
df = pd.read_csv(sys.argv[1])
s0 = df[(df.category == "I-a") & (df["size"] == "N0")]["s01"].to_numpy()
iii = {sz: df[(df.category == "III") & (df["size"] == sz)] for sz in ("N0", "10x")}
print("pooled dev I-a N0 top-score quantiles (n=995): ", {a: round(float(np.quantile(s0, 1 - a)), 4) for a in (0.05, 0.02, 0.01, 0.00512)})
for tau in (0.7084, 0.7561, 0.7758, 0.80, 0.83, 0.85):
    line = f"tau={tau:.4f}"
    for sz, r in iii.items():
        fired = r["s01"].to_numpy() > tau
        strict = fired & r["top_is_evidence"].astype(bool).to_numpy()
        line += f" | III {sz}: fire {fired.mean():.3f} strict {strict.mean():.3f}"
    print(line)
