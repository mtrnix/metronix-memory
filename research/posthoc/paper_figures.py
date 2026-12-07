"""Figures of ``docs/research/PAPER.md``, drawn from committed result files only.

Written after the held-out outputs of Amendment 2 existed; not part of the frozen code.
Each figure has a data table, a function of JSON or CSV files under
``research/abstention/results/``. ``python -m research.posthoc.paper_figures`` writes, per
figure, ``<name>.csv`` (the plotted values) and ``<name>.svg`` to
``docs/research/paper/figures/``. The SVG's metadata names the SHA-256 of its CSV, so
``research/posthoc/paper_check.py`` can tell that a committed figure was drawn from the
committed results without comparing renderings. No dataset is read and no score is computed.

- ``drift``: the fixed threshold's false-retrieval rate against memory size, observed and
  predicted, per scorer (held-out run);
- ``cost``: the top-1 ceiling and each rule's strict answer rate against memory size, per
  scorer (held-out run);
- ``tradeoff``: strict answer rate against false-retrieval rate for three statistics
  (post hoc, ``research/posthoc/tradeoff.py``).
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import matplotlib
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from research.abstention.experiments.common import REPO_ROOT
from research.posthoc.names import RULE_NAMES, SCORER_NAMES, SIZE_NAMES, STATISTIC_NAMES

RESULTS = REPO_ROOT / "research/abstention/results"
FIGURES = REPO_ROOT / "docs/research/paper/figures"
NAMES = ("drift", "cost", "tradeoff")
PRIMARY = "0.05"
LEVEL = 0.05
SIZES = ("N0", "3x", "10x", "30x", "100x")
FACTORS = {"N0": 1, "3x": 3, "10x": 10, "30x": 30, "100x": 100}
CEILING = "top-1 ceiling"
COST_RULES = ("C", "margin_deployed", "gap_deployed", "O-ho", "U")
TRADEOFF_SIZES = ("N0", "10x", "100x")
AGREEMENT = 1e-12  # the two readings of one observed rate must be the same number
CREATOR = "research/posthoc/paper_figures.py"
HEADROOM = 1.06  # the y-axis ends this far above the largest plotted value

# Presentation. Text and axes use neutral inks; a hue marks a series, never a value.
INK = "#191919"
MUTED = "#666666"
GRID = "#e6e6e6"
BLUE, ORANGE, AQUA, VIOLET = "#257de0", "#f47230", "#00b894", "#6a4ce2"
COST_STYLE: Mapping[str, Mapping[str, Any]] = {
    CEILING: {"color": INK, "marker": None, "linestyle": "-", "linewidth": 2.4},
    RULE_NAMES["C"]: {"color": BLUE, "marker": "o", "linestyle": "-"},
    RULE_NAMES["margin_deployed"]: {"color": ORANGE, "marker": "s", "linestyle": "-"},
    RULE_NAMES["gap_deployed"]: {"color": AQUA, "marker": "^", "linestyle": "-"},
    RULE_NAMES["O-ho"]: {"color": VIOLET, "marker": "D", "linestyle": "-"},
    RULE_NAMES["U"]: {"color": MUTED, "marker": "x", "linestyle": "--"},
}
STATISTIC_COLORS = {"top score": BLUE, "margin": ORANGE, "gap statistic": AQUA}
STATISTIC_MARKS = {"top score": "-", "margin": "--", "gap statistic": "-."}

Json = Mapping[str, Any]
Rows = list[dict[str, str]]


def _num(value: float) -> str:
    return f"{value:.6f}"


def drift_rows(heldout: Json) -> Rows:
    """Per scorer and size: the fixed threshold's observed FRR, its interval, the prediction.

    At the native size the prediction is the level the threshold was calibrated to.
    """
    rows = []
    for scorer, name in SCORER_NAMES.items():
        reading = heldout["scorers"][scorer]
        for size in SIZES:
            observed = reading["sizes"][PRIMARY][size]["frr/U"]
            predicted = LEVEL
            if size != "N0":
                cell = reading["f5"][PRIMARY]["sizes"][size]
                if abs(cell["observed"] - observed["point"]) > AGREEMENT:
                    raise ValueError(f"{scorer} {size}: two observed rates disagree")
                predicted = cell["predicted"]
            rows.append(
                {
                    "scorer": name,
                    "size": SIZE_NAMES[size],
                    "factor": str(FACTORS[size]),
                    "observed": _num(observed["point"]),
                    "observed_low": _num(observed["ci_low"]),
                    "observed_high": _num(observed["ci_high"]),
                    "predicted": _num(predicted),
                }
            )
    return rows


def cost_rows(heldout: Json) -> Rows:
    """Per scorer, size and series: the top-1 ceiling and each rule's strict answer rate."""
    rows = []
    for scorer, name in SCORER_NAMES.items():
        reading = heldout["scorers"][scorer]
        for size in SIZES:
            rates = {CEILING: reading["top1_ceiling"][size]["point"]}
            for rule in COST_RULES:
                rates[RULE_NAMES[rule]] = reading["sizes"][PRIMARY][size][f"strict/{rule}"][
                    "point"
                ]
            rows += [
                {
                    "scorer": name,
                    "size": SIZE_NAMES[size],
                    "factor": str(FACTORS[size]),
                    "series": series,
                    "rate": _num(rate),
                }
                for series, rate in rates.items()
            ]
    return rows


