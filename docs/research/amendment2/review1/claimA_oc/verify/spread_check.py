"""READ-d + SIMULATED check: within-question spread of rank 21 relative to rank 1, development pilot rows (bge-small,
I-a at N0, 5 foreign haystacks per question) against one calibration draw of worlds A, B, S (5 rows per question
taken, as in the pilot). In the worlds a haystack effect shifts every rank equally, so a world whose rank-21 spread
is much larger than the data's overstates how often z_{j,21} reaches tau_1 (the 8.2.3 guard).
Seed: np.random.default_rng([777004, code]).
Usage (repo root): .venv/bin/python -I -B docs/research/amendment2/review1/claimA_oc/verify/spread_check.py
"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "statcritic"))
import vcore as V  # noqa: E402
import world as W  # noqa: E402


def within_sd(x: np.ndarray) -> float:
    """pooled within-group SD, x shaped (groups, rows)."""
    r = x - x.mean(axis=1, keepdims=True)
    return float(np.sqrt((r ** 2).sum() / (x.size - x.shape[0])))


d = pd.read_csv("research/abstention/results/step2/rows.csv.gz")
ia = d[(d["category"] == "I-a") & (d["size"] == "N0")].sort_values(["query_id", "haystack_id"])
s1 = ia["s01"].to_numpy().reshape(-1, 5)
s21 = ia["s21"].to_numpy().reshape(-1, 5)
gap = (s1 - s21).mean()
print(f"dev pilot (scores): within-question SD s01 {within_sd(s1):.4f}, s21 {within_sd(s21):.4f}, ratio "
      f"{within_sd(s21) / within_sd(s1):.3f}; mean s01-s21 gap {gap:.4f}; "
      f"s21 within SD in gap units {within_sd(s21) / gap:.3f}")
for kind, code in (("A", 1), ("B", 2), ("S", 3)):
    sb, sw = W.fit(kind)
    top = V.gen_cal_brute(np.random.default_rng([777004, code]), sb, sw)
    z1 = top[:, 0].reshape(V.NQ, V.R)[:, :5]
    z21 = top[:, 20].reshape(V.NQ, V.R)[:, :5]
    g = (z1 - z21).mean()
    print(f"world {kind} (item-SD units, sb {sb:.3f} sw {sw:.3f}): within-question SD z1 {within_sd(z1):.4f}, "
          f"z21 {within_sd(z21):.4f}, ratio {within_sd(z21) / within_sd(z1):.3f}; mean gap {g:.4f}; "
          f"z21 within SD in gap units {within_sd(z21) / g:.3f}")
