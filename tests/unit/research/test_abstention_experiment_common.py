"""Tests for the shared experiment helpers (seeding, rate summaries, result files)."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import numpy as np
import pytest

from research.abstention.experiments.common import (
    cell_rng,
    clopper_pearson,
    rate_summary,
    read_csv_gz,
    write_csv_gz,
    write_json,
)


def test_cell_rng_is_deterministic_and_distinct_per_key() -> None:
    first = cell_rng("prop1", 1000, 20).standard_normal(3)
    again = cell_rng("prop1", 1000, 20).standard_normal(3)
    other = cell_rng("prop1", 1000, 50).standard_normal(3)

    np.testing.assert_array_equal(first, again)
    assert not np.allclose(first, other)


def test_clopper_pearson_brackets_the_estimate() -> None:
    lower, upper = clopper_pearson(successes=50, trials=1000, level=0.95)

    assert lower < 0.05 < upper
    assert lower == pytest.approx(0.03733, abs=1e-4)
    assert upper == pytest.approx(0.06539, abs=1e-4)


def test_clopper_pearson_handles_the_edges() -> None:
    assert clopper_pearson(0, 100)[0] == 0.0
    assert clopper_pearson(100, 100)[1] == 1.0


def test_rate_summary_reports_rate_error_and_z_score() -> None:
    rejected = np.array([True] * 60 + [False] * 940)

    summary = rate_summary(rejected, alpha=0.05)

    assert summary["trials"] == 1000
    assert summary["rate"] == pytest.approx(0.06)
    assert summary["z"] == pytest.approx((0.06 - 0.05) / np.sqrt(0.05 * 0.95 / 1000))
    assert summary["ratio"] == pytest.approx(1.2)
    assert summary["ci_low"] < 0.06 < summary["ci_high"]


def test_csv_round_trip(tmp_path: Path) -> None:
    rows = [
        {"family": "gaussian", "n": 10, "rate": 0.25},
        {"family": "uniform", "n": 3, "rate": 0.5},
    ]
    path = tmp_path / "rows.csv.gz"

    write_csv_gz(path, rows)

    with gzip.open(path, "rt") as handle:
        assert handle.readline().strip() == "family,n,rate"
    assert read_csv_gz(path) == [
        {"family": "gaussian", "n": "10", "rate": "0.25"},
        {"family": "uniform", "n": "3", "rate": "0.5"},
    ]


def test_write_csv_gz_rejects_rows_with_different_columns(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        write_csv_gz(tmp_path / "bad.csv.gz", [{"a": 1}, {"b": 2}])


def test_write_json_is_stable(tmp_path: Path) -> None:
    path = tmp_path / "manifest.json"

    write_json(path, {"b": 1, "a": [1.5, 2]})

    assert json.loads(path.read_text()) == {"a": [1.5, 2], "b": 1}
    assert path.read_text().endswith("\n")
