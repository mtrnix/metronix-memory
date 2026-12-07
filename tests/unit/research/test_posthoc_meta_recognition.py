"""Tests for the post hoc meta-recognition baseline (``research/posthoc``); toy numbers only."""

from __future__ import annotations

import math

import numpy as np
import pytest
from scipy import stats

from research.posthoc.f6_baseline import LABEL, cell_reading, gap_deviations, matches
from research.posthoc.meta_recognition import (
    TRANSLATE_AMOUNT,
    fires,
    statistic,
    weibull_mle,
)


def _top(rng: np.random.Generator, rows: int = 1) -> np.ndarray:
    return -np.sort(-rng.normal(0.5, 0.05, size=(rows, 21)), axis=1)


def test_weibull_mle_recovers_scale_and_shape_on_a_large_sample() -> None:
    rng = np.random.default_rng(3)
    sample = 2.0 * rng.weibull(3.0, size=(1, 200_000))

    scale, shape = weibull_mle(sample)

    assert scale[0] == pytest.approx(2.0, rel=0.01)
    assert shape[0] == pytest.approx(3.0, rel=0.01)


def test_weibull_mle_agrees_with_scipy_on_small_samples() -> None:
    rng = np.random.default_rng(4)
    sample = 1.0 + rng.uniform(0.0, 0.2, size=(5, 20))

    scale, shape = weibull_mle(sample)

    for row, (b, c) in zip(sample, zip(scale, shape, strict=True), strict=True):
        expected_shape, _, expected_scale = stats.weibull_min.fit(row, floc=0)
        assert c == pytest.approx(expected_shape, rel=1e-4)
        assert b == pytest.approx(expected_scale, rel=1e-4)


def test_weibull_mle_is_undefined_for_a_sample_with_no_spread() -> None:
    scale, shape = weibull_mle(np.ones((1, 20)))

    assert math.isnan(scale[0]) and math.isnan(shape[0])


def test_statistic_is_the_fitted_exponent_at_the_top_score() -> None:
    top = _top(np.random.default_rng(5))
    shifted = top[0, 1:] + TRANSLATE_AMOUNT - top[0, 20]  # ranks 2..21; the minimum becomes 1
    shape, _, scale = stats.weibull_min.fit(shifted, floc=0)
    expected = ((top[0, 0] + TRANSLATE_AMOUNT - top[0, 20]) / scale) ** shape

    assert statistic(top)[0] == pytest.approx(expected, rel=1e-3)


def test_statistic_skips_the_top_score_when_fitting() -> None:
    top = _top(np.random.default_rng(6))
    raised = top.copy()
    raised[0, 0] += 0.2

    assert statistic(raised)[0] > statistic(top)[0]
    # The same fit: both statistics are powers of (s1 + 1 - s21) / scale with one shape.
    shifted = top[0, 1:] + TRANSLATE_AMOUNT - top[0, 20]
    scale, shape = weibull_mle(shifted[None, :])
    ratio = (raised[0, 0] + 1 - top[0, 20]) / (top[0, 0] + 1 - top[0, 20])
    assert statistic(raised)[0] / statistic(top)[0] == pytest.approx(ratio ** shape[0], rel=1e-9)


def test_statistic_does_not_change_under_a_common_shift_of_the_scores() -> None:
    top = _top(np.random.default_rng(7), rows=3)

    assert statistic(top + 5.0) == pytest.approx(statistic(top), rel=1e-9)


def test_statistic_is_undefined_when_ranks_2_to_21_are_all_equal() -> None:
    top = np.array([[1.0] + [0.0] * 20])

    assert math.isnan(statistic(top)[0])


def test_fires_when_the_fitted_cdf_at_the_top_score_exceeds_delta() -> None:
    z = np.array([2.9, 3.1, np.nan])  # W(s1) = 1 - exp(-z); -log(0.05) = 2.9957

    assert fires(z, alpha=0.05).tolist() == [False, True, False]


def test_cell_reading_gives_deployed_and_matched_rates_at_unit_weights() -> None:
    # Two questions, each with 2 null rows and 1 answer row.
    null = {
        "question": np.array([0, 0, 1, 1]),
        "z": np.array([5.0, 1.0, 2.0, 0.5]),
        "gap": np.array([9.0, 1.0, 1.0, 1.0]),
        "gap_fired": np.array([True, False, False, False]),
    }
    answer = {
        "question": np.array([0, 1]),
        "z": np.array([6.0, 1.5]),
        "gap_fired": np.array([True, False]),
        "evidence": np.array([True, True]),
    }

    found = cell_reading(null, answer, np.ones(2), alpha=0.05)

    assert found["frr/meta"] == pytest.approx(0.25)  # z > 2.9957 on one of four rows
    assert found["frr/gap"] == pytest.approx(0.25)
    assert found["plain/meta"] == pytest.approx(0.5)
    assert found["strict/meta"] == pytest.approx(0.5)
    # Matched to the gap test's one null fire: the threshold is the second largest z, 2.0.
    assert found["threshold/meta_matched"] == pytest.approx(2.0)
    assert found["frr/meta_matched"] == pytest.approx(0.25)
    assert found["plain/meta_matched"] == pytest.approx(0.5)


def test_matches_needs_both_intervals_to_contain_zero() -> None:
    inside = {"ci_low": -0.01, "ci_high": 0.02}
    outside = {"ci_low": 0.01, "ci_high": 0.02}

    assert matches(inside, inside) is True
    assert matches(outside, inside) is False
    assert matches(inside, outside) is False


def test_the_label_says_the_baseline_was_computed_after_the_run() -> None:
    assert "after the held-out run" in LABEL
    assert "code written after its outputs existed" in LABEL


def _gap_cell(frr: float) -> dict[str, dict[str, float]]:
    reading = {"point": frr, "ci_low": frr - 0.01, "ci_high": frr + 0.01}
    return {f"{kind}/{rule}": dict(reading) for kind in ("frr", "plain", "strict")
            for rule in ("gap", "gap_deployed")}  # fmt: skip


def test_gap_deviations_is_empty_when_the_gap_test_rates_equal_the_committed_ones() -> None:
    ours = {"sizes": {"0.05": {"N0": _gap_cell(0.02)}}}
    committed = {"sizes": {"0.05": {"N0": _gap_cell(0.02)}}}

    assert gap_deviations("s", ours, committed) == []


def test_gap_deviations_names_a_rate_that_differs_from_the_committed_reading() -> None:
    ours = {"sizes": {"0.05": {"N0": _gap_cell(0.02)}}}
    committed = {"sizes": {"0.05": {"N0": _gap_cell(0.03)}}}

    found = gap_deviations("s", ours, committed)

    assert len(found) == 9  # three rates, each with its point and both interval ends
    assert found[0].startswith("s 0.05/N0 frr point")
