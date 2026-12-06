"""The corrected threshold C, its comparators and the development gate.

``docs/research/PROPOSAL.md`` Section 8.2: the estimator and its guards (8.2.3), the
threshold-setting rules of the comparators (8.2.4) and the two-fold gate (8.2.9).

Input is the calibration set of 8.2.3: one row per eligible (development question, foreign
development haystack) pair at ``N0``, with the memory size ``N0`` and its top ``k >= 21``
scores (the stored depth of the gate review of 2026-12-06; ``k = 21`` before it). Nothing
here reads data or scores a text.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from types import MappingProxyType
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

from research.abstention.experiments.step2_analysis import matched_threshold

TOP_SCORES = 21
GATE_ALPHA = 0.05
GATE_SIZES: Mapping[str, int] = MappingProxyType({"10x": 10, "100x": 100})
GATE_BAND = (Fraction(1, 50), Fraction(1, 10))
FOLDS = (0, 1)
FROZEN_ALPHAS = (0.05, 0.10)
FROZEN_FACTORS = (3, 10, 30, 100)
DEPTH_ALPHA = 0.10  # the largest alpha at which the estimate is used (8.2.3, stored depth)
P3_ANCHOR_RANK = 5
P3_BISECTION_STEPS = 60
P3_LOW_SPAN = 10.0
P3_HIGH_SPAN = 80.0

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
IndexArray = NDArray[np.intp]
StrArray = NDArray[np.str_]
Reading = dict[str, Any]


@dataclass(frozen=True)
class _Question:
    """One calibration question: its rows' ``z_1``, ``N0`` and ``n_q - N0``, and all scores."""

    s1: FloatArray
    n0: FloatArray
    other_items: FloatArray
    scores: FloatArray  # every stored score of the question, ascending


@dataclass(frozen=True, eq=False)
class Calibration:
    """The calibration pairs of 8.2.3: one row per pair, stored scores ``z_1 >= ... >= z_k``.

    ``k >= 21`` is the stored depth, the same for every row. Every stored score enters
    ``K_q`` and the candidates of ``tau_hat``; P3-shift reads ranks 1 to 21 only. Arrays are
    copied and made read-only. ``questions`` is the sorted list of question ids.
    """

    query_id: StrArray
    n0: IntArray
    top: FloatArray
    questions: tuple[str, ...] = field(init=False, repr=False)
    _layout: tuple[_Question, ...] = field(init=False, repr=False)
    _candidates: FloatArray = field(init=False, repr=False)

    def __post_init__(self) -> None:
        query_id, n0, top = _validated(self.query_id, self.n0, self.top)
        questions, inverse = np.unique(query_id, return_inverse=True)
        layout = tuple(
            _question(n0, top, np.flatnonzero(inverse == i)) for i in range(questions.size)
        )
        object.__setattr__(self, "query_id", query_id)
        object.__setattr__(self, "n0", n0)
        object.__setattr__(self, "top", top)
        object.__setattr__(self, "questions", tuple(str(q) for q in questions))
        object.__setattr__(self, "_layout", layout)
        object.__setattr__(self, "_candidates", _read_only(np.unique(top)))

    def for_questions(self, question_ids: Collection[str]) -> Calibration:
        """Every row of the given questions (a fold, say), as a new calibration."""
        if isinstance(question_ids, str):
            raise ValueError("pass a collection of question ids, not one string")
        unknown = set(question_ids) - set(self.questions)
        if unknown:
            raise ValueError(f"questions not in the calibration: {sorted(unknown)[:5]}")
        keep = np.isin(self.query_id, list(question_ids))
        return Calibration(query_id=self.query_id[keep], n0=self.n0[keep], top=self.top[keep])


def _read_only[T: np.generic](array: NDArray[T]) -> NDArray[T]:
    copy = np.array(array, copy=True)
    copy.flags.writeable = False
    return copy


