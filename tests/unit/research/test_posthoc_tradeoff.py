"""Tests for the post hoc trade-off curves (``research/posthoc/tradeoff.py``); toy numbers only."""

from __future__ import annotations

import math
from fractions import Fraction

import numpy as np
import pytest

from research.abstention.stats import block_statistic
from research.posthoc import tradeoff


def _cell(values: list[float], evidence: list[bool] | None = None) -> dict[str, object]:
    """One question per row, the same values for every statistic."""
    array = np.array(values, dtype=np.float64)
    flags = np.array(evidence if evidence is not None else [False] * len(values), dtype=np.bool_)
    return {
        "question": np.arange(len(values), dtype=np.intp),
        "values": dict.fromkeys(tradeoff.STATISTICS, array),
        "evidence": flags,
    }


def test_statistic_values_are_the_top_score_the_margin_and_the_gap_statistic() -> None:
    # Arrange
    rng = np.random.default_rng(3)
    top = -np.sort(-rng.normal(size=(40, 21)), axis=1)

    # Act
    found = tradeoff.statistic_values(top)

    # Assert
    assert found["top_score"] == pytest.approx(top[:, 0])
    assert found["margin"] == pytest.approx(top[:, 0] - top[:, 1])
    assert found["gap"] == pytest.approx(block_statistic(top))


def test_an_undefined_gap_statistic_never_fires() -> None:
    # Arrange
    top = np.array([[1.0] + [0.0] * 20])

    # Act
    found = tradeoff.statistic_values(top)

    # Assert
    assert found["gap"][0] == -math.inf


def test_allowed_fires_is_the_exact_floor_of_the_level_times_the_rows() -> None:
    # Act and assert
    assert tradeoff.allowed_fires(Fraction("0.05"), 1505.0) == 75
    assert tradeoff.allowed_fires(Fraction("0.2"), 1505.0) == 301
    assert tradeoff.allowed_fires(Fraction("0.01"), 99.0) == 0


def test_operating_point_matches_the_threshold_on_the_nulls_and_reads_the_answer_rates() -> None:
    # Arrange: ten nulls 1..10; level 0.2 allows two fires, so the threshold is 8.
    null = _cell([float(v) for v in range(1, 11)])
    answer = _cell([8.5, 7.0, 9.5], evidence=[True, True, False])

    # Act
    found = tradeoff.operating_point(
        null, answer, (np.ones(10), np.ones(3)), "top_score", Fraction("0.2")
    )

    # Assert
    assert found["threshold"] == 8.0
    assert found["frr"] == pytest.approx(0.2)
    assert found["plain"] == pytest.approx(2 / 3)
    assert found["strict"] == pytest.approx(1 / 3)


def test_operating_point_weights_each_row_by_its_question() -> None:
    # Arrange: the null with the largest value is drawn three times, so one fire is allowed
    # only below a level of 3/12 and the threshold moves up to that row's value.
    null = _cell([float(v) for v in range(1, 11)])
    answer = _cell([9.5, 10.5], evidence=[True, True])
    null_weights = np.array([1.0] * 9 + [3.0])

    # Act
    found = tradeoff.operating_point(
        null, answer, (null_weights, np.array([1.0, 3.0])), "top_score", Fraction("0.2")
    )

    # Assert: floor(0.2 * 12) = 2 weighted fires allowed; the top row alone weighs 3.
    assert found["threshold"] == 10.0
    assert found["frr"] == 0.0
    assert found["strict"] == pytest.approx(3 / 4)


def test_curve_has_one_point_per_grid_level_and_never_falls() -> None:
    # Arrange
    rng = np.random.default_rng(5)
    null = _cell(rng.normal(size=400).tolist())
    answer = _cell((rng.normal(size=80) + 1).tolist(), evidence=[True, False] * 40)

    # Act
    found = tradeoff.curve(null, answer, "margin")

    # Assert
    assert [point["target"] for point in found] == list(tradeoff.GRID)
    assert all(a["frr"] <= b["frr"] for a, b in zip(found, found[1:], strict=False))
    assert all(a["strict"] <= b["strict"] for a, b in zip(found, found[1:], strict=False))
    assert all(point["frr"] <= float(Fraction(point["target"])) for point in found)


def test_level_summary_gives_points_intervals_and_the_share_of_the_ceiling() -> None:
    # Arrange
    null = _cell([float(v) for v in range(1, 11)])
    answer = _cell([8.5, 7.0, 9.5, 2.0], evidence=[True, True, False, True])
    weights = np.ones((5, 10), dtype=np.int64)

    # Act
    found = tradeoff.level_summary(null, answer, weights, "top_score", Fraction("0.2"))

    # Assert: the ceiling is 3 of 4, the strict rate 1 of 4.
    assert found["strict"]["point"] == pytest.approx(0.25)
    assert found["share"]["point"] == pytest.approx(1 / 3)
    assert found["frr"]["point"] == pytest.approx(0.2)
    assert found["share"]["ci_low"] == pytest.approx(1 / 3)
    assert found["share"]["ci_high"] == pytest.approx(1 / 3)


def test_oracle_deviations_reports_a_reading_that_differs_from_the_run() -> None:
    # Arrange
    reading = {"point": 0.1, "ci_low": 0.05, "ci_high": 0.15}
    ours = {"sizes": {"N0": {"top_score": {"0.05": {"frr": reading, "strict": reading}}}}}
    same = {"sizes": {"0.05": {"N0": {"frr/O-ho": reading, "strict/O-ho": reading}}}}
    other = {
        "sizes": {"0.05": {"N0": {"frr/O-ho": reading, "strict/O-ho": {**reading, "point": 0.2}}}}
    }

    # Act
    equal = tradeoff.oracle_deviations("toy", ours, same)
    differing = tradeoff.oracle_deviations("toy", ours, other)

    # Assert
    assert equal == []
    assert differing == ["toy N0 strict point: 0.1 != 0.2"]
