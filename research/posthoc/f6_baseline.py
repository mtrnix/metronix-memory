"""F6: the meta-recognition baseline against the gap test, from the committed held-out rows.

Post hoc: computed after the held-out run of Amendment 2, with code written after its
outputs existed (``docs/research/PROPOSAL.md`` Section 8, row F6; 8.2.10: "F6, as written").
The held-out runner had no meta-recognition baseline, so the run's outputs hold no F6
reading. This module computes one from ``rows_<scorer>.csv.gz`` alone; the dataset is not
read and nothing is embedded or scored.

Per scorer, size and alpha in {0.05, 0.10}, on held-out I-a (FRR) and III (answer rates):

- *deployed*: meta-recognition at ``delta = 1 - alpha`` (``meta_recognition.fires``) beside
  the gap test at ``p <= alpha`` (``k = 20``, ``j = 1``), with paired differences;
- *matched*: the meta-recognition statistic thresholded in-sample on the I-a rows to at most
  the gap test's fires (the matched rule of Section 8.1), so that answer rates are compared
  at one FRR;
- at the paper's own ``delta = 1 - 1e-8``: point rates only.

Intervals: the run's bootstrap (8.2.7), the same 10,000 draws of the 301 held-out ids.

F6 reads "Meta-recognition matches the gap test on FRR and answer rate at every size". The
proposal fixes no rule for "matches". The rule used here was written after the outputs
existed and is labelled so: at a size the two match if the 95% intervals of both deployed
differences (FRR, and the answer rate of Section 5.1) contain 0; F6 holds for a scorer if
they match at every one of the five sizes. Every number behind it is reported.
"""

from __future__ import annotations

import json
import logging
import math
import sys
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
from numpy.typing import NDArray

from research.abstention.amendment2.heldout_stats import (
    interval,
    memory_table,
    weighted_matched_threshold,
)
from research.abstention.experiments.common import REPO_ROOT, read_csv_gz, write_csv_gz
from research.posthoc.f4_check import CONFIG, HELDOUT, LABEL, bootstrap_weights
from research.posthoc.meta_recognition import fires, statistic

LOGGER = logging.getLogger("posthoc-f6")
OUT = REPO_ROOT / "research/abstention/results/posthoc_f6"
SIZES = ("N0", "3x", "10x", "30x", "100x")
ALPHAS = ("0.05", "0.1")
PAPER_ALPHA = 1e-8  # the paper: "good performance is often achieved using delta = 1 - 10^-8"
RULES = ("meta", "gap", "meta_matched")
DEPLOYED_DIFFERENCES = ("frr", "plain", "strict")  # meta minus gap
MATCHED_DIFFERENCES = ("plain", "strict")  # meta_matched minus gap
MATCH_RULE = (
    "defined after the outputs existed: at a size, the 95% intervals of the deployed "
    "differences in FRR and in the answer rate (Section 5.1) both contain 0; F6 holds if "
    "so at every size"
)

FloatArray = NDArray[np.float64]
Cells = Mapping[str, Any]
Reading = dict[str, Any]


def _rate(weights: FloatArray, fired: NDArray[np.bool_]) -> float:
    total = float(weights.sum())
    return float(np.dot(weights, fired)) / total if total > 0 else math.nan


def cell_reading(
    null: Cells, answer: Cells, weights: FloatArray, alpha: float
) -> dict[str, float]:
    """Every rate of one size and alpha under question ``weights``.

    ``null`` (I-a) and ``answer`` (III) hold per row the question index, the
    meta-recognition statistic ``z`` and whether the gap test fired; ``answer`` also holds
    ``evidence``. The matched threshold leaves at most the gap test's weighted fires above it.
    """
    null_w, answer_w = weights[null["question"]], weights[answer["question"]]
    z_null = np.nan_to_num(null["z"], nan=-math.inf)
    z_answer = np.nan_to_num(answer["z"], nan=-math.inf)
    allowed = float(np.dot(null_w, null["gap_fired"]))
    tau = weighted_matched_threshold(z_null, null_w, allowed)
    fired = {
        "meta": (fires(null["z"], alpha), fires(answer["z"], alpha)),
        "gap": (null["gap_fired"], answer["gap_fired"]),
        "meta_matched": (z_null > tau, z_answer > tau),
    }
    reading = {"threshold/meta_matched": tau}
    for rule, (on_null, on_answer) in fired.items():
        reading[f"frr/{rule}"] = _rate(null_w, on_null)
        reading[f"plain/{rule}"] = _rate(answer_w, on_answer)
        reading[f"strict/{rule}"] = _rate(answer_w, on_answer & answer["evidence"])
    return reading


def matches(frr_difference: Mapping[str, Any], answer_difference: Mapping[str, Any]) -> bool:
    """Post hoc rule: both 95% intervals of meta minus gap contain 0 (``MATCH_RULE``)."""
    return all(
        d["ci_low"] <= 0 <= d["ci_high"] for d in (frr_difference, answer_difference)
    )  # fmt: skip


