"""Tables of ``docs/research/PAPER.md``, generated from committed result files only.

Written after the held-out outputs of Amendment 2 existed; not part of the frozen code. Each
table is a function of JSON or CSV files under ``research/abstention/results/`` and the
frozen config. ``python -m research.posthoc.paper_tables`` writes every table to
``docs/research/paper/tables.md`` and into the table blocks of ``PAPER.md``;
``research/posthoc/paper_check.py`` checks that ``PAPER.md`` holds the same tables. No
dataset, no text, no score is computed here.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from research.abstention.experiments.common import REPO_ROOT, read_csv_gz
from research.posthoc.names import RULE_NAMES, SCORER_NAMES, SIZE_NAMES, STATISTIC_NAMES

RESULTS = REPO_ROOT / "research/abstention/results"
OUT = REPO_ROOT / "docs/research/paper/tables.md"
PAPER = REPO_ROOT / "docs/research/PAPER.md"
EMBEDDED = re.compile(r"<!-- table:(?P<name>[\w-]+) -->\n.*?<!-- /table:(?P=name) -->", re.S)
SCORERS = ("bge-small", "minilm", "e5-base", "bm25")
SIZES = ("N0", "3x", "10x", "30x", "100x")
GROWN = ("3x", "10x", "30x", "100x")
FACTOR = {"3x": "3", "10x": "10", "30x": "30", "100x": "100"}
PRIMARY = "0.05"
COMPARISONS = ("margin/10x", "margin/100x", "gap/10x", "gap/100x")
NAMED_SIZES = tuple(SIZE_NAMES[size] for size in SIZES)
TRADEOFF_SIZES = ("N0", "10x", "100x")
TRADEOFF_LEVELS = ("0.01", "0.05", "0.1", "0.2")
CORRECTED = RULE_NAMES["C"]
FIXED = RULE_NAMES["U"]
RECALIBRATED = RULE_NAMES["O-dev"]
FIXED_MARGIN = RULE_NAMES["margin_deployed"]

Json = Mapping[str, Any]


def load(relative: str) -> Any:
    """A committed JSON result file, by its path under ``research/abstention/results``."""
    return json.loads((RESULTS / relative).read_text())


def num(value: float, digits: int = 3) -> str:
    return f"{value:.{digits}f}"


def span(low: float, high: float, digits: int = 3) -> str:
    return f"[{num(low, digits)}, {num(high, digits)}]"


def with_span(reading: Json, digits: int = 3) -> str:
    return f"{num(reading['point'], digits)} {span(reading['ci_low'], reading['ci_high'], digits)}"


def signed_span(reading: Json) -> str:
    return f"{reading['point']:+.3f} [{reading['ci_low']:+.3f}, {reading['ci_high']:+.3f}]"


def table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return "\n".join(lines + ["| " + " | ".join(row) + " |" for row in rows])


def pilot() -> str:
    """Step 2 pilot (development): the gap test's FRR on I-a (``step2/rates.csv.gz``)."""
    rates = read_csv_gz(RESULTS / "step2/rates.csv.gz")
    rows = [
        (
            SIZE_NAMES[r["size"]], r["alpha"], f"{r['fires']} of {r['trials']}",
            num(float(r["rate"])),
            span(float(r["ci_low"]), float(r["ci_high"])),
            num(float(r["rate"]) / float(r["alpha"]), 2),
        )
        for r in rates
        if r["category"] == "I-a" and r["alpha"] in ("0.05", "0.1")
    ]  # fmt: skip
    return table(("size", "level", "fires", "FRR", "95% interval", "FRR / level"), rows)


def gap_test(heldout: Json, f4: Json) -> str:
    """The deployed gap test on held-out I-a: FRR by size, F4's smallest p and the slope."""
    above = {
        scorer: max(
            c["resamples_above_alpha"]
            for c in (*f4["cells"], *f4["bm25_beside"])
            if c["scorer"] == scorer
        )
        for scorer in SCORERS
    }
    rows = []
    for scorer in SCORERS:
        reading = heldout["scorers"][scorer]["f4"]
        for alpha in ("0.05", "0.1"):
            points = reading["point_frr"][alpha]
            cells = [p for cell, p in reading["cells"].items() if cell.endswith(f"/{alpha}")]
            rows.append(
                (
                    SCORER_NAMES[scorer], alpha,
                    *(num(points[size]["point"]) for size in SIZES),
                    span(points["100x"]["ci_low"], points["100x"]["ci_high"]),
                    num(min(cells), 4), with_span(reading["slope"][alpha], 2),
                )
            )  # fmt: skip
    header = (
        "scorer", "level", *NAMED_SIZES, "95% interval at 100x",
        "smallest p-value of the validity check", "slope [95%]",
    )  # fmt: skip
    note = "\n\nLargest count of resamples with FRR above the level in any cell (post hoc "
    note += "recheck): "
    note += "; ".join(f"{SCORER_NAMES[s]} {above[s]} of 10,000" for s in SCORERS) + "."
    largest = {
        alpha: max(c["max_frr_star"] for c in f4["cells"] if c["alpha"] == alpha)
        for alpha in ("0.05", "0.1")
    }
    note += " Largest resampled FRR over the 18 dense cells (post hoc recheck): "
    note += "; ".join(f"{num(value, 4)} at level {alpha}" for alpha, value in largest.items())
    note += "."
    return table(header, rows) + note