def tradeoff_rows(
    points: Sequence[Mapping[str, str]], ceilings: Mapping[tuple[str, str], float]
) -> Rows:
    """The curve points of ``posthoc_tradeoff/curves.csv`` beside the top-1 ceiling."""
    return [
        {
            "scorer": SCORER_NAMES[point["scorer"]],
            "size": SIZE_NAMES[point["size"]],
            "statistic": STATISTIC_NAMES[point["statistic"]],
            "target": point["target"],
            "frr": _num(float(point["frr"])),
            "strict": _num(float(point["strict"])),
            "ceiling": _num(ceilings[point["scorer"], point["size"]]),
        }
        for point in points
    ]


def data() -> dict[str, Rows]:
    """The data table of every figure, from the committed result files."""
    heldout = json.loads((RESULTS / "amend2_heldout/readings.json").read_text())
    with (RESULTS / "posthoc_tradeoff/curves.csv").open(newline="") as handle:
        points = list(csv.DictReader(handle))
    ceilings = {
        (scorer, size): heldout["scorers"][scorer]["top1_ceiling"][size]["point"]
        for scorer in SCORER_NAMES
        for size in TRADEOFF_SIZES
    }
    return {
        "drift": drift_rows(heldout),
        "cost": cost_rows(heldout),
        "tradeoff": tradeoff_rows(points, ceilings),
    }


def to_csv(rows: Sequence[Mapping[str, str]]) -> str:
    handle = io.StringIO()
    writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return handle.getvalue()


def _style(axis: Axes, title: str) -> None:
    axis.set_title(title, fontsize=10, color=INK, loc="left")
    axis.grid(True, color=GRID, linewidth=0.8)
    axis.set_axisbelow(True)
    for side in ("top", "right"):
        axis.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        axis.spines[side].set_color(MUTED)
    axis.tick_params(colors=MUTED, labelsize=8)


def _size_axis(axis: Axes) -> None:
    axis.set_xscale("log")
    axis.set_xticks(list(FACTORS.values()))
    axis.set_xticklabels(["native", "3x", "10x", "30x", "100x"])
    axis.minorticks_off()


def _of(rows: Sequence[Mapping[str, str]], **where: str) -> list[Mapping[str, str]]:
    return [row for row in rows if all(row[key] == value for key, value in where.items())]


def _floats(rows: Sequence[Mapping[str, str]], column: str) -> list[float]:
    return [float(row[column]) for row in rows]


def _legend(figure: Figure, axis: Axes, columns: int) -> None:
    handles, labels = axis.get_legend_handles_labels()
    figure.legend(
        handles, labels, loc="lower center", ncol=columns, frameon=False, fontsize=9,
        labelcolor=INK,
    )  # fmt: skip


def draw_drift(rows: Sequence[Mapping[str, str]]) -> Figure:
    """Four panels: observed and predicted FRR of the fixed threshold against memory size."""
    figure = Figure(figsize=(8.0, 6.2))
    axes = figure.subplots(2, 2, sharex=True, sharey=True)
    for axis, scorer in zip(axes.flat, SCORER_NAMES.values(), strict=True):
        found = _of(rows, scorer=scorer)
        factors = _floats(found, "factor")
        axis.fill_between(
            factors, _floats(found, "observed_low"), _floats(found, "observed_high"),
            color=BLUE, alpha=0.18, linewidth=0,
        )  # fmt: skip
        axis.plot(
            factors, _floats(found, "observed"), color=BLUE, marker="o", markersize=5,
            linewidth=2, label="observed (band: 95% interval)",
        )  # fmt: skip
        axis.plot(
            factors, _floats(found, "predicted"), color=ORANGE, marker="s", markersize=5,
            linewidth=2, linestyle="--", label="predicted before the run",
        )  # fmt: skip
        axis.axhline(LEVEL, color=MUTED, linewidth=1, linestyle=":", label="target rate 0.05")
        _style(axis, scorer)
        _size_axis(axis)
    figure.supxlabel("memory size (multiple of the native size)", fontsize=9, color=INK, y=0.075)
    figure.supylabel("false-retrieval rate of the fixed threshold", fontsize=9, color=INK)
    _legend(figure, axes.flat[0], 3)
    figure.tight_layout(rect=(0.01, 0.07, 1, 1))
    return figure


