"""Tests for the corrected threshold C and its comparators (PROPOSAL.md 8.2.3, 8.2.4, 8.2.9).

Synthetic calibration rows only: nothing here reads LongMemEval or embeds a text.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from fractions import Fraction

import numpy as np
import pytest
from numpy.typing import NDArray

from research.abstention.amendment2.estimator import (
    DEPTH_ALPHA,
    GATE_SIZES,
    Calibration,
    alpha_m,
    bound_inversion_tau,
    depth_floor,
    fold_of,
    frr_hat,
    gate,
    guard_report,
    matched_rule_threshold,
    own_haystack_tau,
    p3_shift_tau,
    stored_depth,
    tau_hat,
)
from research.abstention.experiments.step2_analysis import matched_threshold

TOP = 21
FloatArray = NDArray[np.float64]


def _toy_calibration(
    seed: int,
    questions: int = 5,
    rows: tuple[int, int] = (3, 6),
    n0: tuple[int, int] = (21, 41),
    decimals: int | None = 2,
    depth: int = TOP,
) -> Calibration:
    """Rows of ``N0`` normal scores with a question shift; rounding makes ties.

    Each row stores its top ``depth`` scores; ``N0`` is drawn from ``n0`` as given.
    """
    rng = np.random.default_rng(seed)
    ids: list[str] = []
    sizes: list[int] = []
    tops: list[FloatArray] = []
    for q in range(questions):
        shift = 0.3 * rng.standard_normal()
        for _ in range(int(rng.integers(*rows))):
            size = int(rng.integers(*n0))
            draws = shift + rng.standard_normal(size)
            if decimals is not None:
                draws = np.round(draws, decimals)
            tops.append(np.sort(draws)[::-1][:depth])
            ids.append(f"q{q}")
            sizes.append(size)
    return Calibration(
        query_id=np.array(ids), n0=np.array(sizes, dtype=np.int64), top=np.array(tops)
    )


def _brute_frr(
    cal: Calibration, t: float, m: int, weights: Mapping[str, int] | None = None
) -> float:
    """8.2.3 written out row by row, factor by factor."""
    ids, n0, top = cal.query_id.tolist(), cal.n0.tolist(), cal.top
    questions = sorted(set(ids))
    multiplicity = {q: 1 for q in questions} if weights is None else dict(weights)
    numerator, total = 0.0, 0
    for q in questions:
        weight = multiplicity.get(q, 0)
        if weight == 0:
            continue
        rows = [j for j, qid in enumerate(ids) if qid == q]
        above = sum(int(np.count_nonzero(top[j] > t)) for j in rows)
        n_q = sum(n0[j] for j in rows)
        share = 0.0
        for j in rows:
            if top[j, 0] > t:
                continue
            draws = (m - 1) * n0[j]
            survival = 1.0
            for i in range(above):
                survival *= max(0.0, 1.0 - draws / (n_q - n0[j] - i))
            share += survival
        numerator += weight * share / len(rows)
        total += weight
    return 1.0 - numerator / total


def _candidates(cal: Calibration) -> FloatArray:
    return np.unique(cal.top)


def _smallest_meeting(values: FloatArray, rates: list[float], alpha: float) -> float:
    return float(next(v for v, r in zip(values, rates, strict=True) if r <= alpha))


def _row(first: list[float], rest_from: float, rest_to: float) -> list[float]:
    return [*first, *np.linspace(rest_from, rest_to, TOP - len(first)).tolist()]


def _hand_calibration() -> Calibration:
    """Question a: N0 30 and 40, row 2 has 0.9 and 0.8 above 0.5; question b: none above."""
    top = np.array(
        [
            _row([], 0.4, 0.0),
            _row([0.9, 0.8], 0.5, 0.0),
            _row([], 0.3, 0.0),
            _row([], 0.3, 0.0),
        ]
    )
    return Calibration(
        query_id=np.array(["a", "a", "b", "b"]),
        n0=np.array([30, 40, 25, 25], dtype=np.int64),
        top=top,
    )


# --- Calibration -------------------------------------------------------------------------


def test_calibration_rejects_rows_that_are_not_the_top_21() -> None:
    good = _hand_calibration()

    with pytest.raises(ValueError, match="21"):
        Calibration(query_id=good.query_id, n0=good.n0, top=good.top[:, :20])


def test_calibration_stores_more_than_21_scores_per_row() -> None:
    cal = _toy_calibration(47, n0=(30, 41), depth=30)

    assert cal.top.shape[1] == 30
    assert cal.for_questions(["q1"]).top.shape[1] == 30


def test_calibration_rejects_a_row_with_fewer_items_than_stored_scores() -> None:
    cal = _toy_calibration(47, n0=(30, 41), depth=30)
    n0 = cal.n0.copy()
    n0[0] = 29

    with pytest.raises(ValueError, match="N0"):
        Calibration(query_id=cal.query_id, n0=n0, top=cal.top)


def test_calibration_rejects_scores_that_are_not_decreasing() -> None:
    good = _hand_calibration()
    top = good.top.copy()
    top[0, [0, 1]] = top[0, [1, 0]]

    with pytest.raises(ValueError, match="decreasing"):
        Calibration(query_id=good.query_id, n0=good.n0, top=top)


def test_calibration_rejects_memories_smaller_than_21_items() -> None:
    good = _hand_calibration()

    with pytest.raises(ValueError, match="N0"):
        Calibration(query_id=good.query_id, n0=np.array([30, 40, 20, 25]), top=good.top)


@pytest.mark.parametrize("bad", ["length", "nan", "empty", "float_n0"])
def test_calibration_rejects_malformed_input(bad: str) -> None:
    good = _hand_calibration()
    query_id, n0, top = good.query_id, good.n0, good.top.copy()
    if bad == "length":
        query_id = query_id[:3]
    elif bad == "nan":
        top[1, 5] = np.nan
    elif bad == "empty":
        query_id, n0, top = query_id[:0], n0[:0], top[:0]
    else:
        n0 = n0.astype(np.float64)

    with pytest.raises(ValueError):
        Calibration(query_id=query_id, n0=n0, top=top)


def test_calibration_keeps_its_own_read_only_copy() -> None:
    top = _hand_calibration().top.copy()
    cal = Calibration(query_id=np.array(["a", "a", "b", "b"]), n0=np.full(4, 30), top=top)

    top[0, 0] = 99.0

    assert cal.top[0, 0] == pytest.approx(0.4)
    assert not cal.top.flags.writeable
    assert cal.questions == ("a", "b")


def test_for_questions_keeps_every_row_of_the_chosen_questions() -> None:
    cal = _hand_calibration()

    sub = cal.for_questions(["b"])

    assert sub.questions == ("b",)
    assert sub.top.shape == (2, TOP)
    with pytest.raises(ValueError):
        cal.for_questions(["zzz"])
    with pytest.raises(ValueError):
        cal.for_questions("b")


# --- frr_hat ------------------------------------------------------------------------------


def test_frr_hat_matches_a_hand_computed_example() -> None:
    cal = _hand_calibration()
    # a: row 1 keeps (1 - 30/40)(1 - 30/39) = 3/52, row 2 fires; b: no item above 0.5.
    share_a, share_b = Fraction(3, 52) / 2, Fraction(1)

    assert frr_hat(cal, 0.5, 2) == pytest.approx(float(1 - (share_a + share_b) / 2), abs=1e-15)
    assert frr_hat(cal, 0.5, 1) == pytest.approx(0.25, abs=1e-15)
    assert frr_hat(cal, 0.5, 2, {"a": 2, "b": 0}) == pytest.approx(float(1 - share_a), abs=1e-15)
    assert frr_hat(cal, 0.5, 2, {"a": 1, "b": 3}) == pytest.approx(
        float(1 - (share_a + 3 * share_b) / 4), abs=1e-15
    )


@pytest.mark.parametrize(
    ("seed", "rows", "ms"),
    [
        (3, (3, 6), (1, 2, 3, 10, 100)),
        (11, (8, 13), (1, 3, 10)),
    ],
)
def test_frr_hat_equals_the_formula_written_out_directly(
    seed: int, rows: tuple[int, int], ms: tuple[int, ...]
) -> None:
    cal = _toy_calibration(seed, rows=rows)
    values = _candidates(cal)
    thresholds = [*values[::7].tolist(), float(values[0] - 1), float(values[-1] + 1), 0.123456]

    for m in ms:
        for t in thresholds:
            assert frr_hat(cal, t, m) == pytest.approx(_brute_frr(cal, t, m), abs=1e-12)


def test_frr_hat_weights_are_question_multiplicities_with_counts_from_all_rows() -> None:
    cal = _toy_calibration(5, rows=(6, 10))
    values = _candidates(cal)
    multisets = [{"q0": 1, "q2": 1, "q4": 1}, {"q1": 2, "q3": 1, "q4": 3}, {"q0": 0, "q1": 1}]

    for weights in multisets:
        for t in values[::11].tolist():
            for m in (1, 3, 5):
                assert frr_hat(cal, t, m, weights) == pytest.approx(
                    _brute_frr(cal, t, m, weights), abs=1e-12
                )


def test_frr_hat_at_m_1_is_the_question_weighted_empirical_rate() -> None:
    cal = _toy_calibration(7)
    t = float(np.median(cal.top[:, 0]))
    fires = cal.top[:, 0] > t
    per_question = [fires[cal.query_id == q].mean() for q in cal.questions]

    assert frr_hat(cal, t, 1) == pytest.approx(float(np.mean(per_question)), abs=1e-15)


@pytest.mark.parametrize("m", [1, 2, 3, 10, 100])
def test_frr_hat_does_not_increase_with_the_threshold(m: int) -> None:
    cal = _toy_calibration(13, rows=(4, 9))
    values = _candidates(cal)

    rates = np.array([frr_hat(cal, float(t), m) for t in values])

    assert np.all(np.diff(rates) <= 0.0)
    assert rates[-1] == 0.0


def test_frr_hat_does_not_decrease_with_the_size_factor() -> None:
    cal = _toy_calibration(17, rows=(8, 13))

    for t in _candidates(cal)[::13].tolist():
        rates = [frr_hat(cal, t, m) for m in (1, 2, 3, 5, 10)]
        assert rates == sorted(rates)


@pytest.mark.parametrize(
    "weights", [{"zzz": 1}, {"a": -1}, {"a": 0, "b": 0}, {"a": 1.5}, {"a": True}]
)
def test_frr_hat_rejects_bad_weights(weights: Mapping[str, object]) -> None:
    with pytest.raises(ValueError):
        frr_hat(_hand_calibration(), 0.5, 2, weights)  # type: ignore[arg-type]


@pytest.mark.parametrize("m", [0, -3, 2.5, True])
def test_frr_hat_rejects_a_size_factor_below_one_or_not_whole(m: object) -> None:
    with pytest.raises(ValueError):
        frr_hat(_hand_calibration(), 0.5, m)  # type: ignore[arg-type]


def test_frr_hat_rejects_an_undefined_threshold() -> None:
    with pytest.raises(ValueError):
        frr_hat(_hand_calibration(), math.nan, 2)


# --- tau_hat ------------------------------------------------------------------------------


@pytest.mark.parametrize("m", [1, 2, 3, 10, 100])
@pytest.mark.parametrize("alpha", [0.05, 0.10, 0.30])
def test_tau_hat_is_the_smallest_calibration_score_meeting_alpha(m: int, alpha: float) -> None:
    cal = _toy_calibration(19, rows=(4, 9))
    values = _candidates(cal)
    rates = [frr_hat(cal, float(t), m) for t in values]

    assert tau_hat(cal, m, alpha) == _smallest_meeting(values, rates, alpha)


def test_tau_hat_with_weights_is_the_smallest_score_meeting_alpha() -> None:
    cal = _toy_calibration(23, rows=(4, 9))
    values = _candidates(cal)
    weights = {"q1": 2, "q3": 1, "q4": 1}

    for m in (1, 3, 10):
        rates = [frr_hat(cal, float(t), m, weights) for t in values]
        assert tau_hat(cal, m, 0.10, weights) == _smallest_meeting(values, rates, 0.10)


def test_tau_hat_of_a_fold_equals_the_fit_on_that_folds_rows_alone() -> None:
    cal = _toy_calibration(29, questions=8, rows=(4, 9))
    fold = ["q0", "q4", "q6", "q7"]

    for m in (1, 3, 10):
        assert tau_hat(cal, m, 0.10, {q: 1 for q in fold}) == tau_hat(
            cal.for_questions(fold), m, 0.10
        )


def test_tau_hat_at_m_1_is_the_empirical_quantile_with_equal_rows_per_question() -> None:
    # 7 x 6 rows: alpha * n is never a whole number, so floor(alpha_1 n) = floor(alpha n).
    cal = _toy_calibration(31, questions=7, rows=(6, 7), decimals=None)
    s1 = cal.top[:, 0]

    for alpha in (0.05, 0.10, 0.20):
        expected = matched_threshold(s1, math.floor(alpha * s1.size))
        assert tau_hat(cal, 1, alpha) == expected
        assert bound_inversion_tau(cal, 1, alpha) == expected


def test_tau_hat_grows_with_the_size_factor() -> None:
    cal = _toy_calibration(37, rows=(8, 13))

    taus = [tau_hat(cal, m, 0.05) for m in (1, 2, 3, 5, 10)]

    assert taus == sorted(taus)
    assert taus[-1] > taus[0]


@pytest.mark.parametrize("alpha", [0.0, 1.0, -0.1, math.nan])
def test_tau_hat_rejects_alpha_outside_the_unit_interval(alpha: float) -> None:
    with pytest.raises(ValueError):
        tau_hat(_hand_calibration(), 2, alpha)


def _truncated(cal: Calibration, depth: int = TOP) -> Calibration:
    return Calibration(query_id=cal.query_id, n0=cal.n0, top=cal.top[:, :depth])


@pytest.mark.parametrize("m", [1, 3, 10])
def test_frr_hat_counts_every_stored_score(m: int) -> None:
    deep = _toy_calibration(59, n0=(30, 41), depth=30)

    for t in np.quantile(deep.top, [0.2, 0.5, 0.8, 0.95]):
        assert frr_hat(deep, float(t), m) == pytest.approx(
            _brute_frr(deep, float(t), m), abs=1e-14
        )


def test_tau_hat_with_more_stored_scores_is_unchanged_where_the_21_score_guard_holds() -> None:
    deep = _toy_calibration(61, questions=6, rows=(20, 30), n0=(30, 41), decimals=None, depth=30)
    shallow = _truncated(deep)
    held = 0

    for m in (3, 10, 30):
        for alpha in (0.05, 0.10, 0.20, 0.30):
            tau = tau_hat(shallow, m, alpha)
            if not guard_report(shallow, [(tau, m)])["ok"]:
                continue
            held += 1
            assert tau_hat(deep, m, alpha) == tau
            assert frr_hat(deep, tau, m) == frr_hat(shallow, tau, m)
    assert held >= 4


def test_frr_hat_with_21_scores_is_too_low_where_a_row_has_z21_above_t() -> None:
    # Question a: row 1 lies below 0.5; row 2 has 30 stored scores above it (N0 = 200).
    low = np.linspace(0.1, -0.2, 30)
    high = np.linspace(0.9, 0.55, 30)
    deep = Calibration(
        query_id=np.array(["a", "a"]), n0=np.array([30, 200]), top=np.vstack([low, high])
    )
    shallow = _truncated(deep)
    # Row 1 keeps prod_{i<K} (1 - 30/(200 - i)): K = 21 stored above 0.5, 30 in truth.
    exact = 1 - 0.5 * math.prod(1 - 30 / (200 - i) for i in range(30))

    assert frr_hat(deep, 0.5, 2) == pytest.approx(exact, abs=1e-14)
    assert frr_hat(shallow, 0.5, 2) < frr_hat(deep, 0.5, 2)
    assert guard_report(shallow, [(0.5, 2)])["ok"] is False


def test_tau_hat_candidates_include_stored_ranks_beyond_21() -> None:
    # One question: 100 rows far below, one row of 30 scores from 2.0 to 1.0 (N0 = 30 each).
    low = np.tile(np.linspace(0.2, -0.2, 30), (100, 1))
    top = np.vstack([low, np.linspace(2.0, 1.0, 30)])
    cal = Calibration(query_id=np.array(["q"] * 101), n0=np.full(101, 30), top=top)
    values = _candidates(cal)
    expected = _smallest_meeting(values, [frr_hat(cal, float(t), 2) for t in values], 0.22)

    assert tau_hat(cal, 2, 0.22) == expected
    assert expected not in np.unique(cal.top[:, :TOP])  # only a rank 22..30 score
    assert guard_report(cal, [(expected, 2)])["ok"] is True


def test_p3_shift_tau_reads_only_the_first_21_scores() -> None:
    deep = _toy_calibration(71, questions=6, rows=(10, 12), n0=(30, 41), decimals=None, depth=30)

    for m in (3, 100):
        assert p3_shift_tau(deep, m, 0.05) == p3_shift_tau(_truncated(deep), m, 0.05)


# --- stored depth (gate review of 2026-12-06) ----------------------------------------------


def test_depth_floor_is_the_smallest_tau_1_at_alpha_010_over_every_weight_set() -> None:
    cal = _toy_calibration(73, questions=8, rows=(4, 9))
    draws = np.random.default_rng(5).integers(0, 8, size=(30, 8))
    expected = [tau_hat(cal, 1, 0.10)]
    expected += [
        tau_hat(cal, 1, 0.10, {q: 1 for q in cal.questions if fold_of(q) == k}) for k in (0, 1)
    ]
    for draw in draws:
        counts = np.bincount(draw, minlength=8)
        expected.append(
            tau_hat(
                cal, 1, 0.10, {q: int(c) for q, c in zip(cal.questions, counts, strict=True) if c}
            )
        )

    assert DEPTH_ALPHA == 0.10
    assert depth_floor(cal, draws) == min(expected)
    # With no draws, the folds set the floor: the full fit is never below both folds.
    assert depth_floor(cal, np.zeros((0, 8), dtype=np.intp)) == min(expected[1:3])


def test_depth_floor_rejects_draws_of_the_wrong_width() -> None:
    cal = _toy_calibration(73, questions=8, rows=(4, 9))

    with pytest.raises(ValueError, match="question"):
        depth_floor(cal, np.zeros((3, 7), dtype=np.intp))


@pytest.mark.parametrize("index", [-1, 8])
def test_depth_floor_rejects_draws_outside_the_calibration_questions(index: int) -> None:
    cal = _toy_calibration(73, questions=8, rows=(4, 9))

    with pytest.raises(ValueError, match="index the calibration"):
        depth_floor(cal, np.full((1, 8), index, dtype=np.intp))


def test_stored_depth_is_one_more_than_the_largest_count_above_the_floor() -> None:
    assert stored_depth([0, 3, 20]) == TOP
    assert stored_depth([0, 21]) == 22
    assert stored_depth(np.array([27, 4])) == 28
    with pytest.raises(ValueError):
        stored_depth([])


# --- guard_report -------------------------------------------------------------------------


def test_guard_report_counts_rows_whose_last_stored_score_is_above_the_threshold() -> None:
    cal = _hand_calibration()

    report = guard_report(cal, [(0.5, 1), (-0.1, 1)])

    uses = report["uses"]
    assert isinstance(uses, list)
    assert report["stored_depth"] == TOP
    assert uses[0]["rows_last_stored_above_t"] == 0
    assert uses[0]["ok"] is True
    assert uses[1]["rows_last_stored_above_t"] == 4
    assert uses[1]["ok"] is False
    assert report["ok"] is False


def test_guard_report_reads_the_last_stored_score_when_more_than_21_are_stored() -> None:
    shallow = _toy_calibration(43, n0=(30, 41), decimals=None)
    deep = _toy_calibration(43, n0=(30, 41), decimals=None, depth=30)
    t = float(np.max(shallow.top[:, -1]))  # one row has z21 = t; just below it, z21 > t
    below = float(np.nextafter(t, -np.inf))
    assert np.all(deep.top[:, -1] < below)

    shallow_use = guard_report(shallow, [(below, 1)])["uses"][0]
    deep_report = guard_report(deep, [(below, 1)])

    assert shallow_use["rows_last_stored_above_t"] >= 1
    assert deep_report["stored_depth"] == 30
    assert deep_report["uses"][0]["rows_last_stored_above_t"] == 0
    assert deep_report["ok"] is True


def test_guard_report_counts_rows_whose_draws_reach_the_other_items() -> None:
    cal = _hand_calibration()
    # m = 2: d = N0 against n_q - N0 = 40, 30, 25, 25 -> rows 2, 3 and 4 fail.

    report = guard_report(cal, [(0.5, 2)])

    uses = report["uses"]
    assert isinstance(uses, list)
    assert uses[0]["rows_d_not_below_other_items"] == 3
    assert uses[0]["t"] == 0.5
    assert uses[0]["m"] == 2
    assert report["ok"] is False


def test_guard_report_passes_when_both_guards_hold() -> None:
    cal = _toy_calibration(41, rows=(30, 31), n0=(21, 22), decimals=None)
    tau = tau_hat(cal, 10, 0.05)

    report = guard_report(cal, [(tau, 10)])

    assert report["ok"] is True


def test_guard_report_needs_at_least_one_use() -> None:
    with pytest.raises(ValueError):
        guard_report(_hand_calibration(), [])


# --- comparators --------------------------------------------------------------------------


@pytest.mark.parametrize("m", [1, 3, 10])
def test_own_haystack_tau_is_the_smallest_top_score_meeting_the_query_level_form(
    m: int,
) -> None:
    cal = _toy_calibration(43, rows=(4, 9))
    s1 = cal.top[:, 0]
    values = np.unique(s1)

    def rate(t: float) -> float:
        shares = [np.mean(s1[cal.query_id == q] <= t) for q in cal.questions]
        return 1.0 - float(np.mean(np.array(shares) ** m))

    expected = _smallest_meeting(values, [rate(float(t)) for t in values], 0.10)

    assert own_haystack_tau(cal, m, 0.10) == expected


def test_own_haystack_tau_at_m_1_is_the_uncorrected_threshold() -> None:
    cal = _toy_calibration(47, rows=(4, 9))

    for alpha in (0.05, 0.10):
        assert own_haystack_tau(cal, 1, alpha) == tau_hat(cal, 1, alpha)


def _p3_example() -> Calibration:
    """Fixed rows on which the design script's ANCHOR-mixlocal was run once."""
    ids, tops = [], []
    steps = np.arange(TOP)
    for q in range(8):
        for r in range(6):
            base = 0.6 + 0.05 * q + 0.01 * ((7 * r + 3 * q) % 5)
            scale = 0.010 + 0.002 * ((r + 2 * q) % 3)
            tops.append(base - scale * (np.log1p(steps) + 0.05 * steps))
            ids.append(f"q{q}")
    return Calibration(query_id=np.array(ids), n0=np.full(len(ids), 400), top=np.array(tops))