def _validated(
    query_id: ArrayLike, n0: ArrayLike, top: ArrayLike
) -> tuple[StrArray, IntArray, FloatArray]:
    ids = np.asarray(query_id, dtype=np.str_)
    sizes = np.asarray(n0)
    scores = np.asarray(top, dtype=np.float64)
    if ids.ndim != 1 or ids.size == 0:
        raise ValueError("query_id must be a non-empty 1-D array")
    if sizes.shape != ids.shape or not np.issubdtype(sizes.dtype, np.integer):
        raise ValueError("n0 must be an integer array with one entry per row")
    if scores.ndim != 2 or scores.shape[0] != ids.size or scores.shape[1] < TOP_SCORES:
        raise ValueError(f"top must hold at least the top {TOP_SCORES} scores of every row")
    if not np.all(np.isfinite(scores)):
        raise ValueError("scores must be finite")
    if np.any(np.diff(scores, axis=1) > 0):
        raise ValueError("each row's scores must be in decreasing order")
    if np.any(sizes < scores.shape[1]):
        raise ValueError(f"every N0 must be at least the stored depth {scores.shape[1]}")
    return _read_only(ids), _read_only(sizes.astype(np.int64)), _read_only(scores)


def _question(n0: IntArray, top: FloatArray, rows: IndexArray) -> _Question:
    sizes = n0[rows].astype(np.float64)
    return _Question(
        s1=_read_only(top[rows, 0]),
        n0=_read_only(sizes),
        other_items=_read_only(float(sizes.sum()) - sizes),
        scores=_read_only(np.sort(top[rows].ravel())),
    )


def _check_m(m: object) -> int:
    if isinstance(m, bool) or not isinstance(m, int | np.integer) or m < 1:
        raise ValueError(f"the size factor m must be a whole number >= 1, got {m!r}")
    return int(m)


def _check_alpha(alpha: float) -> float:
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must lie in (0, 1), got {alpha!r}")
    return float(alpha)


def _weight_vector(cal: Calibration, weights: Mapping[str, int] | None) -> FloatArray:
    """Question multiplicities aligned with ``cal.questions``; ``None`` is weight 1 each."""
    if weights is None:
        return np.ones(len(cal.questions))
    unknown = set(weights) - set(cal.questions)
    if unknown:
        raise ValueError(f"weights name questions not in the calibration: {sorted(unknown)[:5]}")
    for qid, weight in weights.items():
        if isinstance(weight, bool) or not isinstance(weight, int | np.integer) or weight < 0:
            raise ValueError(f"weight of {qid!r} must be a non-negative whole number")
    vector = np.array([float(weights.get(q, 0)) for q in cal.questions])
    if vector.sum() <= 0:
        raise ValueError("at least one question needs a positive weight")
    return vector


def _survival(other_items: FloatArray, draws: FloatArray, above: int) -> FloatArray:
    """``b_j``: prod_{i<above} max(0, 1 - d_j / (n_q - N0_j - i)), as a running product."""
    steps = np.arange(above, dtype=np.float64)
    factors = np.maximum(0.0, 1.0 - draws[:, None] / (other_items[:, None] - steps[None, :]))
    return np.asarray(np.cumprod(factors, axis=1)[:, -1], dtype=np.float64)


def _kept_share(question: _Question, t: float, m: int) -> float:
    """``(1/R_q) sum_h 1{z_h1 <= t} b_h(t; m)``.

    ``b`` is computed only on rows with ``z_1 <= t``; there ``K_q <= n_q - N0_j``, so no
    denominator reaches zero. The fixed-length sum keeps the value monotone in ``t``.
    """
    below = question.s1 <= t
    above = question.scores.size - int(np.searchsorted(question.scores, t, side="right"))
    if m == 1 or above == 0 or not below.any():
        return float(np.count_nonzero(below)) / below.size
    kept = np.zeros(below.size)
    draws = (m - 1) * question.n0[below]
    kept[below] = _survival(question.other_items[below], draws, above)
    return float(kept.sum()) / below.size


def _frr(cal: Calibration, t: float, m: int, weights: FloatArray) -> float:
    used = np.flatnonzero(weights > 0)
    shares = np.array([_kept_share(cal._layout[i], t, m) for i in used])
    return 1.0 - float(np.dot(weights[used], shares)) / float(weights[used].sum())


def frr_hat(cal: Calibration, t: float, m: int, weights: Mapping[str, int] | None = None) -> float:
    """The estimated FRR of the top-score rule at threshold ``t`` and size factor ``m`` (8.2.3).

    ``1 - (1/|Q|) sum_q (1/R_q) sum_h 1{z_h1 <= t} b_h(t; m)``, with ``K_q`` and ``n_q`` from
    every row of question ``q``. ``weights`` are question multiplicities (a fold, a bootstrap
    multiset); questions left out have weight 0. ``m = 1`` gives the empirical rate.
    """
    if math.isnan(t):
        raise ValueError("the threshold must not be NaN")
    return _frr(cal, float(t), _check_m(m), _weight_vector(cal, weights))