def drift(heldout: Json) -> str:
    """U (the uncorrected threshold) on held-out I-a against the growth law (F5), alpha 0.05."""
    rows = []
    for scorer in SCORERS:
        reading = heldout["scorers"][scorer]
        n0 = reading["u_transfer_n0"]
        name = SCORER_NAMES[scorer]
        rows.append((name, SIZE_NAMES["N0"], num(n0["frr"]), "0.050 (by calibration)", "", ""))
        for size in GROWN:
            cell = reading["f5"][PRIMARY]["sizes"][size]
            band = span(*cell["band"])
            side = f"; {cell['side']}" if cell.get("side") else ""
            rows.append(
                (
                    name, size, num(cell["observed"]), num(cell["predicted"]),
                    num(cell["own_haystack"]), band + side,
                )
            )  # fmt: skip
    header = (
        "scorer", "size", f"observed FRR of the {FIXED}", "predicted",
        "formula first proposed", "95% band of observed minus predicted",
    )  # fmt: skip
    return table(header, rows)


def corrected(heldout: Json) -> str:
    """C on held-out I-a at alpha 0.05: FRR with both intervals, and the component label."""
    rows = []
    for scorer in SCORERS:
        reading = heldout["scorers"][scorer]
        component = reading.get("frr_component", {}).get(PRIMARY, {}).get("component", "no label")
        for size in GROWN:
            cell = reading["sizes"][PRIMARY][size]
            procedure = reading["procedure_interval"][PRIMARY]["C"][size]
            fires = round(cell["null_fires/C"]["point"])
            rows.append(
                (
                    SCORER_NAMES[scorer], size,
                    f"{fires} of {round(cell['null_rows']['point'])}",
                    num(cell["frr/C"]["point"], 4),
                    span(cell["frr/C"]["ci_low"], cell["frr/C"]["ci_high"]),
                    span(procedure["ci_low"], procedure["ci_high"]),
                    component if size in ("10x", "100x") else "",
                )
            )  # fmt: skip
    header = (
        "scorer", "size", "fires", f"FRR of the {CORRECTED}",
        "95% interval, frozen threshold", "95% interval, whole procedure",
        "rate in the band at 10x and 100x",
    )  # fmt: skip
    return table(header, rows)


def corrected_secondary(heldout: Json) -> str:
    """C at the secondary level alpha 0.10 (band [0.05, 0.15]; enters no label)."""
    rows = [
        (
            SCORER_NAMES[scorer],
            *(
                num(heldout["scorers"][scorer]["sizes"]["0.1"][size]["frr/C"]["point"], 4)
                for size in GROWN
            ),
        )
        for scorer in SCORERS
    ]
    return table(("scorer", *GROWN), rows)


def _comparison(key: str) -> str:
    rule, size = key.split("/")
    return f"{RULE_NAMES[f'{rule}_matched']}, {size}"


def claim_b(heldout: Json) -> str:
    """The 16 answer-rate comparisons, strict/C minus strict/matched, alpha 0.05."""
    rows = []
    for scorer in SCORERS:
        reading = heldout["scorers"][scorer]
        labelled = reading["role"] != "scope"
        for key in COMPARISONS:
            cell = reading["comparisons"][key]
            passes = "passes" if cell.get("passes") else "does not pass"
            rows.append(
                (
                    SCORER_NAMES[scorer], _comparison(key), f"{cell['point']:+.3f}",
                    span(cell["ci_low"], cell["ci_high"]),
                    num(cell["p_one_sided"], 4), num(heldout["holm"][f"{scorer}/{key}"], 4),
                    passes if labelled else "no label",
                )
            )  # fmt: skip
    header = (
        "scorer", "compared with", "difference", "95% interval", "one-sided p", "Holm p",
        "reading",
    )  # fmt: skip
    return table(header, rows)