# docs/research/amendment2/methods2.py, all_methods()["ANCHOR-mixlocal"] as in synth/est_oc.py
# SHIFT, computed once on _p3_example() (2026-12-06).
P3_REFERENCE = {
    (0.05, 1): 0.98,
    (0.05, 3): 0.9984430157137278,
    (0.05, 10): 1.0096801526284693,
    (0.05, 100): 1.0302638549024012,
    (0.10, 1): 0.96,
    (0.10, 3): 0.9869200447383855,
    (0.10, 10): 0.9989243889967832,
    (0.10, 100): 1.0196010984995372,
    (0.20, 1): 0.93,
    (0.20, 3): 0.9498310163136768,
    (0.20, 10): 0.9612398657370947,
    (0.20, 100): 0.9818431441561389,
}


@pytest.mark.parametrize(("alpha", "m"), sorted(P3_REFERENCE))
def test_p3_shift_tau_reproduces_the_design_script(alpha: float, m: int) -> None:
    assert p3_shift_tau(_p3_example(), m, alpha) == pytest.approx(
        P3_REFERENCE[(alpha, m)], abs=1e-12
    )


def test_p3_shift_tau_needs_a_positive_tail_scale() -> None:
    flat = np.zeros((2, TOP))

    cal = Calibration(query_id=np.array(["a", "a"]), n0=np.array([30, 30]), top=flat)

    with pytest.raises(ValueError, match="scale"):
        p3_shift_tau(cal, 10, 0.05)


