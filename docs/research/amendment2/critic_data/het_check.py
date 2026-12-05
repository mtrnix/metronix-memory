"""READ-derived (committed dev rows only): is within-query between-haystack spread of s(1) at N0
larger than the spread of a maximum drawn from one common null per query?"""
import gzip, csv, sys
import numpy as np
rows = list(csv.DictReader(gzip.open(sys.argv[1], "rt")))
ia = [r for r in rows if r["category"] == "I-a" and r["size"] == "N0"]
by = {}
for r in ia:
    by.setdefault(r["query_id"], []).append(r)
within_var, d1_all, n0_all = [], [], []
for q, rs in by.items():
    s1 = np.array([float(r["s01"]) for r in rs]); s2 = np.array([float(r["s02"]) for r in rs])
    within_var.append(s1.var(ddof=1)); d1_all.extend(s1 - s2); n0_all.extend(int(r["items"]) for r in rs)
sd_within = np.sqrt(np.mean(within_var)); beta_top = np.mean(d1_all)
print(f"queries {len(by)}, rows {len(ia)}")
print(f"pooled within-query SD of s(1): {sd_within:.4f}")
print(f"mean top spacing s1-s2 (local tail scale at the top): {beta_top:.4f}")
print(f"SD of a max under one common exponential-type null per query = 1.2825*beta: {1.2825*beta_top:.4f}")
print(f"extra from N0 spread (beta*SD(log N0)): {beta_top*np.std(np.log(n0_all)):.4f}")
print(f"implied haystack-level location SD: {np.sqrt(max(sd_within**2-(1.2825*beta_top)**2,0)):.4f}")
