"""Gate review of 2026-12-06: how many scores per calibration pair make K_q(t) exact (8.2.3).

Development data only. Reads the committed calibration pairs of the first development run
(top 21 per pair, for tau_1) and recomputes every development pair's full score vector: the
dense scorers' from the development stage's embedding cache (an encoder call raises:
nothing is embedded), BM25's from the development texts with the statistics frozen on the
development split (8.2.8).

Per scorer:
- t_low = the smallest tau_1 at alpha 0.10 over the full fit, the two gate folds and the
  2,000 development multisets of the procedure resamples (8.2.7), drawn first from
  cell_rng("amend2-procedure", scorer) with bootstrap_draws(199, 2000, rng);
- k = the smallest depth >= 21 at which every pair's k-th score is <= t_low.

Run from the repository root: PYTHONPATH=. .venv/bin/python <this file> > depth_check.log
"""
import json
import time
from pathlib import Path

import numpy as np

from benchmarks.longmemeval.scripts import dataset
from research.abstention.amendment2.estimator import fold_of, tau_hat
from research.abstention.amendment2.memories import calibration_pairs
from research.abstention.data.longmemeval import VARIANT, build_corpus, development_ids
from research.abstention.embed import DEFAULT_CACHE
from research.abstention.experiments import amend2_dev as dev
from research.abstention.experiments.common import cell_rng, read_csv_gz
from research.abstention.experiments.step2_analysis import bootstrap_draws

FIRST_RUN = Path("research/abstention/results/amend2_dev")
RESAMPLES, ALPHA_LOW, MIN_DEPTH = 2000, 0.10, 21


def never(texts):
    raise RuntimeError("embedding cache miss: this check embeds nothing")


raw = dataset.load_dataset(VARIANT)
ids = development_ids(raw)
assert len(ids) == 199
dev_raw = [e for e in raw if e["question_id"] in set(ids)]
corpus = build_corpus(dev_raw, frozenset(ids))
table = dev.ItemTable.build(corpus)
pairs = [(q, h, dev._rows_of(table, items)) for q, h, items in calibration_pairs(corpus, ids)]
print(f"development questions {len(ids)}; calibration pairs {len(pairs)}")
for name, spec in dev.SCORERS.items():
    start = time.time()
    cal = dev._calibration(read_csv_gz(FIRST_RUN / f"calibration_pairs_{name}.csv.gz"))
    questions = cal.questions
    draws = bootstrap_draws(len(questions), RESAMPLES, cell_rng("amend2-procedure", name))
    fits = {"full": tau_hat(cal, 1, ALPHA_LOW)}
    for fold in (0, 1):
        weights = {q: 1 for q in questions if fold_of(q) == fold}
        fits[f"fold {fold}"] = tau_hat(cal, 1, ALPHA_LOW, weights)
    resampled = []
    for draw in draws:
        counts = np.bincount(draw, minlength=len(questions))
        weights = {q: int(c) for q, c in zip(questions, counts, strict=True) if c}
        resampled.append(tau_hat(cal, 1, ALPHA_LOW, weights))
    resampled = np.array(resampled)
    t_low = min(min(fits.values()), float(resampled.min()))
    if spec is None:
        score_of, _ = dev.bm25_scores(corpus, ids, table)
    else:
        score_of, _ = dev.dense_scores(spec, corpus, ids, table, DEFAULT_CACHE, never)
    above, above_tau1, s21, current = [], [], [], None
    for q, _, rows in pairs:
        if q != current:
            current, scores = q, score_of(q)
        values = scores[rows]
        above.append(int(np.count_nonzero(values > t_low)))
        above_tau1.append(int(np.count_nonzero(values > fits["full"])))
        s21.append(float(np.sort(values)[-MIN_DEPTH]))
    above, above_tau1, s21 = np.array(above), np.array(above_tau1), np.array(s21)
    stored = cal.top
    assert np.array_equal(stored[:, 20], s21), "recomputed rank 21 differs from the first run"
    depth = np.maximum(MIN_DEPTH, above + 1)
    k = int(depth.max())
    print(f"\n{name} ({time.time() - start:.0f} s)")
    print("  tau_1 at alpha 0.10:", json.dumps({key: round(v, 6) for key, v in fits.items()}))
    print(f"  resampled tau_1 at alpha 0.10: min {resampled.min():.6f}, 1st percentile "
          f"{np.quantile(resampled, 0.01):.6f}, median {np.median(resampled):.6f}")
    print(f"  t_low {t_low:.6f}")
    print(f"  pairs with more than 20 scores above t_low: {int((above > 20).sum())}; "
          f"largest count {int(above.max())}")
    print(f"  k = {k}; pairs needing more than 21 scores: {int((depth > 21).sum())}; "
          f"scores stored beyond rank 21 with a per-pair depth: {int((depth - 21).sum())}")
    print(f"  rank 21 equals the committed value on all {len(pairs)} pairs: True (asserted)")
    print(f"  pairs with rank 21 above the first run's tau_1 at 0.10 ({fits['full']:.6f}): "
          f"{int((s21 > fits['full']).sum())}; of them, with more than 21 items above it: "
          f"{int(((s21 > fits['full']) & (above_tau1 > MIN_DEPTH)).sum())} "
          f"(counts above it: {sorted(above_tau1[s21 > fits['full']].tolist())})")
