"""Dependence structure of committed dev I-a rows (bge-small). Reads rows.csv.gz only."""
import gzip, csv, json, sys
import numpy as np
from collections import defaultdict

ROWS = "research/abstention/results/step2/rows.csv.gz"
rows = list(csv.DictReader(gzip.open(ROWS, "rt")))
out = {}
for size in ("N0", "10x"):
    by_q = defaultdict(list)
    for r in rows:
        if r["category"] == "I-a" and r["size"] == size:
            by_q[r["query_id"]].append(float(r["s01"]))
    groups = [np.array(v) for v in by_q.values()]
    allv = np.concatenate(groups)
    within = np.mean([g.var(ddof=1) for g in groups])
    means = np.array([g.mean() for g in groups])
    between = means.var(ddof=1) - within / 5
    icc = between / (between + within)
    # fires of the top-score threshold 0.7561113018440864 (pilot tau matched at N0)
    tau = 0.7561113018440864
    fires = np.array([(g > tau).sum() for g in groups])
    n = 5
    p = fires.sum() / (n * len(groups))
    # ANOVA-type ICC for binary
    msb = n * ((fires / n - p) ** 2).sum() / (len(groups) - 1)
    msw = (fires * (1 - fires / n)).sum() / (len(groups) * (n - 1))
    icc_bin = (msb - msw) / (msb + (n - 1) * msw) if msb + (n - 1) * msw > 0 else float("nan")
    out[size] = {
        "queries": len(groups),
        "s01_mean": float(allv.mean()),
        "s01_sd_total": float(allv.std(ddof=1)),
        "s01_sd_within_query": float(np.sqrt(within)),
        "s01_sd_between_query": float(np.sqrt(max(between, 0))),
        "s01_icc": float(icc),
        "topscore_fire_rate": float(p),
        "queries_with_any_fire": int((fires > 0).sum()),
        "fire_count_hist": {int(k): int((fires == k).sum()) for k in range(6)},
        "fire_icc": float(icc_bin),
        "design_effect_5": float(1 + (n - 1) * icc_bin),
    }
# items per row at N0 and 10x
for size in ("N0", "10x"):
    it = np.array([int(r["items"]) for r in rows if r["category"] == "I-a" and r["size"] == size])
    out[size]["items_min_med_max"] = [int(it.min()), float(np.median(it)), int(it.max())]
json.dump(out, sys.stdout, indent=2)
