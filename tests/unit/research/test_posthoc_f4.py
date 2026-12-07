"""Tests for the post hoc F4 recheck (``research/posthoc/f4_check.py``); toy numbers only."""

from __future__ import annotations

from fractions import Fraction

import numpy as np
import pytest

from research.abstention.stats import block_pvalue, block_statistic
from research.posthoc.f4_check import cell_check, deviations, gap_p_values


def test_gap_p_values_match_the_closed_form_of_section_5_1() -> None:
    top = np.array([[21.0 - i for i in range(21)]])
    top[0, 0] = 25.0  # D_1 = 5, D_i = i for i = 2..20, their mean is 11

    p = gap_p_values(top)

    assert p[0] == pytest.approx((1 + (5 / 11) / 19) ** -19)


def test_gap_p_values_agree_with_the_package_statistic_on_random_rows() -> None:
    rng = np.random.default_rng(7)
    top = -np.sort(-rng.normal(size=(50, 21)), axis=1)

    assert gap_p_values(top) == pytest.approx(block_pvalue(block_statistic(top)))


def test_gap_p_values_are_undefined_when_the_lower_spacings_are_all_zero() -> None:
    top = np.array([[1.0] + [0.0] * 20])

    assert np.isnan(gap_p_values(top)[0])


def test_cell_check_counts_the_resamples_with_frr_above_alpha_exactly() -> None:
    # Two questions with 10 rows each: question 0 fires on 1 row, question 1 on none.
    question = np.repeat([0, 1], 10)
    p_values = np.full(20, 0.5)
    p_values[0] = 0.01
    weights = np.array([[1, 1], [2, 0], [0, 2], [1, 1]])  # FRR* = 0.05, 0.10, 0.00, 0.05

    found = cell_check(p_values, question, weights, Fraction("0.05"))

    assert found["rows"] == 20
    assert found["fires"] == 1
    assert found["point_frr"] == pytest.approx(0.05)
    assert found["resamples"] == 4
    assert found["resamples_above_alpha"] == 1  # 0.05 itself is not above alpha
    assert found["max_frr_star"] == pytest.approx(0.10)
    assert found["p_f4"] == pytest.approx((1 + 3) / 5)


def test_cell_check_never_counts_an_undefined_p_value_as_a_fire() -> None:
    question = np.zeros(4, dtype=np.intp)
    p_values = np.array([np.nan, np.nan, 0.5, 0.5])

    found = cell_check(p_values, question, np.array([[1]]), Fraction("0.1"))

    assert found["fires"] == 0
    assert found["resamples_above_alpha"] == 0
    assert found["p_f4"] == 1.0


def test_deviations_names_a_cell_with_a_resample_above_alpha() -> None:
    cell = {
        "scorer": "s", "size": "N0", "alpha": "0.05", "point_frr": 0.01, "p_f4": 0.9,
        "resamples_above_alpha": 3, "committed_point_frr": 0.01, "committed_p_f4": 0.9,
    }  # fmt: skip

    assert deviations([cell]) == ["s N0/0.05: 3 resamples have the gap test's FRR above alpha"]


def test_deviations_names_a_cell_that_differs_from_the_committed_readings() -> None:
    cell = {
        "scorer": "s", "size": "N0", "alpha": "0.05", "point_frr": 0.01, "p_f4": 1.0,
        "resamples_above_alpha": 0, "committed_point_frr": 0.02, "committed_p_f4": 1.0,
    }  # fmt: skip

    assert deviations([cell]) == ["s N0/0.05: point FRR 0.01 differs from the committed 0.02"]


def test_deviations_is_empty_when_every_cell_fits_the_explanation() -> None:
    cell = {
        "scorer": "s", "size": "N0", "alpha": "0.05", "point_frr": 0.01, "p_f4": 1.0,
        "resamples_above_alpha": 0, "committed_point_frr": 0.01, "committed_p_f4": 1.0,
    }  # fmt: skip

    assert deviations([cell]) == []