def test_alpha_m_matches_the_values_quoted_in_8_2_3() -> None:
    assert alpha_m(0.05, 10) == pytest.approx(0.0051162, abs=5e-8)
    assert alpha_m(0.05, 100) == pytest.approx(0.00051280, abs=5e-9)
    assert alpha_m(0.05, 1) == pytest.approx(0.05, abs=1e-15)


def _ladder(s1: list[float]) -> Calibration:
    top = np.array([[v - 0.001 * i for i in range(TOP)] for v in s1])
    return Calibration(
        query_id=np.array([f"q{j % 7}" for j in range(len(s1))]),
        n0=np.full(len(s1), 50),
        top=top,
    )


def test_bound_inversion_tau_allows_floor_alpha_m_n_pairs_above() -> None:
    cal = _ladder([float(v) for v in range(1, 201)])

    # alpha_10 * 200 = 1.02 -> one pair above; alpha_1 * 200 = 10 -> ten above.
    assert bound_inversion_tau(cal, 10, 0.05) == 199.0
    assert bound_inversion_tau(cal, 1, 0.05) == 190.0
    assert bound_inversion_tau(cal, 100, 0.05) == 200.0


def test_matched_rule_threshold_is_the_8_1_rule_at_floor_alpha_n() -> None:
    values = np.array([float(v) for v in (7, 3, 20, 1, 18, 9, 4, 12, 15, 2)] + [0.5] * 10)

    # n = 20: floor(2) -> 15 (20, 18 above); floor(1) -> 18; floor(4) -> 9.
    assert matched_rule_threshold(values, 0.10) == 15.0
    assert matched_rule_threshold(values, 0.05) == 18.0
    assert matched_rule_threshold(values, 0.20) == 9.0