def cost(heldout: Json) -> str:
    """Strict answer rates on III beside the top-1 ceiling, every scorer and size, alpha 0.05."""
    rows = []
    for scorer in SCORERS:
        reading = heldout["scorers"][scorer]
        for size in SIZES:
            cell = reading["sizes"][PRIMARY][size]
            ceiling = reading["top1_ceiling"][size]
            strict = cell["strict/C"]["point"]
            rows.append(
                (
                    SCORER_NAMES[scorer], SIZE_NAMES[size], with_span(ceiling), num(strict),
                    num(strict / ceiling["point"], 2),
                    num(cell["strict/margin_deployed"]["point"]),
                    num(cell["strict/gap_deployed"]["point"]),
                    num(cell["strict/O-ho"]["point"]),
                    f"{num(cell['strict/U']['point'])} ({num(cell['frr/U']['point'])})",
                )
            )  # fmt: skip
    header = (
        "scorer", "size", "top-1 ceiling [95%]", CORRECTED, "share of the ceiling",
        FIXED_MARGIN, RULE_NAMES["gap_deployed"], RULE_NAMES["O-ho"], f"{FIXED} (its FRR)",
    )  # fmt: skip
    return table(header, rows)


def deployed(heldout: Json) -> str:
    """FRR of the two rules deployed unchanged at every size: the margin and the gap test."""
    rows = []
    for scorer in SCORERS:
        sizes = heldout["scorers"][scorer]["sizes"][PRIMARY]
        for rule in ("margin_deployed", "gap_deployed"):
            rows.append(
                (
                    SCORER_NAMES[scorer], RULE_NAMES[rule],
                    *(num(sizes[size][f"frr/{rule}"]["point"]) for size in SIZES),
                )
            )  # fmt: skip
    return table(("scorer", "rule", *NAMED_SIZES), rows)


def category_two(heldout: Json) -> str:
    """Fire rate on the 19 held-out II-a memories (related content stored, answer not)."""
    rows = []
    for scorer in SCORERS:
        sizes = heldout["scorers"][scorer]["sizes"][PRIMARY]
        for rule in ("C", "margin_deployed", "gap_deployed"):
            rows.append(
                (
                    SCORER_NAMES[scorer], RULE_NAMES[rule],
                    *(num(sizes[size][f"abstention/{rule}"]["point"], 2) for size in SIZES),
                )
            )  # fmt: skip
    return table(("scorer", "rule", *NAMED_SIZES), rows)


def predictions(heldout: Json) -> str:
    """The answer-rate predictions of PROPOSAL 8.2.5 beside the held-out readings (bge-small)."""
    names = {
        "C (stand-in)": "C", "Margin, matched": "margin_matched", "Gap, matched": "gap_matched",
    }  # fmt: skip
    sizes = heldout["scorers"]["bge-small"]["sizes"][PRIMARY]
    rows = []
    for quoted in heldout["quoted_predictions"]:
        if quoted["rule"] not in names or "answer rate" not in quoted["reading"]:
            continue
        kind = quoted["reading"].split()[0]
        cell = sizes[quoted["size"]][f"{kind}/{names[quoted['rule']]}"]
        rule = RULE_NAMES[names[quoted["rule"]]]
        stand_in = " (stand-in)" if "stand-in" in quoted["rule"] else ""
        rows.append((rule + stand_in, kind, quoted["size"], quoted["text"], with_span(cell)))
    return table(("rule", "rate", "size", "predicted (development)", "held-out"), rows)


def f6(found: Json) -> str:
    """Post hoc F6: meta-recognition beside the gap test on the held-out rows, alpha 0.05."""
    rows = []
    for scorer in SCORERS:
        for size in SIZES:
            cell = found["scorers"][scorer]["sizes"][PRIMARY][size]
            difference = cell["difference/plain/meta_matched-gap"]
            rows.append(
                (
                    SCORER_NAMES[scorer],
                    SIZE_NAMES[size],
                    num(cell["frr/meta"]["point"]),
                    num(cell["paper_delta"]["frr"]),
                    num(cell["frr/gap"]["point"]),
                    num(cell["plain/meta_matched"]["point"]),
                    num(cell["plain/gap"]["point"]),
                    signed_span(difference),
                )
            )
    header = (
        "scorer",
        "size",
        "FRR, meta at delta 0.95",
        "FRR, meta at delta 1 - 1e-8",
        "FRR, gap test",
        "answer rate, meta matched to the gap test's FRR",
        "answer rate, gap test",
        "difference [95%]",
    )
    return table(header, rows)


