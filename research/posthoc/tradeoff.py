"""Trade-off curves: strict answer rate against false-retrieval rate, from the held-out rows.

Post hoc: computed after the held-out run of Amendment 2, with code written after its
outputs existed. Nothing here was pre-registered. This module reads
``rows_<scorer>.csv.gz`` of the run, ``readings.json`` and the frozen config; the dataset
is not read and nothing is embedded or scored.

Per scorer, at the native size, 10x and 100x, and for three statistics of the top scores
(the top score, the margin between the top two, the gap statistic ``R_k`` with ``k = 20``):

- *the curve*: for each target level on a grid, the threshold is the matched rule of
  Section 8.1 on the held-out null rows themselves (at most ``floor(level * rows)`` of them
  above it), and the curve records the realised false-retrieval rate and the strict answer
  rate on the answerable rows at that threshold;
- *the readings*: the same at four levels, with the share of the top-1 ceiling, and with
  intervals from the run's bootstrap (8.2.7), the threshold refitted in every resample.

Every threshold is set on the rows it is scored on, with their labels. The curve is an
in-sample reference for what a threshold on that statistic could reach at each level, not
the performance of a rule that could be deployed. At level 0.05 the top-score curve is the
run's in-sample oracle (O-ho, 8.2.4); ``main`` checks that the two agree exactly.
"""

from __future__ import annotations

import csv
import json
import logging
import math
import sys
from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import Any

import numpy as np
from numpy.typing import NDArray

from research.abstention.amendment2.heldout_stats import (
    interval,
    memory_table,
    weighted_matched_threshold,
)
from research.abstention.experiments.common import REPO_ROOT, read_csv_gz
from research.abstention.stats import block_statistic
from research.posthoc.f4_check import CONFIG, HELDOUT, LABEL, bootstrap_weights

LOGGER = logging.getLogger("posthoc-tradeoff")
OUT = REPO_ROOT / "research/abstention/results/posthoc_tradeoff"
SIZES = ("N0", "10x", "100x")
STATISTICS = ("top_score", "margin", "gap")
LEVELS = ("0.01", "0.05", "0.1", "0.2")
GRID = tuple(f"{step / 200:.3f}" for step in range(1, 61))  # 0.005, 0.010, ..., 0.300
ORACLE_LEVEL = "0.05"  # the level of the run's in-sample oracle
CURVE_COLUMNS = (
    "scorer", "size", "statistic", "target", "threshold", "null_fires", "null_rows", "frr",
    "strict_fires", "answer_rows", "strict", "plain",
)  # fmt: skip

FloatArray = NDArray[np.float64]
Cells = Mapping[str, Any]
Reading = dict[str, Any]
Weights = tuple[FloatArray, FloatArray]


def statistic_values(top: FloatArray) -> dict[str, FloatArray]:
    """Per row of decreasing top-21 scores: the top score, the margin and the gap statistic.

    An undefined gap statistic (rows whose lower spacings are all zero) is ``-inf``, so it
    never fires (8.2.8).
    """
    scores = np.asarray(top, dtype=np.float64)
    gap = np.nan_to_num(block_statistic(scores), nan=-math.inf)
    return {"top_score": scores[:, 0], "margin": scores[:, 0] - scores[:, 1], "gap": gap}