def _smallest_meeting(
    candidates: FloatArray, rate: Callable[[float], float], alpha: float, start: int = 0
) -> float:
    """Smallest of the ascending ``candidates[start:]`` with ``rate <= alpha``.

    ``rate`` must not increase along the candidates; the search is a bisection on indices.
    """
    low, high = start, candidates.size - 1
    if rate(float(candidates[high])) > alpha:
        raise ValueError("no candidate threshold meets alpha")
    while low < high:
        middle = (low + high) // 2
        if rate(float(candidates[middle])) <= alpha:
            high = middle
        else:
            low = middle + 1
    return float(candidates[low])


def tau_hat(
    cal: Calibration, m: int, alpha: float, weights: Mapping[str, int] | None = None
) -> float:
    """``tau_m``: the smallest calibration score ``z_{j,i}`` with ``frr_hat <= alpha`` (8.2.3).

    Candidates are every stored score of every row. ``frr_hat`` changes only at the scores
    of weighted questions, so the answer is also the smallest real ``t`` meeting alpha.
    Since ``b <= 1``, ``frr_hat(t; m) >= frr_hat(t; 1)`` and the search starts at ``tau_1``.
    ``m = 1`` is the uncorrected threshold U.
    """
    m, alpha = _check_m(m), _check_alpha(alpha)
    vector = _weight_vector(cal, weights)
    candidates = cal._candidates
    uncorrected = _smallest_meeting(candidates, lambda t: _frr(cal, t, 1, vector), alpha)
    if m == 1:
        return uncorrected
    start = int(np.searchsorted(candidates, uncorrected))
    return _smallest_meeting(candidates, lambda t: _frr(cal, t, m, vector), alpha, start)


def _question_index(cal: Calibration) -> tuple[IndexArray, IntArray]:
    """Per row, the position of its question in ``cal.questions``; per question, ``n_q``."""
    _, inverse = np.unique(cal.query_id, return_inverse=True)
    index = np.asarray(inverse, dtype=np.intp)
    totals = np.bincount(index, weights=cal.n0, minlength=len(cal.questions))
    return index, totals.astype(np.int64)


def _guard_use(cal: Calibration, other_items: IntArray, t: float, m: int) -> Reading:
    last_above = int(np.count_nonzero(cal.top[:, -1] > t))
    draws = (m - 1) * cal.n0
    draws_too_many = int(np.count_nonzero(draws >= other_items))
    return {
        "t": float(t),
        "m": m,
        "rows_last_stored_above_t": last_above,
        "rows_d_not_below_other_items": draws_too_many,
        "ok": last_above == 0 and draws_too_many == 0,
    }


def guard_report(cal: Calibration, uses: Sequence[tuple[float, int]]) -> dict[str, object]:
    """The two guards of 8.2.3 at every ``(t, m)`` where ``frr_hat`` is used.

    Per use: the rows whose last stored score ``z_{j,k}`` is above ``t`` (stored counts
    would miss items above ``t``; 8.2.3 writes it ``z_{j,21}``, and the gate review of
    2026-12-06 reads the index as the stored depth ``k``) and the rows with
    ``d_j >= n_q - N0_j``; both must be 0. Pass only the uses the proposal guards: every
    ``(tau_m, m)``, and ``tau_1`` at alpha 0.05 and 0.10 with each ``m > 1``.
    """
    if not uses:
        raise ValueError("guard_report needs at least one (t, m) use")
    index, totals = _question_index(cal)
    other_items = totals[index] - cal.n0
    entries = [_guard_use(cal, other_items, float(t), _check_m(m)) for t, m in uses]
    return {
        "stored_depth": int(cal.top.shape[1]),
        "uses": entries,
        "ok": all(entry["ok"] for entry in entries),
    }