@pytest.mark.parametrize("values", [np.array([]), np.ones((2, 2)), np.array([1.0, np.nan])])
def test_matched_rule_threshold_rejects_malformed_values(values: FloatArray) -> None:
    with pytest.raises(ValueError):
        matched_rule_threshold(values, 0.05)


# --- folds and the gate -------------------------------------------------------------------


def test_fold_of_is_the_parity_of_the_first_eight_hex_digits() -> None:
    # SHA-256("abc") starts ba7816bf (odd); SHA-256("") starts e3b0c442 (even).
    assert fold_of("abc") == 1
    assert fold_of("") == 0
    assert {fold_of(f"q{n}") for n in range(10)} == {0, 1}


GATE_IDS = tuple(f"q{n}" for n in range(8))  # folds: q0 q4 q6 q7 -> 0, q1 q2 q3 q5 -> 1


def _gate_calibration() -> Calibration:
    rng = np.random.default_rng(53)
    ids, sizes, tops = [], [], []
    for qid in GATE_IDS:
        shift = 0.2 * rng.standard_normal()
        for _ in range(130):
            size = int(rng.integers(21, 26))
            tops.append(np.sort(shift + rng.standard_normal(size))[::-1][:TOP])
            ids.append(qid)
            sizes.append(size)
    return Calibration(
        query_id=np.array(ids), n0=np.array(sizes, dtype=np.int64), top=np.array(tops)
    )