def sentence(heldout: Json) -> str:
    """The readings behind the sentence of PROPOSAL 8.2.5 (dense scorers; no decision)."""
    rows = []
    for scorer in SCORERS:
        found = heldout["scorers"][scorer].get("sentence")
        if found is None:
            continue
        for size in ("10x", "100x"):
            cell = found["sizes"][size]
            rate = cell["margin_frr"]
            rows.append(
                (
                    SCORER_NAMES[scorer], size,
                    f"{num(rate['frr'], 4)} ({rate['fires']} of {rate['rows']})",
                    "yes" if rate["in_band"] else "no",
                    signed_span(cell["delta_margin"]), signed_span(cell["deployed_minus_c"]),
                    cell["direction"], "yes" if found["applies"] else "no",
                )
            )  # fmt: skip
    header = (
        "scorer", "size", f"FRR of the {FIXED_MARGIN}", "in [0.025, 0.075]",
        f"{CORRECTED} minus matched margin [95%]",
        f"{FIXED_MARGIN} minus {CORRECTED} [95%]", "direction", "sentence applies",
    )  # fmt: skip
    return table(header, rows)


def hub(heldout: Json) -> str:
    """Hub diagnostic (8.2.7): the most frequent top item among C's false fires at 100x."""
    rows = []
    for scorer in SCORERS:
        reading = heldout["scorers"][scorer]
        found = reading["hub"]
        without = reading["without_hub"]
        rerun = ""
        if without:
            cell = without["sizes"][PRIMARY]["100x"]
            fires, kept = round(cell["null_fires/C"]["point"]), round(cell["null_rows"]["point"])
            rerun = f"{num(cell['frr/C']['point'], 4)} ({fires} of {kept})"
        rows.append(
            (
                SCORER_NAMES[scorer], str(found["false_fires"]), str(found["hub_count"]),
                num(found["share"]), str(len(found["tied"])), num(found["tied_share"]),
                "yes" if found["above_limit"] else "no", rerun,
            )
        )  # fmt: skip
    header = (
        "scorer", f"false fires of the {CORRECTED} at 100x", "on the most frequent top item",
        "share", "items tied for most frequent", "their combined share", "above 0.10",
        "FRR at 100x without that item's false fires",
    )  # fmt: skip
    return table(header, rows)


def transfer(heldout: Json) -> str:
    """C beside the transfer reference O-dev and the growth law refitted on held-out pairs."""
    rows = []
    for scorer in SCORERS:
        reading = heldout["scorers"][scorer]
        law = reading["discussion"]["growth_law_on_pairs"][PRIMARY]["c"]
        for size in GROWN:
            cell = reading["sizes"][PRIMARY][size]
            rows.append(
                (
                    SCORER_NAMES[scorer], size, num(cell["frr/C"]["point"], 4),
                    num(cell["frr/O-dev"]["point"], 4), num(law[FACTOR[size]], 4),
                    num(cell["strict/C"]["point"]), num(cell["strict/O-dev"]["point"]),
                )
            )  # fmt: skip
    header = (
        "scorer", "size", f"FRR, {CORRECTED}", f"FRR, {RECALIBRATED}",
        "prediction refitted on the held-out pairs, at the same threshold",
        f"strict answer rate, {CORRECTED}", f"strict answer rate, {RECALIBRATED}",
    )  # fmt: skip
    return table(header, rows)


def tradeoff(found: Json) -> str:
    """Post hoc trade-off: the share of the top-1 ceiling kept at four levels, in-sample."""
    rows = []
    for scorer in SCORERS:
        for size in TRADEOFF_SIZES:
            for statistic, name in STATISTIC_NAMES.items():
                cells = found["scorers"][scorer]["sizes"][size][statistic]
                rows.append(
                    (
                        SCORER_NAMES[scorer], SIZE_NAMES[size], name,
                        num(cells[PRIMARY]["ceiling"]["point"]),
                        *(with_span(cells[level]["share"], 2) for level in TRADEOFF_LEVELS),
                    )
                )  # fmt: skip
    header = (
        "scorer", "size", "threshold on the", "top-1 ceiling",
        *(f"share at FRR {level} [95%]" for level in ("0.01", "0.05", "0.10", "0.20")),
    )  # fmt: skip
    return table(header, rows)


