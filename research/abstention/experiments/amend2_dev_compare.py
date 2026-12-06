"""Equality check of the gate rerun against the first development run (PROPOSAL.md 8.2.9).

    python -m research.abstention.experiments.amend2_dev_compare

The rerun of the gate review of 2026-12-06 stores more scores per calibration pair (8.2.3).
Every threshold at alpha 0.05 (the full fit's too) and every pooled gate rate must equal the
first run's, since their guards held; a difference there stops the work. Everything else the
two runs share is compared too. Expected to differ: each guard's first-guard count (renamed)
and ok flags, with the gate verdict that follows from them, and the F5 predictions at
``tau_1`` for alpha 0.10 of bge-small and MiniLM, which can only rise (8.2.3). Each guard use's
``t``, ``m`` and second-guard count, and the list of uses, must be equal, and the renamed
count must be 0 (it holds by construction). Any other difference also stops the work.
Development data only: both runs' committed outputs.
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from research.abstention.amendment2.rows import SCORE_COLUMNS
from research.abstention.experiments.common import REPO_ROOT, read_csv_gz, write_json

RESULTS = REPO_ROOT / "research" / "abstention" / "results"
FIRST, RERUN = RESULTS / "amend2_dev", RESULTS / "amend2_dev_rerun"
_SCORER = r"^scorers/[^/]+"
_GUARDS = _SCORER + r"/gate/(directions/\d+|full_fit)/guards"
GATE_CHECK_ALPHA = 0.05
FULL_FIT_TAU = re.compile(_SCORER + r"/gate/full_fit/taus/\d+/tau$")
MUST_EQUAL = tuple(
    re.compile(pattern)
    for pattern in (
        _SCORER + r"/frozen/(c|margin_deployed|o_dev|bound_inversion|p3_shift|own_haystack)"
        r"/0\.05(/[^/]+)?$",
        _SCORER + r"/frozen/(bound_inversion|p3_shift|own_haystack)/not_computed$",
        _SCORER + r"/gate/directions/\d+/sizes/[^/]+/tau$",
        _SCORER + r"/gate/pooled/[^/]+/[^/]+$",
        _SCORER + r"/development/0\.05/sizes/[^/]+/thresholds/[^/]+$",
    )
)
EXPECTED = tuple(
    re.compile(pattern)
    for pattern in (
        _GUARDS + r"/(ok|uses/\d+/(ok|rows_z21_above_t|rows_last_stored_above_t))$",
        _SCORER + r"/gate/(guards_ok|passed)$",
        r"^gate_passed$",
    )
)
RISING = re.compile(r"^scorers/(bge-small|minilm)/frozen/f5_prediction/0\.1/[^/]+$")  # 8.2.3
LAST_STORED = re.compile(_GUARDS + r"/uses/\d+/rows_last_stored_above_t$")
ADDED = tuple(
    re.compile(pattern)
    for pattern in (
        _SCORER + r"/stored_depth/[^/]+$",
        _GUARDS + r"/stored_depth$",
        _SCORER + r"/development/[^/]+/sizes/[^/]+/top1_no_abstention$",
    )
)
PAIR_KEYS = ("query_id", "haystack_id", *SCORE_COLUMNS, "items", "memory_sha")
ABSENT = "missing"

Reading = dict[str, Any]


def _flatten(node: object, prefix: str = "") -> dict[str, object]:
    """Every leaf of a JSON value by its path (``a/b/0/c``)."""
    if isinstance(node, Mapping):
        items: Sequence[tuple[object, object]] = list(node.items())
    elif isinstance(node, list):
        items = list(enumerate(node))
    else:
        return {prefix: node}
    leaves: dict[str, object] = {}
    for key, value in items:
        leaves |= _flatten(value, f"{prefix}/{key}" if prefix else str(key))
    return leaves


def _matches(path: str, patterns: Sequence[re.Pattern[str]]) -> bool:
    return any(pattern.search(path) for pattern in patterns)


def must_equal_paths(first: Mapping[str, Any]) -> list[str]:
    """The first run's values that the rerun must reproduce exactly (8.2.9, Rerun).

    The full fit's thresholds are listed with their alpha beside them: those at 0.05 count.
    """
    leaves = _flatten(first)
    full_fit = {
        path
        for path in leaves
        if FULL_FIT_TAU.search(path)
        and leaves.get(path.rsplit("/", 1)[0] + "/alpha") == GATE_CHECK_ALPHA
    }
    return sorted({p for p in leaves if _matches(p, MUST_EQUAL)} | full_fit)


def _entry(path: str, first: dict[str, object], rerun: dict[str, object]) -> Reading:
    return {"path": path, "first": first.get(path, ABSENT), "rerun": rerun.get(path, ABSENT)}


def _rose(path: str, old: dict[str, object], new: dict[str, object]) -> bool:
    before, after = old.get(path), new.get(path)
    return isinstance(before, float) and isinstance(after, float) and after > before


def _expected(path: str, old: dict[str, object], new: dict[str, object]) -> bool:
    """A difference 8.2.9 expects: a rise of F5 at 0.10, or a guard reading it names."""
    if RISING.search(path):
        return _rose(path, old, new)
    if LAST_STORED.search(path) and new.get(path) != 0:
        return False
    return _matches(path, EXPECTED)


def compare_readings(first: Mapping[str, Any], rerun: Mapping[str, Any]) -> Reading:
    """Classify every differing leaf of the two ``readings.json`` (8.2.9, Rerun, step 3)."""
    old, new = _flatten(first), _flatten(rerun)
    must = must_equal_paths(first)
    must_differences = [_entry(p, old, new) for p in must if old[p] != new.get(p, ABSENT)]
    expected, other, added = [], [], []
    for path in sorted(set(old) | set(new)):
        if path in must or (path in old and path in new and old[path] == new[path]):
            continue
        if _expected(path, old, new):
            expected.append(_entry(path, old, new))
        elif path not in old and _matches(path, ADDED):
            added.append(path)
        else:
            other.append(_entry(path, old, new))
    return {
        "must_equal": {"compared": len(must), "differences": must_differences},
        "expected_differences": expected,
        "other_differences": other,
        "added": added,
        "stop": bool(must_differences or other),
    }


def _differing_rows(
    first: Sequence[Mapping[str, str]], rerun: Sequence[Mapping[str, str]], keys: Sequence[str]
) -> int:
    if len(first) != len(rerun):
        return max(len(first), len(rerun))
    return sum(any(a.get(k) != b.get(k) for k in keys) for a, b in zip(first, rerun, strict=True))


def _compare_file(first: Path, rerun: Path, name: str, keys: Sequence[str] | None) -> Reading:
    old, new = read_csv_gz(first / name), read_csv_gz(rerun / name)
    columns = list(keys) if keys is not None else list(old[0]) if old else []
    return {"file": name, "rows": len(old), "differing_rows": _differing_rows(old, new, columns)}


def compare_files(first: Path, rerun: Path, scorers: Sequence[str]) -> Reading:
    """The memory list, every memory row, and ranks 1 to 21 of every calibration pair."""
    plan: list[tuple[str, Sequence[str] | None]] = [("memories.csv.gz", None)]
    for name in scorers:
        plan += [(f"rows_{name}.csv.gz", None), (f"calibration_pairs_{name}.csv.gz", PAIR_KEYS)]
    results = [_compare_file(first, rerun, name, keys) for name, keys in plan]
    return {
        "compared": len(results),
        "differences": [r for r in results if r["differing_rows"]],
        "files": results,
    }


def _readings(folder: Path) -> Reading:
    path = folder / "readings.json"
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing: both runs must be complete")
    loaded: Reading = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def compare_runs(first: Path, rerun: Path) -> Reading:
    """Readings and shared files of the two runs; ``stop`` if anything must stop the work."""
    old, new = _readings(first), _readings(rerun)
    readings = compare_readings(old, new)
    files = compare_files(first, rerun, sorted(old["scorers"]))
    return {
        "first": str(first.relative_to(REPO_ROOT))
        if first.is_relative_to(REPO_ROOT)
        else str(first),
        "rerun": str(rerun.relative_to(REPO_ROOT))
        if rerun.is_relative_to(REPO_ROOT)
        else str(rerun),
        **readings,
        "files": {k: v for k, v in files.items() if k != "files"},
        "file_list": files["files"],
        "stop": bool(readings["stop"] or files["differences"]),
    }


def _table(entries: Sequence[Mapping[str, object]]) -> list[str]:
    if not entries:
        return ["None.", ""]
    rows = [f"| {e['path']} | {e['first']} | {e['rerun']} |" for e in entries]
    return ["| Path | First run | Rerun |", "|---|---|---|", *rows, ""]


def render(result: Mapping[str, Any]) -> str:
    """``COMPARE.md``: the outcome, then every difference by kind."""
    verdict = (
        "**Equality check failed: the work stops.**"
        if result["stop"]
        else ("**Equality check passed.**")
    )
    must = result["must_equal"]
    files = result["file_list"]
    lines = [
        "# Gate rerun: equality check (PROPOSAL.md 8.2.9, Rerun)",
        "",
        f"First run `{result['first']}`; rerun `{result['rerun']}`. Development data only.",
        "",
        verdict,
        "",
        f"## Must be equal: {must['compared']} values compared, {len(must['differences'])} differ",
        "",
        *_table(must["differences"]),
        f"## Other differences (stop): {len(result['other_differences'])}",
        "",
        *_table(result["other_differences"]),
        f"## Expected differences: {len(result['expected_differences'])}",
        "",
        *_table(result["expected_differences"]),
        f"## Added in the rerun: {len(result['added'])} values",
        "",
        *[f"- {path}" for path in result["added"]],
        "",
        f"## Files: {len(files)} compared, {len(result['files']['differences'])} differ",
        "",
        "| File | Rows | Differing rows |",
        "|---|---|---|",
        *[f"| {f['file']} | {f['rows']} | {f['differing_rows']} |" for f in files],
    ]
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Gate rerun equality check (8.2.9)")
    parser.add_argument("--first", type=Path, default=FIRST)
    parser.add_argument("--rerun", type=Path, default=RERUN)
    args = parser.parse_args(argv)
    result = compare_runs(args.first.resolve(), args.rerun.resolve())
    write_json(args.rerun / "compare.json", result)
    (args.rerun / "COMPARE.md").write_text(render(result), encoding="utf-8")
    if result["stop"]:
        raise SystemExit("equality check failed: see COMPARE.md")


if __name__ == "__main__":
    main()
