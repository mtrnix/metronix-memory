"""Held-out pair readings of Amendment 2 (``docs/research/PROPOSAL.md`` 8.2.8, 8.2.10).

- 8.2.8, "Held-out pairs (diagnostic only)": every eligible held-out pair at ``N0``; per row
  :math:`s_{(1)}`, :math:`s_{(2)}`, ``items`` and "the count of items above each frozen
  :math:`\\hat\\tau_m`", which the gate review of 2026-12-06 reads as
  :math:`m\\in\\{1,3,10,30,100\\}` at :math:`\\alpha=0.05` and :math:`0.10`, each count taken
  over every item of the pair.
- 8.2.10, "Discussion only": each frozen threshold's held-out :math:`N_0` rate on those pairs,
  and the growth-law prediction of 8.2.3 recomputed on them, with exact counts.

No text leaves this module: a pair's texts are reduced to ``memory_sha``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

from research.abstention.amendment2.dev_analysis import ALPHAS, FACTORS, SIDE_RULES, SIZES
from research.abstention.amendment2.estimator import _check_m, _survival
from research.abstention.amendment2.memories import memory_sha
from research.abstention.amendment2.rows import _checked_scores, _top_scores

COUNT_FACTORS = (1, 3, 10, 30, 100)
ALPHA_KEYS = tuple(str(alpha) for alpha in ALPHAS)  # "0.05", "0.1", as the dev stage writes them
PAIR_SCORES = 2  # s01 and s02
_WHOLE = re.compile(r"[0-9]+")

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
IndexArray = NDArray[np.intp]
StrArray = NDArray[np.str_]
Reading = dict[str, Any]


def count_column(alpha_key: str, m: int) -> str:
    """``above_<alpha>_m<m>``: the count of a pair's items above C's frozen ``tau_m`` (8.2.8)."""
    if alpha_key not in ALPHA_KEYS:
        raise ValueError(f"alpha key must be one of {ALPHA_KEYS}, got {alpha_key!r}")
    if m not in COUNT_FACTORS:
        raise ValueError(f"m must be one of {COUNT_FACTORS}, got {m!r}")
    return f"above_{alpha_key}_m{m}"


def pair_thresholds(frozen: Mapping[str, Any]) -> dict[str, float]:
    """Column to frozen ``tau_m`` (``frozen["c"]``), both alphas and every m; m = 1 is U."""
    try:
        return {
            count_column(a, m): float(frozen["c"][a][str(m)])
            for a in ALPHA_KEYS
            for m in COUNT_FACTORS
        }
    except KeyError as error:
        raise ValueError(f"the frozen values lack C's threshold {error}") from error


def _checked_thresholds(thresholds: Mapping[str, float]) -> dict[str, float]:
    taus = {str(column): float(tau) for column, tau in thresholds.items()}
    for column, tau in taus.items():
        if not np.isfinite(tau):
            raise ValueError(f"threshold {column!r} must be a finite number, got {tau!r}")
    return taus


def heldout_pair_reading(
    scores: ArrayLike, texts: Sequence[str], thresholds: Mapping[str, float]
) -> dict[str, object]:
    """One held-out pair: ``s01``, ``s02``, ``items``, ``memory_sha`` and the counts (8.2.8).

    ``s01`` and ``s02`` are the two largest scores, ties kept. Each count is
    ``#{items with score > tau}`` over every item, one per column of ``thresholds``.
    Scores are validated as for every committed row (finite, 1-D, one per text).
    """
    values = _checked_scores(np.asarray(scores, dtype=np.float64), len(texts))
    taus = _checked_thresholds(thresholds)
    counts = {column: int(np.count_nonzero(values > tau)) for column, tau in taus.items()}
    return {
        **_top_scores(values, PAIR_SCORES),
        "items": len(texts),
        "memory_sha": memory_sha(texts),
        **counts,
    }


def _read_only[T: np.generic](array: ArrayLike, dtype: type[T]) -> NDArray[T]:
    copy = np.array(array, dtype=dtype, copy=True)
    copy.flags.writeable = False
    return copy


def _check_counts(pairs: HeldoutPairs) -> None:
    """Every count lies in ``[0, items]`` and agrees with ``s01`` and ``s02``."""
    for column, counts in pairs.above.items():
        tau = pairs.thresholds[column]
        if counts.shape != pairs.n0.shape or np.any(counts < 0) or np.any(counts > pairs.n0):
            raise ValueError(f"{column}: counts must lie between 0 and the pair's items")
        if np.any((counts >= 1) != (pairs.s1 > tau)) or np.any((counts >= 2) != (pairs.s2 > tau)):
            raise ValueError(f"{column}: counts disagree with s01 and s02 at {tau!r}")


@dataclass(frozen=True, eq=False)
class HeldoutPairs:
    """Held-out pair rows read back for the discussion readings (8.2.10). Arrays are copied."""

    query_id: StrArray
    n0: IntArray
    s1: FloatArray
    s2: FloatArray
    above: Mapping[str, IntArray]
    thresholds: Mapping[str, float]

    def __post_init__(self) -> None:
        ids = _read_only(self.query_id, np.str_)
        if ids.ndim != 1 or ids.size == 0:
            raise ValueError("query_id must be a non-empty 1-D array")
        arrays = {
            "n0": _read_only(self.n0, np.int64),
            "s1": _read_only(self.s1, np.float64),
            "s2": _read_only(self.s2, np.float64),
        }
        if any(a.shape != ids.shape for a in arrays.values()):
            raise ValueError("n0, s1 and s2 need one entry per pair")
        if np.any(arrays["n0"] < PAIR_SCORES):
            raise ValueError(f"every pair needs at least {PAIR_SCORES} items")
        if not np.all(np.isfinite(arrays["s1"])) or not np.all(np.isfinite(arrays["s2"])):
            raise ValueError("s01 and s02 must be finite")
        if np.any(arrays["s2"] > arrays["s1"]):
            raise ValueError("s02 must not exceed s01")
        if set(self.above) != set(self.thresholds):
            raise ValueError("every count column needs its threshold, and only those")
        above = {str(c): _read_only(v, np.int64) for c, v in self.above.items()}
        object.__setattr__(self, "query_id", ids)
        for name, array in arrays.items():
            object.__setattr__(self, name, array)
        object.__setattr__(self, "above", MappingProxyType(above))
        object.__setattr__(
            self, "thresholds", MappingProxyType(_checked_thresholds(self.thresholds))
        )
        _check_counts(self)

    @classmethod
    def from_rows(
        cls, rows: Sequence[Mapping[str, str]], thresholds: Mapping[str, float]
    ) -> HeldoutPairs:
        """Parse ``heldout_pairs_<scorer>.csv.gz`` rows; counts must be whole numbers."""
        if not rows:
            raise ValueError("no held-out pair rows")
        taus = _checked_thresholds(thresholds)
        missing = [c for c in ("query_id", "items", "s01", "s02", *taus) if c not in rows[0]]
        if missing:
            raise ValueError(f"held-out pair rows lack the column(s) {missing}")
        return cls(
            query_id=np.array([str(r["query_id"]) for r in rows]),
            n0=_whole_numbers(rows, "items"),
            s1=np.array([float(r["s01"]) for r in rows]),
            s2=np.array([float(r["s02"]) for r in rows]),
            above={column: _whole_numbers(rows, column) for column in taus},
            thresholds=taus,
        )


def _whole_numbers(rows: Sequence[Mapping[str, str]], column: str) -> IntArray:
    texts = [str(row[column]) for row in rows]
    bad = [text for text in texts if not _WHOLE.fullmatch(text)]
    if bad:
        raise ValueError(f"{column} must hold whole numbers, got {bad[:3]}")
    return np.array([int(text) for text in texts], dtype=np.int64)


def _groups(query_id: StrArray) -> list[IndexArray]:
    """Row indices of each question, questions in sorted order."""
    _, index, counts = np.unique(query_id, return_inverse=True, return_counts=True)
    order = np.argsort(index, kind="stable")
    return [np.asarray(g, dtype=np.intp) for g in np.split(order, np.cumsum(counts)[:-1])]


def _kept_share(n0: IntArray, s1: FloatArray, above: IntArray, t: float, m: int) -> float:
    """``(1/R_q) sum_h 1{s1 <= t} b_h(t; m)`` with ``K_q`` the question's exact count (8.2.3)."""
    below = s1 <= t
    count = int(above.sum())
    if m == 1 or count == 0 or not below.any():
        return float(np.count_nonzero(below)) / below.size
    sizes = n0.astype(np.float64)
    other_items = float(sizes.sum()) - sizes
    kept = _survival(other_items[below], (m - 1) * sizes[below], count)
    return float(kept.sum()) / below.size


