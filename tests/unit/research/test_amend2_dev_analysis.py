"""Tests for the Amendment 2 development readings (``docs/research/PROPOSAL.md``, 8.2.9).

Synthetic scores only.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from research.abstention.amendment2.dev_analysis import (
    ALPHAS,
    FACTORS,
    MemoryRows,
    development_readings,
    frozen_values,
    threshold_of,
)
from research.abstention.amendment2.estimator import (
    Calibration,
    bound_inversion_tau,
    frr_hat,
    matched_rule_threshold,
    own_haystack_tau,
    tau_hat,
)
from research.abstention.experiments.step2_analysis import matched_threshold
from research.abstention.stats import block_pvalue, block_statistic

QUESTIONS, HAYSTACKS, N0 = 30, 40, 500
SIZES = ("N0", "3x", "10x", "30x", "100x")


def _top(rng: np.random.Generator, rows: int, shift: np.ndarray) -> np.ndarray:
    draws = rng.gumbel(size=(rows, 60)) * 0.02 + shift[:, None]
    return np.sort(draws, axis=1)[:, ::-1][:, :21]


@pytest.fixture(scope="module")
def calibration() -> Calibration:
    rng = np.random.default_rng(1)
    query = np.repeat([f"q{i:02d}" for i in range(QUESTIONS)], HAYSTACKS)
    shift = np.repeat(rng.normal(0.5, 0.02, QUESTIONS), HAYSTACKS)
    return Calibration(
        query_id=query, n0=np.full(query.size, N0), top=_top(rng, query.size, shift)
    )


@pytest.fixture(scope="module")
def rows() -> MemoryRows:
    """5 I-a rows per question and size, growing; one III and one II-a row per question."""
    rng = np.random.default_rng(2)
    labels, tops, evidence = [], [], []
    for q in range(QUESTIONS):
        for size, lift in zip(SIZES, (0.0, 0.02, 0.04, 0.06, 0.08), strict=True):
            for category, count in (("I-a", 5), ("III", 1), ("II-a", 1)):
                bump = 0.05 if category == "III" else 0.0
                tops.append(_top(rng, count, np.full(count, 0.5 + lift + bump)))
                labels += [(category, size, f"q{q:02d}")] * count
                evidence += [category == "III" and q % 2 == 0] * count
    category, size, query = (np.array(column) for column in zip(*labels, strict=True))
    return MemoryRows(category, size, query, np.vstack(tops), np.array(evidence))


@pytest.fixture(scope="module")
def frozen(calibration: Calibration, rows: MemoryRows) -> dict[str, object]:
    return frozen_values(calibration, rows)


def test_rows_select_cells_and_derive_margin_and_gap(rows: MemoryRows) -> None:
    cell = rows.cell("I-a", "10x")

    assert cell.size == 5 * QUESTIONS
    assert set(rows.category[cell]) == {"I-a"} and set(rows.size[cell]) == {"10x"}
    np.testing.assert_array_equal(rows.margin, rows.top[:, 0] - rows.top[:, 1])
    np.testing.assert_array_equal(rows.p_value, block_pvalue(block_statistic(rows.top)))


def test_frozen_thresholds_are_the_estimator_values(
    calibration: Calibration, rows: MemoryRows, frozen: dict[str, object]
) -> None:
    for alpha in ALPHAS:
        key = str(alpha)
        for m in (1, *FACTORS.values()):
            assert frozen["c"][key][str(m)] == tau_hat(calibration, m, alpha)
        for m in FACTORS.values():
            assert frozen["bound_inversion"][key][str(m)] == bound_inversion_tau(
                calibration, m, alpha
            )
            assert frozen["own_haystack"][key][str(m)] == own_haystack_tau(calibration, m, alpha)
        margin = calibration.top[:, 0] - calibration.top[:, 1]
        assert frozen["margin_deployed"][key] == matched_rule_threshold(margin, alpha)
        for size in SIZES:
            null = rows.top[rows.cell("I-a", size), 0]
            assert frozen["o_dev"][key][size] == matched_rule_threshold(null, alpha)


def test_f5_predictions_use_the_uncorrected_threshold(
    calibration: Calibration, frozen: dict[str, object]
) -> None:
    for alpha in ALPHAS:
        tau_1 = tau_hat(calibration, 1, alpha)
        for m in FACTORS.values():
            assert frozen["f5_prediction"][str(alpha)][str(m)] == frr_hat(calibration, tau_1, m)


def test_f5_own_haystack_form_is_one_minus_mean_of_a_q_to_the_m(
    calibration: Calibration, frozen: dict[str, object]
) -> None:
    tau_1 = tau_hat(calibration, 1, 0.05)
    s1 = calibration.top[:, 0].reshape(QUESTIONS, HAYSTACKS)
    a_q = (s1 <= tau_1).mean(axis=1)

    for m in FACTORS.values():
        expected = 1 - float(np.mean(a_q**m))
        assert frozen["f5_own_haystack"]["0.05"][str(m)] == pytest.approx(expected, abs=1e-15)


def test_threshold_of_c_is_tau_m_at_its_size_and_u_at_n0(frozen: dict[str, object]) -> None:
    assert threshold_of(frozen, "C", "10x", 0.05) == frozen["c"]["0.05"]["10"]
    assert threshold_of(frozen, "C", "N0", 0.05) == frozen["c"]["0.05"]["1"]
    assert threshold_of(frozen, "U", "100x", 0.10) == frozen["c"]["0.1"]["1"]
    assert threshold_of(frozen, "O-dev", "30x", 0.05) == frozen["o_dev"]["0.05"]["30x"]


def test_development_rates_count_fires_on_the_right_rows(
    rows: MemoryRows, frozen: dict[str, object]
) -> None:
    reading = development_readings(rows, frozen, 0.05)

    null, answer = rows.cell("I-a", "100x"), rows.cell("III", "100x")
    tau = frozen["c"]["0.05"]["100"]
    cell = reading["sizes"]["100x"]
    assert cell["frr"]["C"] == pytest.approx(float((rows.top[null, 0] > tau).mean()))
    fired = rows.top[answer, 0] > tau
    assert cell["plain"]["C"] == pytest.approx(float(fired.mean()))
    assert cell["strict"]["C"] == pytest.approx(
        float((fired & rows.top_is_evidence[answer]).mean())
    )
    assert cell["frr"]["gap_deployed"] == pytest.approx(
        float((np.nan_to_num(rows.p_value[null], nan=2.0) <= 0.05).mean())
    )


def test_matched_comparators_fire_at_most_as_often_as_c_on_the_nulls(
    rows: MemoryRows, frozen: dict[str, object]
) -> None:
    reading = development_readings(rows, frozen, 0.05)

    for size in SIZES:
        cell, null = reading["sizes"][size], rows.cell("I-a", size)
        fires = int((rows.top[null, 0] > threshold_of(frozen, "C", size, 0.05)).sum())
        assert cell["c_fires"] == fires
        tau = matched_threshold(rows.margin[null], fires)
        assert cell["thresholds"]["margin_matched"] == tau
        assert int((rows.margin[null] > tau).sum()) <= fires
        gap = np.where(np.isnan(rows.gap_statistic[null]), -math.inf, rows.gap_statistic[null])
        assert int((gap > cell["thresholds"]["gap_matched"]).sum()) <= fires


def test_a_side_reading_that_cannot_be_fitted_is_recorded_not_raised(
    calibration: Calibration, rows: MemoryRows
) -> None:
    flat = calibration.top.copy()
    first = calibration.query_id == "q00"
    flat[first] = 0.5  # one question with no tail spread: P3-shift cannot be fitted
    cal = Calibration(query_id=calibration.query_id, n0=calibration.n0, top=flat)

    frozen = frozen_values(cal, rows)
    reading = development_readings(rows, frozen, 0.05)

    assert set(frozen["p3_shift"]) == {"not_computed"}
    assert "P3-shift" in frozen["p3_shift"]["not_computed"]
    assert "p3_shift" not in reading["sizes"]["10x"]["frr"]
    assert reading["sizes"]["10x"]["frr"]["C"] is not None


def test_top1_rate_on_category_iii_is_reported_at_every_size_without_abstention(
    rows: MemoryRows, frozen: dict[str, object]
) -> None:
    reading = development_readings(rows, frozen, 0.05)

    for size in SIZES:
        answer = rows.cell("III", size)
        cell = reading["sizes"][size]
        assert cell["top1_no_abstention"] == pytest.approx(
            float(rows.top_is_evidence[answer].mean())
        )
        assert all(
            rate is None or rate <= cell["top1_no_abstention"] for rate in cell["strict"].values()
        )
