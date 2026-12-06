"""Frozen values and development readings of Amendment 2 (``docs/research/PROPOSAL.md`` 8.2).

- ``frozen_values``: every number the freeze records from development data (8.2.10): C's
  ``tau_m`` and U (8.2.3), the deployed margin and O-dev thresholds (8.2.4), the rules
  reported beside C, and the F5 predictions for U (8.2.10) with the own-haystack form.
- ``development_readings``: descriptive rates on the development memories at every size,
  no decision attached. The matched margin and matched gap are fitted in-sample on the
  development I-a rows at each size, at most as many fires as C (8.2.4).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from research.abstention.amendment2.estimator import (
    Calibration,
    bound_inversion_tau,
    frr_hat,
    matched_rule_threshold,
    own_haystack_tau,
    p3_shift_tau,
    tau_hat,
)
from research.abstention.experiments.step2_analysis import matched_threshold
from research.abstention.stats import block_pvalue, block_statistic

ALPHAS = (0.05, 0.10)
FACTORS: Mapping[str, int] = {"3x": 3, "10x": 10, "30x": 30, "100x": 100}
SIZES = ("N0", *FACTORS)
GAP_K, GAP_J = 20, 1

FloatArray = NDArray[np.float64]
IndexArray = NDArray[np.intp]
Reading = dict[str, Any]


@dataclass(frozen=True)
class MemoryRows:
    """Scored development memories: labels and the top 21 scores of each, decreasing."""

    category: NDArray[np.str_]
    size: NDArray[np.str_]
    query_id: NDArray[np.str_]
    top: FloatArray
    top_is_evidence: NDArray[np.bool_]

    def cell(self, category: str, size: str) -> IndexArray:
        return np.flatnonzero((self.category == category) & (self.size == size))

    @property
    def margin(self) -> FloatArray:
        return np.asarray(self.top[:, 0] - self.top[:, 1])

    @property
    def gap_statistic(self) -> FloatArray:
        return block_statistic(self.top, k=GAP_K, j=GAP_J)

    @property
    def p_value(self) -> FloatArray:
        return block_pvalue(self.gap_statistic, k=GAP_K, j=GAP_J)


SIDE_RULES = ("bound_inversion", "p3_shift", "own_haystack")


def _by_alpha(fit: Any, keys: tuple[int, ...]) -> dict[str, dict[str, float]]:
    return {str(a): {str(m): float(fit(m, a)) for m in keys} for a in ALPHAS}


def _side(fit: Any, keys: tuple[int, ...]) -> Reading:
    """A rule reported beside C (8.2.4): its thresholds, or why it could not be fitted.

    Only these side readings may fail without stopping the run; C, the deployed margin and
    O-dev raise.
    """
    try:
        return _by_alpha(fit, keys)
    except ValueError as error:
        return {"not_computed": str(error)}


def _f5(cal: Calibration) -> tuple[Reading, Reading]:
    """FRR_hat(tau_1; m), and the own-haystack form ``1 - mean_q a_q(tau_1)^m`` (8.2.10)."""
    prediction: Reading = {}
    own: Reading = {}
    _, question = np.unique(cal.query_id, return_inverse=True)
    rows = np.bincount(question).astype(np.float64)
    for alpha in ALPHAS:
        tau_1 = tau_hat(cal, 1, alpha)
        a_q = np.bincount(question, weights=(cal.top[:, 0] <= tau_1).astype(float)) / rows
        prediction[str(alpha)] = {str(m): frr_hat(cal, tau_1, m) for m in FACTORS.values()}
        own[str(alpha)] = {str(m): 1.0 - float(np.mean(a_q**m)) for m in FACTORS.values()}
    return prediction, own


def frozen_values(cal: Calibration, rows: MemoryRows) -> Reading:
    """The development-fitted numbers the freeze records (8.2.3, 8.2.4, 8.2.10)."""
    factors = tuple(FACTORS.values())
    prediction, own_form = _f5(cal)
    margin = cal.top[:, 0] - cal.top[:, 1]
    return {
        "c": _by_alpha(lambda m, a: tau_hat(cal, m, a), (1, *factors)),
        "margin_deployed": {str(a): matched_rule_threshold(margin, a) for a in ALPHAS},
        "o_dev": {
            str(a): {s: matched_rule_threshold(rows.top[rows.cell("I-a", s), 0], a) for s in SIZES}
            for a in ALPHAS
        },
        "bound_inversion": _side(lambda m, a: bound_inversion_tau(cal, m, a), factors),
        "p3_shift": _side(lambda m, a: p3_shift_tau(cal, m, a), factors),
        "own_haystack": _side(lambda m, a: own_haystack_tau(cal, m, a), factors),
        "f5_prediction": prediction,
        "f5_own_haystack": own_form,
    }


def threshold_of(frozen: Mapping[str, Any], rule: str, size: str, alpha: float) -> float:
    """The frozen top-score threshold of ``rule`` at ``size``.

    At ``N0`` every corrected rule is U (no correction at ``m = 1``); O-dev has its own
    threshold at every size.
    """
    key, m = str(alpha), str(FACTORS.get(size, 1))
    if rule == "U" or (rule == "C" and size == "N0"):
        return float(frozen["c"][key]["1"])
    if rule == "C":
        return float(frozen["c"][key][m])
    if rule == "O-dev":
        return float(frozen["o_dev"][key][size])
    if size == "N0":
        return float(frozen["c"][key]["1"])
    return float(frozen[rule.replace("-", "_")][key][m])


def _fires(rows: MemoryRows, frozen: Mapping[str, Any], size: str, alpha: float) -> Reading:
    """Per rule, whether it fires on every row (top-score rules, margin, gap test).

    A side rule that could not be fitted is left out.
    """
    s1 = rows.top[:, 0]
    fitted = [r for r in SIDE_RULES if "not_computed" not in frozen[r]]
    fired = {
        rule: s1 > threshold_of(frozen, rule, size, alpha) for rule in ("C", "U", "O-dev", *fitted)
    }
    fired["margin_deployed"] = rows.margin > float(frozen["margin_deployed"][str(alpha)])
    fired["gap_deployed"] = np.nan_to_num(rows.p_value, nan=2.0) <= alpha
    return fired


def _matched(
    rows: MemoryRows, null: IndexArray, fires: int
) -> tuple[dict[str, NDArray[np.bool_]], dict[str, float]]:
    """Margin and gap matched in-sample to at most ``fires`` null fires (8.2.4).

    An undefined gap statistic never fires.
    """
    gap = np.where(np.isnan(rows.gap_statistic), -math.inf, rows.gap_statistic)
    thresholds = {
        "margin_matched": matched_threshold(rows.margin[null], fires),
        "gap_matched": matched_threshold(gap[null], fires),
    }
    masks = {
        "margin_matched": rows.margin > thresholds["margin_matched"],
        "gap_matched": gap > thresholds["gap_matched"],
    }
    return masks, thresholds


def _rates(mask: NDArray[np.bool_], rows: IndexArray) -> float | None:
    return None if rows.size == 0 else float(mask[rows].mean())


def _size_reading(rows: MemoryRows, frozen: Mapping[str, Any], size: str, alpha: float) -> Reading:
    null, answer, abstain = rows.cell("I-a", size), rows.cell("III", size), rows.cell("II-a", size)
    fired = _fires(rows, frozen, size, alpha)
    c_fires = int(fired["C"][null].sum())
    matched, thresholds = _matched(rows, null, c_fires)
    fired = {**fired, **matched}
    evidence = rows.top_is_evidence
    return {
        "null_rows": int(null.size),
        "answer_rows": int(answer.size),
        "abstention_rows": int(abstain.size),
        "c_fires": c_fires,
        "thresholds": thresholds,
        "frr": {rule: _rates(mask, null) for rule, mask in fired.items()},
        "plain": {rule: _rates(mask, answer) for rule, mask in fired.items()},
        "strict": {rule: _rates(mask & evidence, answer) for rule, mask in fired.items()},
        "top1_no_abstention": _rates(evidence, answer),  # the ceiling of every strict rate
        "abstention_fire": {rule: _rates(mask, abstain) for rule, mask in fired.items()},
    }


def development_readings(rows: MemoryRows, frozen: Mapping[str, Any], alpha: float) -> Reading:
    """Descriptive development rates at every size; no decision is attached (8.2.9)."""
    return {"alpha": alpha, "sizes": {s: _size_reading(rows, frozen, s, alpha) for s in SIZES}}