def frr_hat_from_counts(pairs: HeldoutPairs, column: str, m: int) -> float:
    """8.2.3's estimator on held-out pairs at ``t = thresholds[column]``, with exact counts.

    ``K_q(t)`` is the sum of the question's counts above ``t``, ``n_q`` the sum of its
    ``items``, ``d_j = (m - 1) N0_j``, and ``b_j`` the product of 8.2.3
    (``estimator._survival``) on rows with ``s1 <= t``. Spec, 8.2.10: "The growth-law
    prediction recomputed on those pairs."
    """
    m = _check_m(m)
    if column not in pairs.above:
        raise ValueError(f"no count column {column!r} among {sorted(pairs.above)}")
    t, above = pairs.thresholds[column], pairs.above[column]
    shares = [
        _kept_share(pairs.n0[rows], pairs.s1[rows], above[rows], t, m)
        for rows in _groups(pairs.query_id)
    ]
    return 1.0 - float(np.mean(shares))


def draws_guard(pairs: HeldoutPairs, m: int) -> int:
    """Rows with ``d_j >= n_q - N0_j`` (8.2.3's second guard); recorded, never a stop."""
    m = _check_m(m)
    _, index = np.unique(pairs.query_id, return_inverse=True)
    totals = np.bincount(index, weights=pairs.n0).astype(np.int64)
    other_items = totals[index] - pairs.n0
    return int(np.count_nonzero((m - 1) * pairs.n0 >= other_items))


