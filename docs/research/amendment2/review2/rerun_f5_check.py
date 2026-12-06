"""Gate rerun of 2026-12-06: each F5 rise at alpha 0.10 is exactly the deeper store (8.2.3).

Development data only: the committed calibration pairs and readings of both development
runs. For every scorer and m in {3, 10, 30, 100}, at the frozen tau_1 for alpha 0.10:
- the estimator on the rerun pairs cut to s01..s21 reproduces the first run's F5 value;
- FRR-hat written out with Fractions (K_q, n_q, d_j = (m-1) N0_j and b-hat as in 8.2.3,
  independent of estimator.py) at 21 scores and at the stored depth k matches both runs;
- the observed rise equals the exact rise from the extra stored scores.

Run from the repository root: .venv/bin/python <this file> > rerun_f5_check.log
"""
import json
import sys
from collections import defaultdict
from fractions import Fraction

import numpy as np

sys.path.insert(0, ".")
from research.abstention.amendment2.estimator import frr_hat
from research.abstention.experiments.amend2_dev import _calibration
from research.abstention.experiments.common import read_csv_gz

FIRST, RERUN = "research/abstention/results/amend2_dev", "research/abstention/results/amend2_dev_rerun"


def frr_exact(rows, depth, t, m):
    by_q = defaultdict(list)
    for r in rows:
        by_q[r["query_id"]].append(r)
    total = Fraction(0)
    for q, rs in by_q.items():
        n_q = sum(int(r["items"]) for r in rs)
        scores = [float(r[f"s{i:02d}"]) for r in rs for i in range(1, depth + 1)]
        k_q = sum(s > t for s in scores)
        kept = Fraction(0)
        for r in rs:
            if float(r["s01"]) > t:
                continue
            n0 = int(r["items"])
            d = (m - 1) * n0
            b = Fraction(1)
            for i in range(k_q):
                b *= max(Fraction(0), 1 - Fraction(d, n_q - n0 - i))
            kept += b
        total += kept / len(rs)
    return 1 - total / len(by_q)


first = json.load(open(f"{FIRST}/readings.json"))
rerun = json.load(open(f"{RERUN}/readings.json"))
for scorer in ("bge-small", "minilm", "e5-base", "bm25"):
    rows = read_csv_gz(f"{RERUN}/calibration_pairs_{scorer}.csv.gz")
    k = rerun["scorers"][scorer]["stored_depth"]["k"]
    t = rerun["scorers"][scorer]["frozen"]["c"]["0.1"]["1"]
    assert t == first["scorers"][scorer]["frozen"]["c"]["0.1"]["1"]
    cal_k = _calibration(rows)
    cal_21 = _calibration([{**{c: r[c] for c in ("query_id", "items")},
                            **{f"s{i:02d}": r[f"s{i:02d}"] for i in range(1, 22)}} for r in rows])
    for m in (3, 10, 30, 100):
        old = first["scorers"][scorer]["frozen"]["f5_prediction"]["0.1"][str(m)]
        new = rerun["scorers"][scorer]["frozen"]["f5_prediction"]["0.1"][str(m)]
        e21, ek = frr_exact(rows, 21, t, m), frr_exact(rows, k, t, m)
        print(f"{scorer:9s} m={m:3d} first={old!r} est21={frr_hat(cal_21, t, m)!r} "
              f"rerun={new!r} estk={frr_hat(cal_k, t, m)!r}")
        print(f"          exact21-first={float(e21 - Fraction(old)):.3e} "
              f"exactk-rerun={float(ek - Fraction(new)):.3e} "
              f"exact rise={float(ek - e21):.3e} observed rise={float(Fraction(new) - Fraction(old)):.3e}")