def _difference(
    point: Mapping[str, float], stars: Mapping[str, FloatArray], a: str, b: str
) -> Reading:
    return {"point": point[a] - point[b], **interval(stars[a] - stars[b])}


def cell_summary(null: Cells, answer: Cells, weights: NDArray[np.int64], alpha: float) -> Reading:
    """Point values, intervals and paired differences of one size and alpha."""
    clusters = weights.shape[1]
    point = cell_reading(null, answer, np.ones(clusters), alpha)
    drawn = [cell_reading(null, answer, row.astype(np.float64), alpha) for row in weights]
    stars = {key: np.array([r[key] for r in drawn], dtype=np.float64) for key in point}
    summary: Reading = {key: {"point": point[key], **interval(stars[key])} for key in point}
    for kind in DEPLOYED_DIFFERENCES:
        summary[f"difference/{kind}/meta-gap"] = _difference(
            point, stars, f"{kind}/meta", f"{kind}/gap"
        )
    for kind in MATCHED_DIFFERENCES:
        summary[f"difference/{kind}/meta_matched-gap"] = _difference(
            point, stars, f"{kind}/meta_matched", f"{kind}/gap"
        )
    paper = cell_reading(null, answer, np.ones(clusters), PAPER_ALPHA)
    summary["paper_delta"] = {k: paper[f"{k}/meta"] for k in ("frr", "plain", "strict")}
    return summary


def _cells(
    table: Any, z: FloatArray, index: Mapping[str, int], size: str, alpha: float
) -> tuple[Cells, Cells]:
    gap_fired = np.nan_to_num(table.p_value, nan=2.0) <= alpha

    def cell(category: str) -> Cells:
        rows = table.cell(category, size)
        return {
            "question": np.array([index[q] for q in table.query_id[rows]], dtype=np.intp),
            "z": z[rows],
            "gap_fired": gap_fired[rows],
            "evidence": table.top_is_evidence[rows],
        }

    return cell("I-a"), cell("III")


def scorer_reading(
    rows: Sequence[Mapping[str, str]], weights: NDArray[np.int64]
) -> tuple[Reading, FloatArray]:
    """One scorer: every size and alpha, the F6 reading per alpha, and the per-row statistic."""
    table = memory_table(rows)
    z = statistic(table.top)
    ids = sorted(set(table.query_id[table.category == "I-a"].tolist()))
    if len(ids) != weights.shape[1]:
        raise ValueError(f"{len(ids)} question ids, {weights.shape[1]} clusters")
    index = {query_id: position for position, query_id in enumerate(ids)}
    sizes = {
        alpha: {
            size: cell_summary(*_cells(table, z, index, size, float(alpha)), weights, float(alpha))
            for size in SIZES
        }
        for alpha in ALPHAS
    }
    f6 = {}
    for alpha in ALPHAS:
        by_size = {
            size: matches(
                sizes[alpha][size]["difference/frr/meta-gap"],
                sizes[alpha][size]["difference/plain/meta-gap"],
            )
            for size in SIZES
        }
        f6[alpha] = {"matches": by_size, "holds": all(by_size.values())}
    undefined = int(np.count_nonzero(np.isnan(z)))
    return {"sizes": sizes, "f6": f6, "undefined_statistics": undefined}, z


def gap_deviations(
    scorer: str, ours: Mapping[str, Any], committed: Mapping[str, Any]
) -> list[str]:
    """Where this module's gap-test rates differ from the run's committed ``gap_deployed``.

    Point and both interval ends of FRR, answer rate and strict rate, at every size and
    alpha: equal values show that the rows, the statistic and the bootstrap draws are the
    run's.
    """
    found = []
    for alpha, by_size in ours["sizes"].items():
        for size, cell in by_size.items():
            theirs = committed["sizes"][alpha][size]
            for kind in ("frr", "plain", "strict"):
                for part in ("point", "ci_low", "ci_high"):
                    mine, run = cell[f"{kind}/gap"][part], theirs[f"{kind}/gap_deployed"][part]
                    if mine != run:
                        found.append(f"{scorer} {alpha}/{size} {kind} {part}: {mine} != {run}")
    return found


def _signed(reading: Mapping[str, Any]) -> str:
    return f"{reading['point']:+.3f} [{reading['ci_low']:+.3f}, {reading['ci_high']:+.3f}]"