def depth_floor(cal: Calibration, draws: ArrayLike, alpha: float = DEPTH_ALPHA) -> float:
    """``t_low`` of 8.2.3 (stored depth): the smallest ``tau_1`` at ``alpha`` over weight sets.

    The weight sets are the full fit, the two gate folds and one multiset per row of
    ``draws``, whose entries index ``cal.questions`` (the development side of the procedure
    resamples of 8.2.7). Every use of the estimate is at or above this value.
    """
    indices = np.asarray(draws)
    width = len(cal.questions)
    if (
        indices.ndim != 2
        or indices.shape[1] != width
        or not np.issubdtype(indices.dtype, np.integer)
    ):
        raise ValueError(f"draws must be whole-number rows of {width} question indices")
    if indices.size and (indices.min() < 0 or indices.max() >= width):
        raise ValueError("draws must index the calibration questions")
    weight_sets: list[Mapping[str, int] | None] = [None]
    weight_sets += [{q: 1 for q in cal.questions if fold_of(q) == k} for k in FOLDS]
    for draw in indices:
        counts = np.bincount(draw, minlength=width)
        weight_sets.append({q: int(c) for q, c in zip(cal.questions, counts, strict=True) if c})
    return min(tau_hat(cal, 1, alpha, weights) for weights in weight_sets)


def stored_depth(counts_above_floor: ArrayLike) -> int:
    """``k`` of 8.2.3 (stored depth): the smallest depth >= 21 whose last score is <= the floor.

    ``counts_above_floor`` holds, per calibration pair, its number of items above
    ``t_low``; storing one more score than the largest count puts every pair's last stored
    score at or below ``t_low``.
    """
    counts = np.asarray(counts_above_floor)
    if counts.ndim != 1 or counts.size == 0 or not np.issubdtype(counts.dtype, np.integer):
        raise ValueError("counts must be a non-empty 1-D array of whole numbers")
    return max(TOP_SCORES, int(counts.max()) + 1)


def own_haystack_tau(cal: Calibration, m: int, alpha: float) -> float:
    """C with own-haystack growth (8.2.3, reported beside C).

    The smallest ``z_1`` with ``1 - mean_q a_q(t)^m <= alpha``, ``a_q(t)`` the share of the
    question's rows with ``z_1 <= t`` (the query-level ceiling of the pilot drift reading).
    The rate changes only at ``z_1`` values, so these are the candidates.
    """
    m, alpha = _check_m(m), _check_alpha(alpha)
    index, _ = _question_index(cal)
    rows = np.bincount(index).astype(np.float64)
    s1 = cal.top[:, 0]

    def rate(t: float) -> float:
        share = np.bincount(index, weights=(s1 <= t).astype(np.float64)) / rows
        return 1.0 - float(np.mean(share**m))

    return _smallest_meeting(np.unique(s1), rate, alpha)


def _conformal_upper(values: FloatArray, alpha: float) -> float:
    """``x_(k)`` with ``k = ceil((n + 1)(1 - alpha))``; infinite if ``k > n`` (design script)."""
    ordered = np.sort(values)
    rank = math.ceil((ordered.size + 1) * (1 - alpha))
    return math.inf if rank > ordered.size else float(ordered[rank - 1])


def _question_mean(index: IndexArray, rows: FloatArray, values: FloatArray) -> FloatArray:
    """Each row's question mean of ``values`` (``methods2.Cal.qmean``)."""
    means = np.bincount(index, values) / rows
    return np.asarray(means[index], dtype=np.float64)


@dataclass(frozen=True)
class _LocalMixture:
    """The local-exponential mixture of ``methods2.Cal`` (``lam_loc``, ``frr_mix``, ``solve``)."""

    index: IndexArray
    rows: FloatArray
    anchor: FloatArray
    scale: FloatArray
    low: float
    high: float

    @classmethod
    def fit(cls, cal: Calibration) -> _LocalMixture:
        index, _ = _question_index(cal)
        rows = np.bincount(index).astype(np.float64)
        top = cal.top[:, :TOP_SCORES]  # the design script's 21 ranks, whatever is stored
        last = top[:, -1]
        spread = (top[:, :-1] - last[:, None]).sum(1) / (TOP_SCORES - 1)
        question_spread = _question_mean(index, rows, spread)
        top_gap = (top[:, 0] - top[:, 1]).sum()
        if not (top_gap > 0 and np.all(question_spread > 0)):
            raise ValueError("P3-shift needs a positive tail scale for every question")
        scale = np.asarray(top_gap / spread.sum() * question_spread, dtype=np.float64)
        low = float(last.min() - P3_LOW_SPAN * spread.max())
        high = float(top[:, 0].max() + P3_HIGH_SPAN * spread.max())
        return cls(index, rows, top[:, P3_ANCHOR_RANK - 1], scale, low, high)

    def frr(self, t: float, m: int) -> float:
        rp = P3_ANCHOR_RANK
        intensity = (rp - 1) * np.exp(-(t - self.anchor) / self.scale)
        pooled = _question_mean(self.index, self.rows, intensity)
        return float(1 - np.mean(np.exp(-intensity - (m - 1) * pooled)))

    def solve(self, m: int, alpha: float) -> float:
        low, high = self.low, self.high
        for _ in range(P3_BISECTION_STEPS):
            middle = 0.5 * (low + high)
            if self.frr(middle, m) > alpha:
                low = middle
            else:
                high = middle
        return 0.5 * (low + high)