def _rate(values: FloatArray, tau: float, groups: Sequence[IndexArray]) -> Reading:
    fired = values > tau
    shares = [float(np.count_nonzero(fired[rows])) / rows.size for rows in groups]
    return {
        "threshold": float(tau),
        "pooled": float(np.count_nonzero(fired)) / fired.size,
        "question_weighted": float(np.mean(shares)),
    }


def _side_rates(
    pairs: HeldoutPairs, frozen: Mapping[str, Any], key: str, groups: Sequence[IndexArray]
) -> Reading:
    rates: Reading = {}
    for rule in SIDE_RULES:
        if "not_computed" in frozen[rule]:
            rates[rule] = {"not_computed": frozen[rule]["not_computed"]}
            continue
        for m in FACTORS.values():
            rates[f"{rule}/m{m}"] = _rate(pairs.s1, float(frozen[rule][key][str(m)]), groups)
    return rates


def n0_rates(pairs: HeldoutPairs, frozen: Mapping[str, Any], alpha: float) -> Reading:
    """Each frozen threshold's held-out ``N0`` rate on the pairs (8.2.10, discussion).

    C's ``tau_m`` for every m (m = 1 is U), O-dev at every size, the deployed margin on
    ``s1 - s2``, and each side rule at every m unless it was not computed. Each rate is
    reported pooled over pairs and question-weighted, ``mean_q (1/R_q) sum_h fire``.
    """
    key = str(alpha)
    if key not in ALPHA_KEYS:
        raise ValueError(f"alpha must be one of {ALPHAS}, got {alpha!r}")
    groups = _groups(pairs.query_id)
    try:
        rates: Reading = {
            **{f"c/m{m}": _rate(pairs.s1, float(frozen["c"][key][str(m)]), groups)
               for m in COUNT_FACTORS},
            **{f"o_dev/{s}": _rate(pairs.s1, float(frozen["o_dev"][key][s]), groups)
               for s in SIZES},
            "margin_deployed": _rate(
                pairs.s1 - pairs.s2, float(frozen["margin_deployed"][key]), groups
            ),
            **_side_rates(pairs, frozen, key, groups),
        }  # fmt: skip
    except KeyError as error:
        raise ValueError(f"the frozen values lack {error}") from error
    return {"alpha": alpha, "pairs": int(pairs.s1.size), "questions": len(groups), "rates": rates}


def growth_law_on_pairs(pairs: HeldoutPairs) -> Reading:
    """The growth-law prediction on held-out pairs, per alpha (8.2.10, discussion; U22).

    ``u``: FRR-hat at U's frozen ``tau_1`` for each m (the F5 prediction recomputed); ``c``:
    FRR-hat at C's frozen ``tau_m`` with its own m; ``draws_guard``: rows failing the
    second guard of 8.2.3 at that m.
    """
    factors = tuple(FACTORS.values())
    return {
        key: {
            "u": {str(m): frr_hat_from_counts(pairs, count_column(key, 1), m) for m in factors},
            "c": {str(m): frr_hat_from_counts(pairs, count_column(key, m), m) for m in factors},
            "draws_guard": {str(m): draws_guard(pairs, m) for m in factors},
        }
        for key in ALPHA_KEYS
    }