def _fold_taus(cal: Calibration, alpha: float) -> dict[tuple[int, str], float]:
    taus = {}
    for k in (0, 1):
        weights = {q: 1 for q in cal.questions if fold_of(q) == k}
        for size, m in GATE_SIZES.items():
            taus[(k, size)] = tau_hat(cal, m, alpha, weights)
    return taus


def _ia_rows(
    cal: Calibration, fires: Mapping[str, int], alpha: float = 0.05
) -> dict[str, tuple[NDArray[np.str_], FloatArray]]:
    """Five I-a rows per question; ``fires[size]`` above the other fold's tau, the rest on it."""
    taus = _fold_taus(cal, alpha)
    rows = {}
    for size in GATE_SIZES:
        ids: list[str] = []
        s1: list[float] = []
        for qid in GATE_IDS:
            tau = taus[(1 - fold_of(qid), size)]
            for _ in range(5):
                fire = len(ids) < fires[size]  # the first rows fire
                s1.append(tau + 1.0 if fire else tau)  # a row at tau does not fire
                ids.append(qid)
        rows[size] = (np.array(ids), np.array(s1))
    return rows


def test_gate_fits_each_fold_and_scores_the_other_folds_rows() -> None:
    cal = _gate_calibration()
    taus = _fold_taus(cal, 0.05)
    rows = _ia_rows(cal, {"10x": 3, "100x": 4})

    result = gate(cal, rows)

    for direction in result["directions"]:
        k = direction["fit_fold"]
        assert direction["apply_fold"] == 1 - k
        for size in GATE_SIZES:
            assert direction["sizes"][size]["tau"] == taus[(k, size)]
            assert direction["sizes"][size]["rows"] == 20
    assert result["pooled"]["10x"]["fires"] == 3
    assert result["pooled"]["100x"]["fires"] == 4
    assert result["pooled"]["10x"]["frr"] == pytest.approx(3 / 40)
    assert result["frr_in_band"] is True


