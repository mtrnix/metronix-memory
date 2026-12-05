"""Tests for the Step 1 replication diagnostic."""

from __future__ import annotations

import numpy as np
import pytest

from research.abstention.experiments.step1_diagnostics import (
    capacity_rows,
    checkpoint_rows,
    checkpoint_top,
    checkpoint_verdict,
)


@pytest.mark.parametrize("source", ["ziggurat", "inverse_cdf", "exact_sampler"])
def test_every_source_gives_decreasing_top_scores(source: str) -> None:
    top = checkpoint_top(source, replicate=0, n=200, trials=50)

    assert top.shape == (50, 51)
    assert np.all(np.diff(top, axis=1) < 0)


def test_unknown_source_is_rejected() -> None:
    with pytest.raises(ValueError):
        checkpoint_top("box_muller", replicate=0, n=200, trials=5)


def _row(source: str, alpha: float, z: float) -> dict[str, object]:
    return {"source": source, "block": "pooled", "k": 20, "alpha": alpha, "z": z}


def test_verdict_is_chance_when_every_pooled_source_is_within_limits() -> None:
    rows = [_row(s, a, 1.0) for s in ("ziggurat", "inverse_cdf") for a in (0.05, 0.1)]

    assert checkpoint_verdict(rows) == "chance"


def test_verdict_is_systematic_when_the_pooled_ziggurat_source_misses_at_005() -> None:
    rows = [_row("ziggurat", 0.05, -3.5), _row("inverse_cdf", 0.05, 0.2)]

    assert checkpoint_verdict(rows) == "systematic"


def test_verdict_is_unresolved_otherwise() -> None:
    rows = [_row("ziggurat", 0.05, 0.5), _row("inverse_cdf", 0.05, 3.4)]

    assert checkpoint_verdict(rows) == "unresolved"


def test_checkpoint_rows_cover_every_k_and_level() -> None:
    top = checkpoint_top("exact_sampler", replicate=0, n=200, trials=400)

    rows = checkpoint_rows("exact_sampler", "pooled", top)

    assert len(rows) == 12
    assert {row["k"] for row in rows} == {10, 20, 50}


def test_capacity_rows_pool_the_replicates() -> None:
    rows = capacity_rows([0.06, 0.064], formula=0.061, formula_se=0.0005, trials=1_000)

    assert rows[-1]["block"] == "pooled"
    assert rows[-1]["trials"] == 2_000
    assert rows[-1]["simulated"] == pytest.approx(0.062)
