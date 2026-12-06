"""Tests for the procedure resample draws of Amendment 2 (PROPOSAL.md 8.2.7, gate review)."""

from __future__ import annotations

import numpy as np

from research.abstention.amendment2.resamples import (
    PROCEDURE_RESAMPLES,
    development_draws,
    procedure_draws,
)
from research.abstention.experiments.common import cell_rng
from research.abstention.experiments.step2_analysis import bootstrap_draws


def test_procedure_draws_take_development_indices_first_then_held_out() -> None:
    rng = cell_rng("amend2-procedure", "bge-small")
    expected_development = bootstrap_draws(199, 40, rng)
    expected_heldout = bootstrap_draws(301, 40, rng)

    development, heldout = procedure_draws("bge-small", 199, 301, resamples=40)

    np.testing.assert_array_equal(development, expected_development)
    np.testing.assert_array_equal(heldout, expected_heldout)


def test_development_draws_need_no_held_out_count_and_match_the_procedure_draws() -> None:
    development, _ = procedure_draws("minilm", 199, 301, resamples=40)

    np.testing.assert_array_equal(development_draws("minilm", 199, resamples=40), development)


def test_procedure_draws_default_to_2000_resamples_per_scorer() -> None:
    development, heldout = procedure_draws("e5-base", 7, 9)

    assert PROCEDURE_RESAMPLES == 2000
    assert development.shape == (2000, 7) and heldout.shape == (2000, 9)
    assert not np.array_equal(development_draws("bm25", 7), development_draws("e5-base", 7))