def _summary(result: Mapping[str, Any]) -> str:
    lines = [
        "# F6: meta-recognition against the gap test (held-out rows)",
        "",
        f"Label: **{LABEL}**.",
        "",
        "Generated by `research/posthoc/f6_baseline.py` from `rows_<scorer>.csv.gz` of the "
        "held-out run; the dataset was not read. Meta-recognition: Scheirer et al. (2011), "
        "Algorithm 1, with libMR's conventions (`research/posthoc/meta_recognition.py`): "
        "a two-parameter Weibull fitted by maximum likelihood to ranks 2..21, shifted so "
        "that rank 21 equals 1; it fires when the fitted CDF at the top score exceeds "
        "delta. Intervals: the run's 10,000 bootstrap draws of the 301 held-out ids. The "
        "gap test's rates and intervals computed here equal the run's committed "
        "`gap_deployed` readings exactly (checked on every run of this script).",
        "",
        f'The rule for "matches" is {result["match_rule"]}.',
    ]
    for alpha in ALPHAS:
        lines += [
            "",
            f"## alpha = {alpha}: deployed (delta = 1 - alpha against p <= alpha)",
            "",
            "| scorer | size | FRR meta | FRR gap | FRR difference [95%] | answer rate meta | "
            "answer rate gap | answer-rate difference [95%] | strict meta | strict gap | "
            "matches |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for scorer, reading in result["scorers"].items():
            for size in SIZES:
                cell = reading["sizes"][alpha][size]
                lines.append(
                    f"| {scorer} | {size} | {cell['frr/meta']['point']:.3f} | "
                    f"{cell['frr/gap']['point']:.3f} | "
                    f"{_signed(cell['difference/frr/meta-gap'])} | "
                    f"{cell['plain/meta']['point']:.3f} | {cell['plain/gap']['point']:.3f} | "
                    f"{_signed(cell['difference/plain/meta-gap'])} | "
                    f"{cell['strict/meta']['point']:.3f} | {cell['strict/gap']['point']:.3f} | "
                    f"{'yes' if reading['f6'][alpha]['matches'][size] else 'no'} |"
                )
        lines += [
            "",
            "F6 by the post hoc rule: "
            + "; ".join(
                f"{scorer} {'holds' if reading['f6'][alpha]['holds'] else 'does not hold'}"
                for scorer, reading in result["scorers"].items()
            )
            + ". BM25 is a scope statement and carries no label in the paper.",
            "",
            f"## alpha = {alpha}: meta-recognition matched in-sample to the gap test's fires",
            "",
            "| scorer | size | FRR (both) | answer rate matched meta | answer rate gap | "
            "difference [95%] | strict matched meta | strict gap | difference [95%] |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for scorer, reading in result["scorers"].items():
            for size in SIZES:
                cell = reading["sizes"][alpha][size]
                lines.append(
                    f"| {scorer} | {size} | {cell['frr/meta_matched']['point']:.3f} | "
                    f"{cell['plain/meta_matched']['point']:.3f} | "
                    f"{cell['plain/gap']['point']:.3f} | "
                    f"{_signed(cell['difference/plain/meta_matched-gap'])} | "
                    f"{cell['strict/meta_matched']['point']:.3f} | "
                    f"{cell['strict/gap']['point']:.3f} | "
                    f"{_signed(cell['difference/strict/meta_matched-gap'])} |"
                )
    lines += [
        "",
        "## At the paper's delta = 1 - 1e-8 (point rates)",
        "",
        "| scorer | size | FRR | answer rate | strict |",
        "|---|---|---|---|---|",
    ]
    for scorer, reading in result["scorers"].items():
        for size in SIZES:
            paper = reading["sizes"]["0.05"][size]["paper_delta"]
            lines.append(
                f"| {scorer} | {size} | {paper['frr']:.4f} | {paper['plain']:.4f} | "
                f"{paper['strict']:.4f} |"
            )
    lines += [
        "",
        "Memories with no Weibull fit (ranks 2..21 all equal; they never fire): "
        + ", ".join(f"{s} {r['undefined_statistics']}" for s, r in result["scorers"].items())
        + ".",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    config = json.loads(CONFIG.read_text())
    resamples = int(config["seeds"]["bootstrap_resamples"])
    clusters = int(config["constants"]["expected_counts"]["heldout_questions"])
    OUT.mkdir(parents=True, exist_ok=True)
    committed = json.loads((HELDOUT / "readings.json").read_text())["scorers"]
    scorers: dict[str, Reading] = {}
    for scorer in config["constants"]["scorer_order"]:
        weights, digest = bootstrap_weights(
            config["constants"]["stream_keys"][scorer], clusters, resamples
        )
        if digest != config["draw_digests"][scorer]["bootstrap"]:
            raise ValueError(f"{scorer}: the bootstrap draws differ from the frozen digest")
        rows = read_csv_gz(HELDOUT / f"rows_{scorer}.csv.gz")
        scorers[scorer], z = scorer_reading(rows, weights)
        differing = gap_deviations(scorer, scorers[scorer], committed[scorer])
        if differing:
            raise ValueError(f"gap-test rates differ from the run's: {differing[:5]}")
        write_csv_gz(
            OUT / f"meta_recognition_{scorer}.csv.gz",
            [
                {
                    "category": row["category"], "size": row["size"],
                    "query_id": row["query_id"], "haystack_id": row["haystack_id"],
                    "meta_z": "" if math.isnan(value) else repr(float(value)),
                }
                for row, value in zip(rows, z, strict=True)
            ],
        )  # fmt: skip
        LOGGER.info("%s: done", scorer)
    result = {
        "label": LABEL,
        "match_rule": MATCH_RULE,
        "bootstrap_resamples": resamples,
        "gap_test_rates_equal_the_run": True,
        "scorers": scorers,
    }
    (OUT / "readings.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    (OUT / "SUMMARY.md").write_text(_summary(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
