"""READ-d check of the reviewed result's [RSN] remark that the 8.2.3 guard will likely fail at tau_1 on development
data. Uses only the committed pilot rows (research/abstention/results/step2/rows.csv.gz), bge-small, I-a at N0
(995 rows, 5 per development question; the calibration pairs themselves are not built yet). tau_1 is approximated
by the empirical rule of 8.2.3 at m = 1 on these 995 rows (equal rows per question, so per-question weighting is
row weighting). Counts of rows with s21 above it are scaled to the 39,316 calibration pairs.
Usage (repo root): .venv/bin/python -I -B docs/research/amendment2/review1/claimA_oc/verify/dev_guard_check.py
"""
import numpy as np
import pandas as pd

d = pd.read_csv("research/abstention/results/step2/rows.csv.gz")
ia = d[(d["category"] == "I-a") & (d["size"] == "N0")]
s1, s21 = ia["s01"].to_numpy(), ia["s21"].to_numpy()
n = s1.size
print(f"I-a N0 rows {n}, questions {ia['query_id'].nunique()}")
for alpha in (0.05, 0.10):
    srt = np.sort(s1)[::-1]
    k = int(np.floor(alpha * n))                 # smallest s1 with at most floor(alpha n) rows strictly above
    t = srt[k]
    above = int((s21 > t).sum())
    qn = ia.loc[s21 > t, "query_id"].nunique()
    print(f"alpha {alpha:.2f}: tau1 approx {t:.4f} ({(s1 > t).sum()} rows above); rows with s21 > tau1: {above} of {n} "
          f"({above / n:.4f}) in {qn} questions; scaled to 39,316 pairs: about {above / n * 39316:.0f}")
for name, col in (("s01", s1), ("s21", s21)):
    print(f"{name}: mean {col.mean():.4f} SD {col.std(ddof=1):.4f} max {col.max():.4f}")

# Per-question extrapolation to 194 pairs per question [RSN from READ-d]: row s21 ~ N(m_q, s_w^2) within question,
# m_q estimated from the question's 5 rows, plain plug-in and shrunk toward the grand mean (random-effects BLUP).
from scipy import stats  # noqa: E402

g = ia.groupby("query_id")["s21"]
mq, nq = g.mean().to_numpy(), g.size().to_numpy()
resid = ia["s21"].to_numpy() - ia["query_id"].map(g.mean()).to_numpy()
s_w = np.sqrt((resid ** 2).sum() / (n - mq.size))
var_b = max(mq.var(ddof=1) - s_w ** 2 / nq.mean(), 0.0)
shrink = var_b / (var_b + s_w ** 2 / nq.mean())
mq_blup = mq.mean() + shrink * (mq - mq.mean())
print(f"s21 within-question SD {s_w:.4f}, between-question SD {np.sqrt(var_b):.4f}, shrink factor {shrink:.3f}")
for alpha in (0.05, 0.10):
    t = np.sort(s1)[::-1][int(np.floor(alpha * n))]
    for nm, mloc in (("plug-in", mq), ("shrunk", mq_blup)):
        exp_rows = 194 * stats.norm.sf((t - mloc) / s_w)
        print(f"alpha {alpha:.2f} tau1 {t:.4f}, {nm}: expected calibration rows with s21 > tau1 about {exp_rows.sum():.1f}; "
              f"P(guard holds) about {np.exp(-exp_rows.sum()):.3f} (Poisson)")
