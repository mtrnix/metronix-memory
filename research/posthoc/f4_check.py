"""Post hoc recheck of F4's p-values, from the committed held-out rows only.

Written after the held-out outputs of Amendment 2 existed (``docs/research/PROPOSAL.md``
8.2.10); not part of the frozen code. The run reported ``p_F4 = 1.0000`` in all 18 cells of
the three dense scorers. With ``p_F4 = (1 + #{b: FRR*_b <= alpha}) / (B + 1)`` (Section 8,
F4), that value means no bootstrap resample had the gap test's FRR above alpha. This module
recomputes it without the run's analysis code:

- the gap test's p-value is written out from Section 5.1 (``k = 20``, ``j = 1``);
- the bootstrap draws are drawn again from the recorded seed, and their digest is compared
  with the one frozen in the config;
- each cell's point FRR and ``p_F4`` are compared with ``readings.json``.

Reads ``rows_<scorer>.csv.gz``, ``readings.json`` and the frozen config. No dataset, no text.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sys
from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import Any

import numpy as np
from numpy.typing import NDArray

from research.abstention.experiments.common import REPO_ROOT, cell_rng, read_csv_gz

LOGGER = logging.getLogger("posthoc-f4")
LABEL = "post hoc: computed after the held-out run, with code written after its outputs existed"
HELDOUT = REPO_ROOT / "research/abstention/results/amend2_heldout"
CONFIG = REPO_ROOT / "research/abstention/config/amendment2_frozen.json"
OUT = REPO_ROOT / "research/abstention/results/posthoc_f4"
K = 20
SIZES = ("N0", "10x", "100x")  # F4's cells (Section 8, F4)
ALPHAS = ("0.05", "0.1")
CHECKED_ROLES = ("decides", "replication")  # the 18 cells; BM25 (scope) is listed beside
SCORE_COLUMNS = tuple(f"s{i:02d}" for i in range(1, K + 2))

FloatArray = NDArray[np.float64]
Cell = dict[str, Any]


def gap_p_values(top: FloatArray) -> FloatArray:
    """``p_k = (1 + R_k/(k-1))^-(k-1)`` per row of decreasing top-21 scores (Section 5.1).

    ``D_i = i (s_(i) - s_(i+1))`` and ``R_k = D_1 / mean(D_2..D_k)`` with ``k = 20``; NaN
    where ``D_2..D_k`` are all zero (the statistic is undefined and never fires, 8.2.8).
    """
    scores = np.asarray(top, dtype=np.float64)
    if scores.ndim != 2 or scores.shape[1] != K + 1:
        raise ValueError(f"need rows of {K + 1} scores, got shape {scores.shape}")
    spacings = np.arange(1, K + 1) * (scores[:, :K] - scores[:, 1:])
    denominator = spacings[:, 1:].mean(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(denominator > 0, spacings[:, 0] / denominator, np.nan)
    return np.asarray((1 + ratio / (K - 1)) ** -(K - 1), dtype=np.float64)


def cell_check(
    p_values: FloatArray, question: NDArray[np.intp], weights: NDArray[np.int64], alpha: Fraction
) -> Cell:
    """One F4 cell: the point FRR and how many resamples have ``FRR*`` above ``alpha``.

    ``question`` gives each I-a row's cluster; ``weights`` is ``(resamples, clusters)``
    multiplicities. ``FRR*_b > alpha`` is decided on whole numbers, as
    ``fires * q > p * rows`` for ``alpha = p / q``.
    """
    multiplicities = np.asarray(weights, dtype=np.int64)
    clusters = multiplicities.shape[1]
    fired = np.nan_to_num(np.asarray(p_values, dtype=np.float64), nan=2.0) <= float(alpha)
    rows_q = np.bincount(question, minlength=clusters).astype(np.int64)
    fires_q = np.bincount(question, weights=fired, minlength=clusters).astype(np.int64)
    rows_star, fires_star = multiplicities @ rows_q, multiplicities @ fires_q
    above = int(np.count_nonzero(fires_star * alpha.denominator > alpha.numerator * rows_star))
    resamples = int(multiplicities.shape[0])
    return {
        "rows": int(rows_q.sum()),
        "fires": int(fires_q.sum()),
        "point_frr": float(fires_q.sum() / rows_q.sum()),
        "resamples": resamples,
        "resamples_above_alpha": above,
        "max_frr_star": float(np.max(fires_star / rows_star)),
        "p_f4": (1 + resamples - above) / (resamples + 1),
    }


def deviations(cells: Sequence[Mapping[str, Any]]) -> list[str]:
    """Every way a cell fails the explanation "no resample above alpha, numbers as committed"."""
    found = []
    for cell in cells:
        name = f"{cell['scorer']} {cell['size']}/{cell['alpha']}"
        if cell["resamples_above_alpha"]:
            count = cell["resamples_above_alpha"]
            found.append(f"{name}: {count} resamples have the gap test's FRR above alpha")
        for key, what in (("point_frr", "point FRR"), ("p_f4", "p_F4")):
            if cell[key] != cell[f"committed_{key}"]:
                committed = cell[f"committed_{key}"]
                found.append(f"{name}: {what} {cell[key]} differs from the committed {committed}")
    return found


def bootstrap_weights(stream_key: str, clusters: int, resamples: int) -> tuple[Any, str]:
    """The run's bootstrap multiplicities, drawn again, and the SHA-256 of the draws (8.2.7)."""
    rng = cell_rng("amend2-bootstrap", stream_key)
    draws = rng.integers(0, clusters, size=(resamples, clusters)).astype(np.intp)
    digest = hashlib.sha256(np.ascontiguousarray(draws, dtype="<i8").tobytes()).hexdigest()
    offsets = draws + clusters * np.arange(resamples)[:, None]
    counts = np.bincount(offsets.ravel(), minlength=resamples * clusters)
    return counts.reshape(resamples, clusters).astype(np.int64), digest