def sizes() -> str:
    """Items per held-out Category I-a memory at each size (``memories.csv.gz``)."""
    memories = read_csv_gz(RESULTS / "amend2_heldout/memories.csv.gz")
    rows = []
    for size in SIZES:
        items = sorted(
            int(m["items"]) for m in memories if m["category"] == "I-a" and m["size"] == size
        )
        middle = items[len(items) // 2]  # 1,505 memories per size: the middle one is the median
        counts = (f"{len(items):,}", f"{items[0]:,}", f"{middle:,}", f"{items[-1]:,}")
        rows.append((SIZE_NAMES[size], *counts))
    return table(("size", "memories", "fewest items", "median", "most items"), rows)


def gate() -> str:
    """The development gate, first run and rerun: pooled cross-fit FRR of C and the guards."""
    rows = []
    for run, name in (("amend2_dev", "first run"), ("amend2_dev_rerun", "rerun")):
        readings = load(f"{run}/readings.json")
        for scorer in SCORERS:
            found = readings["scorers"][scorer]["gate"]
            pooled = found["pooled"]
            rows.append(
                (
                    name, SCORER_NAMES[scorer], num(pooled["10x"]["frr"]),
                    num(pooled["100x"]["frr"]),
                    "hold" if found["guards_ok"] else "fail",
                    "passed" if found["passed"] else "not passed",
                )
            )  # fmt: skip
    header = (
        "run", "scorer", "pooled FRR at 10x", "pooled FRR at 100x", "storage guards",
        "development check",
    )  # fmt: skip
    return table(header, rows)


def thresholds() -> str:
    """The frozen thresholds of C (``tau_m``) and the deployed margin, alpha 0.05."""
    config = json.loads(
        (REPO_ROOT / "research/abstention/config/amendment2_frozen.json").read_text()
    )
    rows = []
    for scorer in SCORERS:
        frozen = config["scorers"][scorer]["frozen"]
        digits = 2 if scorer == "bm25" else 4
        rows.append(
            (
                SCORER_NAMES[scorer],
                *(num(frozen["c"][PRIMARY][m], digits) for m in ("1", "3", "10", "30", "100")),
                num(frozen["margin_deployed"][PRIMARY], digits),
            )
        )
    header = (
        "scorer", f"{FIXED} (native size)", "corrected for 3x", "for 10x", "for 30x",
        "for 100x", FIXED_MARGIN,
    )  # fmt: skip
    return table(header, rows)


def tables() -> dict[str, str]:
    """Every table of the paper, by name."""
    heldout = load("amend2_heldout/readings.json")
    f4 = load("posthoc_f4/f4_check.json")
    builders: dict[str, Callable[[], str]] = {
        "sizes": sizes,
        "pilot": pilot,
        "gap-test": lambda: gap_test(heldout, f4),
        "drift": lambda: drift(heldout),
        "thresholds": thresholds,
        "gate": gate,
        "corrected": lambda: corrected(heldout),
        "corrected-secondary": lambda: corrected_secondary(heldout),
        "claim-b": lambda: claim_b(heldout),
        "cost": lambda: cost(heldout),
        "deployed": lambda: deployed(heldout),
        "category-two": lambda: category_two(heldout),
        "predictions": lambda: predictions(heldout),
        "sentence": lambda: sentence(heldout),
        "transfer": lambda: transfer(heldout),
        "hub": lambda: hub(heldout),
        "f6": lambda: f6(load("posthoc_f6/readings.json")),
        "tradeoff": lambda: tradeoff(load("posthoc_tradeoff/readings.json")),
    }
    return {name: build() for name, build in builders.items()}


def render(found: Mapping[str, str]) -> str:
    blocks = [
        f"<!-- table:{name} -->\n{body}\n<!-- /table:{name} -->" for name, body in found.items()
    ]
    head = (
        "# Tables of PAPER.md\n\nGenerated by `research/posthoc/paper_tables.py` from committed "
        "result files. Do not edit by hand.\n"
    )
    return head + "\n" + "\n\n".join(blocks) + "\n"


def refresh(text: str, found: Mapping[str, str]) -> str:
    """``text`` with the body of every embedded table block replaced by its generated table."""

    def block(match: re.Match[str]) -> str:
        name = match["name"]
        return f"<!-- table:{name} -->\n{found[name]}\n<!-- /table:{name} -->"

    return EMBEDDED.sub(block, text)


def main(out: Path = OUT, paper: Path = PAPER) -> int:
    found = tables()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(found))
    if paper.exists():
        paper.write_text(refresh(paper.read_text(), found))
    return 0


if __name__ == "__main__":
    sys.exit(main())