def p3_shift_tau(cal: Calibration, m: int, alpha: float) -> float:
    """P3-shift (8.2.3, reported beside C): ``t0 + (ml_m - ml_1)``.

    A port of ``ANCHOR-mixlocal`` in ``docs/research/amendment2/methods2.py`` (``SHIFT`` in
    ``synth/est_oc.py``): ``t0`` the conformal upper ``z_1`` quantile, ``ml_m`` the root of
    the local-exponential mixture FRR at size factor ``m``, by 60 bisection steps.
    """
    m, alpha = _check_m(m), _check_alpha(alpha)
    mixture = _LocalMixture.fit(cal)
    anchor = _conformal_upper(cal.top[:, 0], alpha)
    return anchor + (mixture.solve(m, alpha) - mixture.solve(1, alpha))


def alpha_m(alpha: float, m: int) -> float:
    """``alpha_m = 1 - (1 - alpha)^(1/m)`` (8.2.3)."""
    return float(1 - (1 - _check_alpha(alpha)) ** (1 / _check_m(m)))


def bound_inversion_tau(cal: Calibration, m: int, alpha: float) -> float:
    """Bound inversion (8.2.3, reported beside C).

    The smallest observed ``z_1`` with at most ``floor(alpha_m n)`` of the ``n`` pairs above.
    """
    s1 = cal.top[:, 0]
    return matched_threshold(s1, math.floor(alpha_m(alpha, m) * s1.size))


def matched_rule_threshold(values: ArrayLike, alpha: float) -> float:
    """The matched rule of 8.1 at FRR alpha: at most ``floor(alpha n)`` values above (8.2.4).

    Used for O-dev (development I-a ``z_1`` at each size) and the deployed margin
    (calibration ``z_1 - z_2``).
    """
    array = np.asarray(values, dtype=np.float64)
    if array.ndim != 1 or array.size == 0 or not np.all(np.isfinite(array)):
        raise ValueError("values must be a non-empty 1-D array of finite numbers")
    return matched_threshold(array, math.floor(_check_alpha(alpha) * array.size))


def fold_of(question_id: str) -> int:
    """Gate fold (8.2.9): parity of the first 8 hex digits of SHA-256 of the question id."""
    return int(hashlib.sha256(question_id.encode()).hexdigest()[:8], 16) % 2


def _gate_rows(
    cal: Calibration, ia_s1: Mapping[str, tuple[StrArray, FloatArray]]
) -> dict[str, tuple[FloatArray, IntArray]]:
    """Per gate size, the I-a ``z_1`` values and the fold of each row's question."""
    if set(ia_s1) != set(GATE_SIZES):
        raise ValueError(f"I-a rows are needed at exactly {sorted(GATE_SIZES)}")
    rows = {}
    for size in GATE_SIZES:
        ids = np.asarray(ia_s1[size][0], dtype=np.str_)
        s1 = np.asarray(ia_s1[size][1], dtype=np.float64)
        if ids.ndim != 1 or ids.shape != s1.shape or not np.all(np.isfinite(s1)):
            raise ValueError(f"I-a rows at {size}: ids and finite scores must pair up")
        unknown = set(ids.tolist()) - set(cal.questions)
        if unknown:
            raise ValueError(
                f"I-a questions at {size} not in the calibration: {sorted(unknown)[:5]}"
            )
        folds = np.array([fold_of(q) for q in ids.tolist()], dtype=np.int64)
        rows[size] = (s1, folds)
    return rows