def scorer_cells(
    scorer: str,
    rows: Sequence[Mapping[str, str]],
    weights: NDArray[np.int64],
    f4: Mapping[str, Any],
) -> list[Cell]:
    """The six F4 cells of one scorer, each beside the committed point FRR and ``p_F4``."""
    null = [row for row in rows if row["category"] == "I-a"]
    ids = sorted({row["query_id"] for row in null})
    if len(ids) != weights.shape[1]:
        raise ValueError(f"{scorer}: {len(ids)} question ids, {weights.shape[1]} clusters")
    index = {query_id: position for position, query_id in enumerate(ids)}
    cells = []
    for size in SIZES:
        sized = [row for row in null if row["size"] == size]
        top = np.array([[float(row[c]) for c in SCORE_COLUMNS] for row in sized])
        question = np.array([index[row["query_id"]] for row in sized], dtype=np.intp)
        p_values = gap_p_values(top)
        for alpha in ALPHAS:
            cells.append(
                {
                    "scorer": scorer,
                    "size": size,
                    "alpha": alpha,
                    **cell_check(p_values, question, weights, Fraction(alpha)),
                    "committed_point_frr": f4["point_frr"][alpha][size]["point"],
                    "committed_p_f4": f4["cells"][f"{size}/{alpha}"],
                }
            )
    return cells


def _summary(checked: Sequence[Cell], beside: Sequence[Cell], problems: Sequence[str]) -> str:
    header = (
        "| scorer | size | alpha | fires | rows | point FRR | largest FRR* | "
        "resamples above alpha | p_F4 | as committed |\n|---|---|---|---|---|---|---|---|---|---|"
    )

    def line(cell: Cell) -> str:
        same = all(cell[key] == cell[f"committed_{key}"] for key in ("point_frr", "p_f4"))
        return (
            f"| {cell['scorer']} | {cell['size']} | {cell['alpha']} | {cell['fires']} | "
            f"{cell['rows']} | {cell['point_frr']:.4f} | {cell['max_frr_star']:.4f} | "
            f"{cell['resamples_above_alpha']} of {cell['resamples']} | {cell['p_f4']:.4f} | "
            f"{'yes' if same else 'NO'} |"
        )

    verdict = (
        "Every one of the 18 cells fits the explanation: no resample has the gap test's FRR "
        "above alpha, and each point FRR and p_F4 equals the committed reading."
        if not problems
        else "NOT every cell fits the explanation:\n\n" + "\n".join(f"- {p}" for p in problems)
    )
    return "\n".join(
        [
            "# F4 recheck from the committed held-out rows",
            "",
            f"Label: **{LABEL}**.",
            "",
            "Generated by `research/posthoc/f4_check.py` from `rows_<scorer>.csv.gz`, "
            "`readings.json` and the frozen config. The gap test's p-value is recomputed from "
            "Section 5.1 and the bootstrap draws from the recorded seed (their digest equals "
            "the frozen one). `p_F4 = (1 + #{b: FRR*_b <= alpha}) / (B + 1)`.",
            "",
            "## The 18 cells of the dense scorers",
            "",
            header,
            *(line(cell) for cell in checked),
            "",
            verdict,
            "",
            "## BM25 (scope statement, no label), listed beside",
            "",
            header,
            *(line(cell) for cell in beside),
            "",
        ]
    )


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    config = json.loads(CONFIG.read_text())
    readings = json.loads((HELDOUT / "readings.json").read_text())
    resamples = int(config["seeds"]["bootstrap_resamples"])
    clusters = int(config["constants"]["expected_counts"]["heldout_questions"])
    checked: list[Cell] = []
    beside: list[Cell] = []
    for scorer in config["constants"]["scorer_order"]:
        weights, digest = bootstrap_weights(
            config["constants"]["stream_keys"][scorer], clusters, resamples
        )
        if digest != config["draw_digests"][scorer]["bootstrap"]:
            raise ValueError(f"{scorer}: the bootstrap draws differ from the frozen digest")
        rows = read_csv_gz(HELDOUT / f"rows_{scorer}.csv.gz")
        cells = scorer_cells(scorer, rows, weights, readings["scorers"][scorer]["f4"])
        role = config["constants"]["roles"][scorer]
        (checked if role in CHECKED_ROLES else beside).extend(cells)
        LOGGER.info("%s: %d cells", scorer, len(cells))
    problems = deviations(checked)
    OUT.mkdir(parents=True, exist_ok=True)
    result = {"label": LABEL, "cells": checked, "bm25_beside": beside, "deviations": problems}
    (OUT / "f4_check.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    (OUT / "SUMMARY.md").write_text(_summary(checked, beside, problems))
    for problem in problems:
        LOGGER.error(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