def test_gate_band_is_inclusive_and_needs_both_sizes() -> None:
    cal = _gate_calibration()
    rows_edges = _ia_rows(cal, {"10x": 4, "100x": 1})  # 0.10 and 0.025
    rows_low = _ia_rows(cal, {"10x": 0, "100x": 3})
    rows_high = _ia_rows(cal, {"10x": 2, "100x": 5})  # 0.125 at 100x

    assert gate(cal, rows_edges)["frr_in_band"] is True
    assert gate(cal, rows_low)["frr_in_band"] is False
    assert gate(cal, rows_high)["frr_in_band"] is False
    assert gate(cal, rows_low)["pooled"]["10x"]["in_band"] is False
    assert gate(cal, rows_low)["pooled"]["100x"]["in_band"] is True


def _frozen_uses(cal: Calibration) -> list[tuple[float, int]]:
    """8.2.3 guard uses of the full fit: every tau_m, then tau_1 with each m > 1 (F5)."""
    alphas, factors = (0.05, 0.10), (3, 10, 30, 100)
    uses = [(tau_hat(cal, m, a), m) for a in alphas for m in factors]
    return uses + [(tau_hat(cal, 1, a), m) for a in alphas for m in factors]


def test_gate_reports_the_guards_of_each_fold_fit_on_every_calibration_row() -> None:
    cal = _gate_calibration()

    result = gate(cal, _ia_rows(cal, {"10x": 2, "100x": 2}))

    for direction in result["directions"]:
        uses = [(direction["sizes"][s]["tau"], m) for s, m in GATE_SIZES.items()]
        assert direction["guards"] == guard_report(cal, uses)
    assert result["guards_ok"] is True