def _gate_direction(
    cal: Calibration, rows: Mapping[str, tuple[FloatArray, IntArray]], fold: int, alpha: float
) -> Reading:
    """Fit C on one fold's calibration questions and score the other fold's I-a rows."""
    fit_questions = [q for q in cal.questions if fold_of(q) == fold]
    if not fit_questions:
        raise ValueError(f"fold {fold} has no calibration question")
    weights = {q: 1 for q in fit_questions}
    sizes: dict[str, Reading] = {}
    for size, m in GATE_SIZES.items():
        tau = tau_hat(cal, m, alpha, weights)
        s1, folds = rows[size]
        applied = s1[folds == 1 - fold]
        if applied.size == 0:
            raise ValueError(f"fold {1 - fold} has no I-a row at {size}")
        fires = int(np.count_nonzero(applied > tau))
        sizes[size] = {
            "m": m,
            "tau": tau,
            "rows": int(applied.size),
            "fires": fires,
            "frr": fires / applied.size,
        }
    uses = [(sizes[size]["tau"], m) for size, m in GATE_SIZES.items()]
    return {
        "fit_fold": fold,
        "apply_fold": 1 - fold,
        "fit_questions": len(fit_questions),
        "sizes": sizes,
        "guards": guard_report(cal, uses),  # 8.2.3 "no calibration row": every row
    }


def _full_fit(cal: Calibration) -> Reading:
    """The frozen fit on every calibration question, with its 8.2.3 guard uses.

    ``tau_m`` for ``m`` in 3, 10, 30, 100 and ``tau_1``, at alpha 0.05 and 0.10. Guarded:
    every ``(tau_m, m)``, then ``tau_1`` with each of those ``m`` (the F5 prediction).
    """
    taus = {(a, m): tau_hat(cal, m, a) for a in FROZEN_ALPHAS for m in (1, *FROZEN_FACTORS)}
    uses = [(taus[(a, m)], m) for a in FROZEN_ALPHAS for m in FROZEN_FACTORS]
    uses += [(taus[(a, 1)], m) for a in FROZEN_ALPHAS for m in FROZEN_FACTORS]
    return {
        "taus": [{"alpha": a, "m": m, "tau": tau} for (a, m), tau in taus.items()],
        "guards": guard_report(cal, uses),
    }


def _pooled(directions: Sequence[Reading], size: str) -> Reading:
    rows = sum(int(d["sizes"][size]["rows"]) for d in directions)
    fires = sum(int(d["sizes"][size]["fires"]) for d in directions)
    low, high = GATE_BAND
    return {
        "rows": rows,
        "fires": fires,
        "frr": fires / rows,
        "in_band": low <= Fraction(fires, rows) <= high,
    }


def gate(
    cal: Calibration,
    ia_s1: Mapping[str, tuple[StrArray, FloatArray]],
    alpha: float = GATE_ALPHA,
) -> Reading:
    """The development gate of 8.2.9 for one scorer (its FRR and guard parts).

    For each fold ``k``: ``tau_10`` and ``tau_100`` fitted on fold ``k``'s calibration
    questions, applied to the other fold's I-a rows at ``10x`` and ``100x`` (fires:
    ``z_1 > tau``). Both directions are pooled: FRR = fires / rows. ``frr_in_band`` needs
    the pooled FRR in ``[0.020, 0.100]`` at both sizes (exact comparison).

    ``guards_ok`` is the whole guard condition of 8.2.3: the guards at every fold fit's
    ``(tau, m)`` and at every use of the full fit (``_full_fit``, fixed alphas 0.05 and
    0.10 whatever ``alpha`` is), each checked on every calibration row. Whether every
    memory was built is checked by the caller.
    """
    alpha = _check_alpha(alpha)
    rows = _gate_rows(cal, ia_s1)
    directions = [_gate_direction(cal, rows, fold, alpha) for fold in FOLDS]
    pooled = {size: _pooled(directions, size) for size in GATE_SIZES}
    full_fit = _full_fit(cal)
    fold_guards_ok = all(d["guards"]["ok"] for d in directions)
    return {
        "alpha": alpha,
        "band": [float(GATE_BAND[0]), float(GATE_BAND[1])],
        "directions": directions,
        "pooled": pooled,
        "full_fit": full_fit,
        "frr_in_band": all(reading["in_band"] for reading in pooled.values()),
        "guards_ok": fold_guards_ok and bool(full_fit["guards"]["ok"]),
    }
