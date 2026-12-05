"""READ-derived (committed dev rows only): fires of the pilot top-score threshold tau = 0.7561 on dev I-a
at N0 and 10x, with a 2,000-resample cluster bootstrap over dev query ids (seed 20261205).
Run from the repository root: .venv/bin/python <this file>"""
import numpy as np
import pandas as pd

d = pd.read_csv("research/abstention/results/step2/rows.csv.gz")
ia = d[d.category == "I-a"]
TAU = 0.7561113018440864
for size in ("N0", "10x"):
    x = ia[ia["size"] == size]
    f = (x.s01 > TAU).groupby(x.query_id).agg(["sum", "count"])
    rng = np.random.default_rng(20261205)
    q, s, c = len(f), f["sum"].to_numpy(), f["count"].to_numpy()
    bs = [s[i].sum() / c[i].sum() for i in (rng.integers(0, q, q) for _ in range(2000))]
    print(size, int(s.sum()), "of", int(c.sum()), round(s.sum() / c.sum(), 4), np.percentile(bs, [2.5, 97.5]).round(3))