def allowed_fires(level: Fraction, weighted_rows: float) -> int:
    """``floor(level * weighted_rows)``, exactly (the in-sample oracle's count, 8.2.4)."""
    return int(level * round(weighted_rows) // 1)


def _rate(weights: FloatArray, fired: NDArray[np.bool_]) -> float:
    total = float(weights.sum())
    return float(np.dot(weights, fired)) / total if total > 0 else math.nan


def operating_point(
    null: Cells, answer: Cells, weights: Weights, statistic: str, level: Fraction
) -> dict[str, float]:
    """The matched threshold on the weighted nulls at ``level``, and the rates it gives.

    ``weights`` are the row weights of the null and the answerable rows. ``frr``: weighted
    nulls strictly above the threshold; ``plain``: answerable rows above it; ``strict``:
    those whose top item is evidence.
    """
    null_w, answer_w = weights
    values = null["values"][statistic]
    threshold = weighted_matched_threshold(
        values, null_w, allowed_fires(level, float(null_w.sum()))
    )
    fired = answer["values"][statistic] > threshold
    return {
        "threshold": threshold,
        "frr": _rate(null_w, values > threshold),
        "plain": _rate(answer_w, fired),
        "strict": _rate(answer_w, fired & answer["evidence"]),
    }


def _unit(cell: Cells) -> FloatArray:
    return np.ones(len(cell["question"]), dtype=np.float64)


def curve(null: Cells, answer: Cells, statistic: str) -> list[dict[str, Any]]:
    """One point per level of ``GRID`` at unit weights, with the counts behind each rate."""
    weights = (_unit(null), _unit(answer))
    points = []
    for target in GRID:
        found = operating_point(null, answer, weights, statistic, Fraction(target))
        fired = answer["values"][statistic] > found["threshold"]
        null_fired = null["values"][statistic] > found["threshold"]
        points.append(
            {
                "target": target,
                "threshold": found["threshold"],
                "null_fires": int(np.count_nonzero(null_fired)),
                "null_rows": len(null["question"]),
                "frr": found["frr"],
                "strict_fires": int(np.count_nonzero(fired & answer["evidence"])),
                "answer_rows": len(answer["question"]),
                "strict": found["strict"],
                "plain": found["plain"],
            }
        )
    return points


def _with_share(
    null: Cells, answer: Cells, weights: FloatArray, key: tuple[str, Fraction]
) -> Reading:
    row_weights = (weights[null["question"]], weights[answer["question"]])
    found = operating_point(null, answer, row_weights, *key)
    ceiling = _rate(row_weights[1], answer["evidence"])
    share = found["strict"] / ceiling if ceiling > 0 else math.nan
    return {**found, "ceiling": ceiling, "share": share}


def level_summary(
    null: Cells, answer: Cells, weights: NDArray[np.int64], statistic: str, level: Fraction
) -> Reading:
    """Point values and bootstrap intervals at one level; the threshold refitted per resample.

    ``weights`` is ``(resamples, questions)`` multiplicities. ``share`` is the strict answer
    rate over the top-1 ceiling, both taken in the same resample.
    """
    key = (statistic, level)
    point = _with_share(null, answer, np.ones(weights.shape[1]), key)
    drawn = [_with_share(null, answer, row.astype(np.float64), key) for row in weights]
    return {
        name: {"point": value, **interval(np.array([d[name] for d in drawn], dtype=np.float64))}
        for name, value in point.items()
    }


def _cells(table: Any, index: Mapping[str, int], size: str) -> tuple[Cells, Cells]:
    values = statistic_values(table.top)

    def cell(category: str) -> Cells:
        rows = table.cell(category, size)
        return {
            "question": np.array([index[q] for q in table.query_id[rows]], dtype=np.intp),
            "values": {name: found[rows] for name, found in values.items()},
            "evidence": table.top_is_evidence[rows],
        }

    return cell("I-a"), cell("III")


def scorer_reading(
    rows: Sequence[Mapping[str, str]], weights: NDArray[np.int64]
) -> tuple[Reading, list[dict[str, Any]]]:
    """One scorer: the readings at ``LEVELS`` per size and statistic, and its curve points."""
    table = memory_table(rows)
    ids = sorted(set(table.query_id[table.category == "I-a"].tolist()))
    if len(ids) != weights.shape[1]:
        raise ValueError(f"{len(ids)} question ids, {weights.shape[1]} clusters")
    index = {query_id: position for position, query_id in enumerate(ids)}
    sizes: Reading = {}
    points = []
    for size in SIZES:
        null, answer = _cells(table, index, size)
        sizes[size] = {
            statistic: {
                level: level_summary(null, answer, weights, statistic, Fraction(level))
                for level in LEVELS
            }
            for statistic in STATISTICS
        }
        for statistic in STATISTICS:
            points += [
                {"size": size, "statistic": statistic, **point}
                for point in curve(null, answer, statistic)
            ]
    return {"sizes": sizes}, points


def oracle_deviations(
    scorer: str, ours: Mapping[str, Any], committed: Mapping[str, Any]
) -> list[str]:
    """Where the top-score readings at 0.05 differ from the run's in-sample oracle (O-ho).

    Point and both interval ends of the false-retrieval rate and the strict answer rate, at
    every size: equal values show that the rows, the matched rule and the bootstrap draws
    are the run's.
    """
    found = []
    for size, by_statistic in ours["sizes"].items():
        mine = by_statistic["top_score"][ORACLE_LEVEL]
        theirs = committed["sizes"][ORACLE_LEVEL][size]
        for kind in ("frr", "strict"):
            for part in ("point", "ci_low", "ci_high"):
                a, b = mine[kind][part], theirs[f"{kind}/O-ho"][part]
                if a != b:
                    found.append(f"{scorer} {size} {kind} {part}: {a} != {b}")
    return found


def _spanned(reading: Mapping[str, Any]) -> str:
    return f"{reading['point']:.3f} [{reading['ci_low']:.3f}, {reading['ci_high']:.3f}]"


def _summary(result: Mapping[str, Any]) -> str:
    lines = [
        "# Trade-off: strict answer rate against false-retrieval rate (held-out rows)",
        "",
        f"Label: **{LABEL}**.",
        "",
        "Generated by `research/posthoc/tradeoff.py` from `rows_<scorer>.csv.gz` of the "
        "held-out run; the dataset was not read. For each statistic the threshold is the "
        "matched rule of Section 8.1 on the held-out null rows themselves, at most "
        "`floor(level * rows)` of them above it. Every threshold is therefore set in-sample "
        "with labels: these are reference points, not rules that could be deployed. "
        "Intervals: the run's 10,000 bootstrap draws of the 301 held-out ids, the threshold "
        "refitted in every resample. At level 0.05 the top-score readings equal the run's "
        "committed in-sample oracle (`O-ho`) exactly (checked on every run of this script). "
        "`curves.csv` holds the curve on a grid of levels from 0.005 to 0.300.",
        "",
        "Share: the strict answer rate over the top-1 ceiling, taken in the same resample.",
    ]
    for scorer, reading in result["scorers"].items():
        lines += [
            "",
            f"## {scorer}",
            "",
            "| size | statistic | level | realised FRR | strict answer rate [95%] | "
            "top-1 ceiling | share of the ceiling [95%] |",
            "|---|---|---|---|---|---|---|",
        ]
        for size in SIZES:
            for statistic in STATISTICS:
                for level in LEVELS:
                    cell = reading["sizes"][size][statistic][level]
                    lines.append(
                        f"| {size} | {statistic} | {level} | {cell['frr']['point']:.4f} | "
                        f"{_spanned(cell['strict'])} | {cell['ceiling']['point']:.3f} | "
                        f"{_spanned(cell['share'])} |"
                    )
    return "\n".join([*lines, ""])


def _write_curves(points: Sequence[Mapping[str, Any]]) -> None:
    with (OUT / "curves.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CURVE_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(points)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    config = json.loads(CONFIG.read_text())
    resamples = int(config["seeds"]["bootstrap_resamples"])
    clusters = int(config["constants"]["expected_counts"]["heldout_questions"])
    committed = json.loads((HELDOUT / "readings.json").read_text())["scorers"]
    scorers: dict[str, Reading] = {}
    points: list[dict[str, Any]] = []
    for scorer in config["constants"]["scorer_order"]:
        weights, digest = bootstrap_weights(
            config["constants"]["stream_keys"][scorer], clusters, resamples
        )
        if digest != config["draw_digests"][scorer]["bootstrap"]:
            raise ValueError(f"{scorer}: the bootstrap draws differ from the frozen digest")
        rows = read_csv_gz(HELDOUT / f"rows_{scorer}.csv.gz")
        scorers[scorer], found = scorer_reading(rows, weights)
        differing = oracle_deviations(scorer, scorers[scorer], committed[scorer])
        if differing:
            raise ValueError(f"top-score readings differ from the run's oracle: {differing[:5]}")
        points += [{"scorer": scorer, **point} for point in found]
        LOGGER.info("%s: done", scorer)
    result = {
        "label": LABEL,
        "thresholds": "in-sample: matched on the held-out null rows the rates are read on",
        "levels": list(LEVELS),
        "bootstrap_resamples": resamples,
        "top_score_at_0.05_equals_the_run_oracle": True,
        "scorers": scorers,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "readings.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    (OUT / "SUMMARY.md").write_text(_summary(result))
    _write_curves(points)
    return 0


if __name__ == "__main__":
    sys.exit(main())