def test_gate_checks_the_guards_of_the_full_calibration_fit() -> None:
    cal = _gate_calibration()

    result = gate(cal, _ia_rows(cal, {"10x": 2, "100x": 2}))

    assert result["full_fit"]["guards"] == guard_report(cal, _frozen_uses(cal))
    assert {(r["alpha"], r["m"]) for r in result["full_fit"]["taus"]} == {
        (a, m) for a in (0.05, 0.10) for m in (1, 3, 10, 30, 100)
    }
    for reading in result["full_fit"]["taus"]:
        assert reading["tau"] == tau_hat(cal, reading["m"], reading["alpha"])
    assert result["guards_ok"] is True


def _with_flat_row(cal: Calibration, qid: str, value: float) -> Calibration:
    """``cal`` plus one row of ``qid`` whose 21 stored scores all equal ``value``."""
    return Calibration(
        query_id=np.append(cal.query_id, qid),
        n0=np.append(cal.n0, 25),
        top=np.vstack([cal.top, np.full(TOP, value)]),
    )


def test_gate_fails_its_guards_when_only_the_full_fit_tau_1_guard_fails() -> None:
    # z21 = 3.2 lies above tau_1 at alpha 0.05 and 0.10 (about 2.98 and 2.68) and below
    # every fold fit's tau_10 and tau_100 (3.55 and up).
    cal = _with_flat_row(_gate_calibration(), "q0", 3.2)

    result = gate(cal, _ia_rows(cal, {"10x": 2, "100x": 2}))

    assert all(d["guards"]["ok"] for d in result["directions"])
    failing = [u for u in result["full_fit"]["guards"]["uses"] if not u["ok"]]
    assert failing
    assert all(u["t"] in {tau_hat(cal, 1, 0.05), tau_hat(cal, 1, 0.10)} for u in failing)
    assert result["guards_ok"] is False


