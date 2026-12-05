"""Tests for the Step 2 pilot's scoring, row round trip and report."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from research.abstention.data.memories import MemorySpec
from research.abstention.experiments.common import read_csv_gz, write_csv_gz
from research.abstention.experiments.step2_analysis import analyse
from research.abstention.experiments.step2_pilot import (
    SCORE_COLUMNS,
    score_memory,
    table_from_rows,
)
from research.abstention.experiments.step2_report import qq_plot, render_summary
from tests.unit.research.test_abstention_step2_analysis import _synthetic_table

TEXTS = tuple(f"t{i}" for i in range(30))


def _vectors() -> tuple[np.ndarray, dict[str, int], np.ndarray]:
    rng = np.random.default_rng(3)
    vectors = rng.normal(size=(len(TEXTS), 8)).astype(np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors, {t: i for i, t in enumerate(TEXTS)}, vectors[4].copy()


def test_score_memory_keeps_the_top_scores_in_decreasing_order() -> None:
    vectors, row_of, query = _vectors()
    memory = MemorySpec("III", "N0", "q", "q", TEXTS)

    row = score_memory(memory, vectors, row_of, query, frozenset({"t4"}))

    scores = [row[c] for c in SCORE_COLUMNS]
    assert scores == sorted(scores, reverse=True)
    assert scores[0] == pytest.approx(1.0)
    assert row["top_is_evidence"] is True
    assert row["items"] == 30


def test_score_memory_rejects_a_memory_smaller_than_k_plus_one() -> None:
    vectors, row_of, query = _vectors()

    with pytest.raises(ValueError, match="fewer than"):
        score_memory(
            MemorySpec("I-a", "N0", "q", "h", TEXTS[:20]), vectors, row_of, query, frozenset()
        )


def test_rows_round_trip_through_the_csv_into_a_table(tmp_path: Path) -> None:
    vectors, row_of, query = _vectors()
    rows = [
        score_memory(
            MemorySpec("I-a", "N0", "q", "h", TEXTS), vectors, row_of, query, frozenset()
        ),
        score_memory(
            MemorySpec("III", "N0", "q", "q", TEXTS), vectors, row_of, query, frozenset({"t4"})
        ),
    ]
    write_csv_gz(tmp_path / "rows.csv.gz", rows)

    table = table_from_rows(read_csv_gz(tmp_path / "rows.csv.gz"))

    assert table.top.shape == (2, 21)
    assert table.top[1, 0] == rows[1]["s01"]
    np.testing.assert_array_equal(table.top_is_evidence, [False, True])
    np.testing.assert_array_equal(table.category, ["I-a", "III"])


def test_report_renders_every_section_and_the_plot(tmp_path: Path) -> None:
    table = _synthetic_table()
    readings = analyse(table, resamples=100)
    manifest = {
        "git": {"commit": "0" * 40, "tracked_changes": False},
        "embedding": {"device": "cpu", "items": 10, "queries": 2, "encoded_now": 0, "seconds": 0},
        "development_questions": 40,
        "memories": int(table.top.shape[0]),
        "encoder": {"model": "m", "revision": "r" * 40},
    }

    summary = render_summary(readings, manifest)
    qq_plot(table, tmp_path / "qq.png")

    for heading in ("## Decisions", "## False-retrieval rate", "## F3 in detail", "QQ plot"):
        assert heading in summary
    assert "| F3 |" in summary
    assert (tmp_path / "qq.png").stat().st_size > 0
