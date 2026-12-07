"""The paper's figures: their data come from committed result files, and each SVG names it."""

from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from pathlib import Path

from research.posthoc import paper_figures

SIZES = ("N0", "3x", "10x", "30x", "100x")


def _reading(point: float) -> dict[str, float]:
    return {"point": point, "ci_low": point - 0.01, "ci_high": point + 0.01}


def _heldout() -> dict[str, object]:
    """A toy ``readings.json`` with one value per scorer and size."""
    rules = ("C", "U", "O-ho", "margin_deployed", "gap_deployed")
    sizes = {
        size: {
            "frr/U": _reading(0.05 + 0.1 * index),
            **{f"strict/{rule}": _reading(0.2 - 0.01 * index) for rule in rules},
        }
        for index, size in enumerate(SIZES)
    }
    grown = {
        size: {"observed": 0.05 + 0.1 * index, "predicted": 0.06 + 0.1 * index}
        for index, size in enumerate(SIZES)
        if size != "N0"
    }
    scorer = {
        "sizes": {"0.05": sizes},
        "f5": {"0.05": {"sizes": grown}},
        "top1_ceiling": {size: _reading(0.5 - 0.05 * index) for index, size in enumerate(SIZES)},
    }
    return {"scorers": dict.fromkeys(("bge-small", "minilm", "e5-base", "bm25"), scorer)}


def test_drift_rows_give_the_observed_and_predicted_rate_at_every_size() -> None:
    # Act
    found = paper_figures.drift_rows(_heldout())

    # Assert
    assert len(found) == 4 * 5
    assert found[0] == {
        "scorer": "bge-small", "size": "native", "factor": "1", "observed": "0.050000",
        "observed_low": "0.040000", "observed_high": "0.060000", "predicted": "0.050000",
    }  # fmt: skip
    assert found[2]["size"] == "10x"
    assert found[2]["predicted"] == "0.260000"


def test_cost_rows_give_the_ceiling_and_each_rule_at_every_size() -> None:
    # Act
    found = paper_figures.cost_rows(_heldout())

    # Assert: the ceiling and five rules, at five sizes, for four scorers.
    assert len(found) == 4 * 5 * 6
    assert found[0] == {
        "scorer": "bge-small", "size": "native", "factor": "1", "series": "top-1 ceiling",
        "rate": "0.500000",
    }  # fmt: skip
    assert {row["series"] for row in found} == {
        "top-1 ceiling", "size-corrected threshold", "fixed margin", "gap test",
        "in-sample oracle", "fixed threshold",
    }  # fmt: skip


def test_tradeoff_rows_keep_the_curve_points_under_plain_names() -> None:
    # Arrange
    point = {
        "scorer": "minilm", "size": "N0", "statistic": "top_score", "target": "0.005",
        "threshold": "0.7", "null_fires": "7", "null_rows": "1505", "frr": "0.004651162790697674",
        "strict_fires": "26", "answer_rows": "282", "strict": "0.09219858156028368",
        "plain": "0.19",
    }  # fmt: skip
    ceilings = {("minilm", "N0"): 0.358}

    # Act
    found = paper_figures.tradeoff_rows([point], ceilings)

    # Assert
    assert found == [
        {
            "scorer": "MiniLM", "size": "native", "statistic": "top score", "target": "0.005",
            "frr": "0.004651", "strict": "0.092199", "ceiling": "0.358000",
        }
    ]  # fmt: skip


def test_to_csv_writes_a_header_and_one_line_per_row() -> None:
    # Act
    found = paper_figures.to_csv([{"a": "1", "b": "2"}, {"a": "3", "b": "4"}])

    # Assert
    assert found == "a,b\n1,2\n3,4\n"


def test_write_figure_saves_the_data_and_an_svg_that_names_its_digest(tmp_path: Path) -> None:
    # Arrange
    rows = paper_figures.drift_rows(_heldout())

    # Act
    paper_figures.write_figure("drift", rows, tmp_path)

    # Assert
    data = (tmp_path / "drift.csv").read_text()
    svg = (tmp_path / "drift.svg").read_text()
    assert data == paper_figures.to_csv(rows)
    assert f"data sha256 {hashlib.sha256(data.encode()).hexdigest()}" in svg
    assert ET.fromstring(svg).tag.endswith("svg")


def test_committed_figure_data_equal_a_fresh_generation() -> None:
    # Arrange
    fresh = paper_figures.data()

    # Act
    committed = {
        name: (paper_figures.FIGURES / f"{name}.csv").read_text() for name in paper_figures.NAMES
    }

    # Assert
    assert committed == {name: paper_figures.to_csv(rows) for name, rows in fresh.items()}