def _split_level_calibration() -> Calibration:
    """Fold 0 questions score near 0, fold 1 questions near 6."""
    rng = np.random.default_rng(61)
    ids, sizes, tops = [], [], []
    for qid in GATE_IDS:
        for _ in range(130):
            size = int(rng.integers(21, 26))
            draws = 6.0 * fold_of(qid) + rng.standard_normal(size)
            tops.append(np.sort(draws)[::-1][:TOP])
            ids.append(qid)
            sizes.append(size)
    return Calibration(
        query_id=np.array(ids), n0=np.array(sizes, dtype=np.int64), top=np.array(tops)
    )


def test_gate_fold_fit_guards_count_rows_of_the_other_fold_too() -> None:
    # Reading of 8.2.3 "no calibration row": every row of the calibration set, not only the
    # fitted fold's. Fold 0's tau_10 (about 3.8) lies below the z21 of many fold 1 rows.
    cal = _split_level_calibration()

    result = gate(cal, _ia_rows(cal, {"10x": 2, "100x": 2}))

    direction = next(d for d in result["directions"] if d["fit_fold"] == 0)
    tau_10 = direction["sizes"]["10x"]["tau"]
    other_fold = np.array([fold_of(q) == 1 for q in cal.query_id.tolist()])
    above = cal.top[:, -1] > tau_10
    assert np.count_nonzero(above & ~other_fold) == 0
    assert direction["guards"]["uses"][0]["rows_last_stored_above_t"] == np.count_nonzero(above)
    assert np.count_nonzero(above) > 0
    assert result["full_fit"]["guards"]["ok"] is True
    assert result["guards_ok"] is False


def test_gate_fails_its_guards_when_draws_exceed_the_other_items() -> None:
    cal = _toy_calibration(59, questions=8, rows=(4, 6))
    rows = {size: (np.array([f"q{n}" for n in range(8)]), np.zeros(8)) for size in GATE_SIZES}

    assert gate(cal, rows)["guards_ok"] is False


@pytest.mark.parametrize("bad", ["missing_size", "extra_size", "unknown_question", "length"])
def test_gate_rejects_malformed_ia_rows(bad: str) -> None:
    cal = _gate_calibration()
    rows = dict(_ia_rows(cal, {"10x": 2, "100x": 2}))
    if bad == "missing_size":
        del rows["100x"]
    elif bad == "extra_size":
        rows["3x"] = rows["10x"]
    elif bad == "unknown_question":
        ids, s1 = rows["10x"]
        rows["10x"] = (np.array(["zzz", *ids[1:].tolist()]), s1)
    else:
        ids, s1 = rows["10x"]
        rows["10x"] = (ids, s1[:-1])

    with pytest.raises(ValueError):
        gate(cal, rows)