def draw_cost(rows: Sequence[Mapping[str, str]]) -> Figure:
    """Four panels: the top-1 ceiling and each rule's strict answer rate against memory size."""
    figure = Figure(figsize=(8.0, 6.6))
    axes = figure.subplots(2, 2, sharex=True, sharey=True)
    for axis, scorer in zip(axes.flat, SCORER_NAMES.values(), strict=True):
        for series, style in COST_STYLE.items():
            found = _of(rows, scorer=scorer, series=series)
            label = series
            if series == RULE_NAMES["U"]:
                label += " (does not hold the rate)"
            axis.plot(
                _floats(found, "factor"), _floats(found, "rate"), label=label, markersize=5,
                **{"linewidth": 2, **style},
            )  # fmt: skip
        _style(axis, scorer)
        _size_axis(axis)
    axes.flat[0].set_ylim(0, HEADROOM * max(_floats(rows, "rate")))
    figure.supxlabel("memory size (multiple of the native size)", fontsize=9, color=INK, y=0.105)
    figure.supylabel("strict answer rate (share of answerable cases)", fontsize=9, color=INK)
    _legend(figure, axes.flat[0], 3)
    figure.tight_layout(rect=(0.01, 0.1, 1, 1))
    return figure


def draw_tradeoff(rows: Sequence[Mapping[str, str]]) -> Figure:
    """Scorers by sizes: strict answer rate against FRR for the three statistics (post hoc)."""
    sizes = [SIZE_NAMES[size] for size in TRADEOFF_SIZES]
    figure = Figure(figsize=(8.4, 10.0))
    axes = figure.subplots(4, 3, sharex=True, sharey="row")
    for row, scorer in zip(axes, SCORER_NAMES.values(), strict=True):
        for axis, size in zip(row, sizes, strict=True):
            for statistic, color in STATISTIC_COLORS.items():
                found = _of(rows, scorer=scorer, size=size, statistic=statistic)
                axis.step(
                    _floats(found, "frr"), _floats(found, "strict"), where="post", color=color,
                    linewidth=2, linestyle=STATISTIC_MARKS[statistic],
                    label=f"threshold on the {statistic}",
                )  # fmt: skip
            ceiling = float(_of(rows, scorer=scorer, size=size)[0]["ceiling"])
            axis.axhline(ceiling, color=INK, linewidth=1.6, label=CEILING)
            axis.axvline(LEVEL, color=MUTED, linewidth=1, linestyle=":", label="rate 0.05")
            where = "native size" if size == "native" else size
            _style(axis, f"{scorer}, {where}")
            axis.set_xlim(0, 0.3)
        row[0].set_ylim(0, HEADROOM * max(_floats(_of(rows, scorer=scorer), "ceiling")))
    figure.supxlabel(
        "false-retrieval rate (post hoc; threshold set in-sample)", fontsize=9, color=INK, y=0.06
    )
    figure.supylabel("strict answer rate", fontsize=9, color=INK)
    _legend(figure, axes[0][0], 3)
    figure.tight_layout(rect=(0.01, 0.06, 1, 1))
    return figure


DRAW: Mapping[str, Callable[[Sequence[Mapping[str, str]]], Figure]] = {
    "drift": draw_drift,
    "cost": draw_cost,
    "tradeoff": draw_tradeoff,
}


def write_figure(name: str, rows: Sequence[Mapping[str, str]], folder: Path) -> None:
    """Write ``<name>.csv`` and ``<name>.svg``; the SVG's metadata names the CSV's SHA-256."""
    text = to_csv(rows)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.csv").write_text(text)
    described = f"data sha256 {hashlib.sha256(text.encode()).hexdigest()}"
    metadata = {"Date": None, "Creator": CREATOR, "Description": described}
    # Text stays text, and the element ids depend only on the name of the figure.
    with matplotlib.rc_context(
        {"svg.fonttype": "none", "font.family": "sans-serif", "svg.hashsalt": name}
    ):
        DRAW[name](rows).savefig(folder / f"{name}.svg", format="svg", metadata=metadata)


def main(folder: Path = FIGURES) -> int:
    for name, rows in data().items():
        write_figure(name, rows, folder)
    return 0


if __name__ == "__main__":
    sys.exit(main())
