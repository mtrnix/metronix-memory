"""Tests for the gate rerun's equality check (``docs/research/PROPOSAL.md`` 8.2.9, Rerun)."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

from research.abstention.experiments import amend2_dev_compare as compare
from research.abstention.experiments.common import read_csv_gz, write_csv_gz, write_json

SIZES = ("10x", "100x")


def _guards(key: str, count: int) -> dict[str, Any]:
    use = {"t": 0.7, "m": 3, key: count, "rows_d_not_below_other_items": 0, "ok": count == 0}
    return {"ok": count == 0, "uses": [use, {**use, "t": 0.72, "m": 10}]}


def _scorer(guard_key: str = "rows_z21_above_t", failing: int = 1) -> dict[str, Any]:
    """The shape of one scorer's reading, with a few values of each kind."""
    by_m = {"1": 0.70, "3": 0.72, "10": 0.74, "30": 0.76, "100": 0.78}
    side = {"0.05": {"3": 0.71, "10": 0.73}, "0.1": {"3": 0.69, "10": 0.70}}
    direction = {
        "fit_fold": 0,
        "sizes": {s: {"tau": 0.74 + i, "rows": 500, "fires": 20, "frr": 0.04}
                  for i, s in enumerate(SIZES)},
        "guards": _guards(guard_key, 0),
    }  # fmt: skip
    return {
        "frozen": {
            "c": {"0.05": by_m, "0.1": {k: v - 0.02 for k, v in by_m.items()}},
            "margin_deployed": {"0.05": 0.05, "0.1": 0.04},
            "o_dev": {"0.05": {"N0": 0.70, "10x": 0.75}, "0.1": {"N0": 0.68, "10x": 0.73}},
            "bound_inversion": side,
            "p3_shift": {"not_computed": "P3-shift needs a positive tail scale"},
            "own_haystack": side,
            "f5_prediction": {"0.05": {"3": 0.12}, "0.1": {"3": 0.25}},
        },
        "gate": {
            "directions": [direction],
            "pooled": {s: {"rows": 1000, "fires": 40, "frr": 0.04, "in_band": True}
                       for s in SIZES},
            "full_fit": {
                "guards": _guards(guard_key, failing),
                "taus": [
                    {"alpha": 0.05, "m": 10, "tau": 0.74},
                    {"alpha": 0.1, "m": 10, "tau": 0.72},
                ],
            },
            "guards_ok": failing == 0,
            "frr_in_band": True,
            "passed": failing == 0,
        },
        "development": {
            a: {"sizes": {s: {"thresholds": {"margin_matched": 0.1, "gap_matched": 2.0},
                              "strict": {"C": 0.12}} for s in SIZES}}
            for a in ("0.05", "0.1")
        },
    }  # fmt: skip


def _first() -> dict[str, Any]:
    return {"gate_passed": False, "scorers": {"bge-small": _scorer(), "e5-base": _scorer()}}


def _rerun() -> dict[str, Any]:
    rerun = {"gate_passed": True, "scorers": {}}
    for name in ("bge-small", "e5-base"):
        scorer = _scorer("rows_last_stored_above_t", 0)
        scorer["stored_depth"] = {"t_low": 0.67, "k": 28}
        for development in scorer["development"].values():
            for cell in development["sizes"].values():
                cell["top1_no_abstention"] = 0.4
        gate = scorer["gate"]
        for guards in (gate["full_fit"]["guards"], *(d["guards"] for d in gate["directions"])):
            guards["stored_depth"] = 28
        rerun["scorers"][name] = scorer
    rerun["scorers"]["bge-small"]["frozen"]["f5_prediction"]["0.1"]["3"] = 0.27
    return rerun


def test_the_values_the_rerun_must_reproduce_are_every_alpha_005_threshold_and_gate_rate() -> None:
    paths = compare.must_equal_paths(_first())

    bge = [p for p in paths if p.startswith("scorers/bge-small/")]
    assert "scorers/bge-small/frozen/c/0.05/10" in bge
    assert "scorers/bge-small/frozen/margin_deployed/0.05" in bge
    assert "scorers/bge-small/frozen/o_dev/0.05/10x" in bge
    assert "scorers/bge-small/frozen/bound_inversion/0.05/3" in bge
    assert "scorers/bge-small/frozen/p3_shift/not_computed" in bge
    assert "scorers/bge-small/gate/directions/0/sizes/100x/tau" in bge
    assert "scorers/bge-small/gate/pooled/10x/frr" in bge
    assert "scorers/bge-small/gate/pooled/10x/fires" in bge
    assert "scorers/bge-small/development/0.05/sizes/10x/thresholds/gap_matched" in bge
    assert not any("/0.1/" in p or p.endswith("/0.1") for p in bge)
    assert "scorers/bge-small/frozen/f5_prediction/0.05/3" not in bge
    assert "scorers/bge-small/gate/full_fit/taus/0/tau" in bge
    assert "scorers/bge-small/gate/full_fit/taus/1/tau" not in bge


def test_a_changed_full_fit_threshold_at_alpha_005_stops_the_work() -> None:
    rerun = _rerun()
    rerun["scorers"]["bge-small"]["gate"]["full_fit"]["taus"][0]["tau"] = 0.75

    result = compare.compare_readings(_first(), rerun)

    assert [d["path"] for d in result["must_equal"]["differences"]] == [
        "scorers/bge-small/gate/full_fit/taus/0/tau"
    ]
    assert result["stop"] is True


def test_the_expected_rerun_passes_and_lists_the_expected_differences() -> None:
    result = compare.compare_readings(_first(), _rerun())

    assert result["must_equal"]["differences"] == []
    assert result["must_equal"]["compared"] == 2 * len(
        [p for p in compare.must_equal_paths(_first()) if "bge-small" in p]
    )
    assert result["other_differences"] == []
    expected = {d["path"] for d in result["expected_differences"]}
    assert "scorers/bge-small/frozen/f5_prediction/0.1/3" in expected
    assert "scorers/bge-small/gate/full_fit/guards/uses/0/rows_z21_above_t" in expected
    assert "gate_passed" in expected
    assert "scorers/e5-base/gate/passed" in expected
    added = set(result["added"])
    assert "scorers/bge-small/stored_depth/k" in added
    assert "scorers/e5-base/development/0.05/sizes/10x/top1_no_abstention" in added
    assert "scorers/e5-base/development/0.1/sizes/100x/top1_no_abstention" in added
    assert "scorers/e5-base/gate/full_fit/guards/stored_depth" in added
    assert "scorers/e5-base/gate/directions/0/guards/stored_depth" in added
    assert result["stop"] is False


def test_a_changed_alpha_005_threshold_stops_the_work() -> None:
    rerun = _rerun()
    rerun["scorers"]["e5-base"]["frozen"]["c"]["0.05"]["10"] = 0.7400000000000001

    result = compare.compare_readings(_first(), rerun)

    assert result["must_equal"]["differences"] == [
        {"path": "scorers/e5-base/frozen/c/0.05/10", "first": 0.74, "rerun": 0.7400000000000001}
    ]
    assert result["stop"] is True


def test_a_changed_pooled_gate_rate_stops_the_work() -> None:
    rerun = _rerun()
    rerun["scorers"]["bge-small"]["gate"]["pooled"]["100x"]["fires"] = 41

    assert compare.compare_readings(_first(), rerun)["stop"] is True


def test_an_unexpected_difference_elsewhere_stops_the_work() -> None:
    rerun = _rerun()
    rerun["scorers"]["e5-base"]["frozen"]["f5_prediction"]["0.1"]["3"] = 0.26
    rerun["scorers"]["e5-base"]["development"]["0.1"]["sizes"]["10x"]["strict"]["C"] = 0.13
    rerun["scorers"]["bge-small"]["frozen"]["f5_prediction"]["0.05"]["3"] = 0.13
    rerun["scorers"]["e5-base"]["gate"]["frr_in_band"] = False

    result = compare.compare_readings(_first(), rerun)

    assert {d["path"] for d in result["other_differences"]} == {
        "scorers/e5-base/frozen/f5_prediction/0.1/3",
        "scorers/e5-base/development/0.1/sizes/10x/strict/C",
        "scorers/bge-small/frozen/f5_prediction/0.05/3",
        "scorers/e5-base/gate/frr_in_band",
    }
    assert result["stop"] is True


def test_a_value_missing_from_the_rerun_stops_the_work() -> None:
    rerun = _rerun()
    del rerun["scorers"]["e5-base"]["frozen"]["o_dev"]["0.05"]["10x"]

    result = compare.compare_readings(_first(), rerun)

    assert result["must_equal"]["differences"][0]["rerun"] == "missing"
    assert result["stop"] is True


def test_an_unknown_addition_stops_the_work() -> None:
    rerun = _rerun()
    rerun["scorers"]["e5-base"]["frozen"]["c"]["0.05"]["7"] = 0.73
    first = copy.deepcopy(_first())

    result = compare.compare_readings(first, rerun)

    assert "scorers/e5-base/frozen/c/0.05/7" in {d["path"] for d in result["other_differences"]}
    assert result["stop"] is True


def _bge_f5_fall(rerun: dict[str, Any]) -> None:
    rerun["scorers"]["bge-small"]["frozen"]["f5_prediction"]["0.1"]["3"] = 0.24


def _bge_f5_missing(rerun: dict[str, Any]) -> None:
    del rerun["scorers"]["bge-small"]["frozen"]["f5_prediction"]["0.1"]["3"]


def _bge_f5_new(rerun: dict[str, Any]) -> None:
    rerun["scorers"]["bge-small"]["frozen"]["f5_prediction"]["0.1"]["7"] = 0.5


@pytest.mark.parametrize("change", [_bge_f5_fall, _bge_f5_missing, _bge_f5_new])
def test_an_f5_prediction_at_alpha_010_may_only_rise(change: Any) -> None:
    rerun = _rerun()
    change(rerun)

    result = compare.compare_readings(_first(), rerun)

    assert any("/f5_prediction/0.1/" in d["path"] for d in result["other_differences"])
    assert result["stop"] is True


def _full_fit_uses(rerun: dict[str, Any]) -> list[dict[str, Any]]:
    uses: list[dict[str, Any]] = rerun["scorers"]["e5-base"]["gate"]["full_fit"]["guards"]["uses"]
    return uses


def _use_removed(rerun: dict[str, Any]) -> None:
    _full_fit_uses(rerun).pop()


def _use_t_changed(rerun: dict[str, Any]) -> None:
    _full_fit_uses(rerun)[0]["t"] = 0.71


def _use_m_changed(rerun: dict[str, Any]) -> None:
    _full_fit_uses(rerun)[1]["m"] = 30


def _use_d_guard_changed(rerun: dict[str, Any]) -> None:
    _full_fit_uses(rerun)[0]["rows_d_not_below_other_items"] = 1


def _use_last_stored_above_t(rerun: dict[str, Any]) -> None:
    _full_fit_uses(rerun)[0]["rows_last_stored_above_t"] = 1


def _guards_removed(rerun: dict[str, Any]) -> None:
    del rerun["scorers"]["e5-base"]["gate"]["full_fit"]["guards"]


@pytest.mark.parametrize(
    "change",
    [
        _use_removed,
        _use_t_changed,
        _use_m_changed,
        _use_d_guard_changed,
        _use_last_stored_above_t,
        _guards_removed,
    ],
)
def test_a_guard_reading_may_differ_only_in_the_first_guard_and_its_verdicts(change: Any) -> None:
    rerun = _rerun()
    change(rerun)

    result = compare.compare_readings(_first(), rerun)

    assert any("/guards" in d["path"] for d in result["other_differences"])
    assert result["stop"] is True


def _write_run(folder: Path, readings: dict[str, Any], score: str = "0.5") -> None:
    write_json(folder / "readings.json", readings)
    write_csv_gz(folder / "memories.csv.gz", [{"category": "I-a", "size": "N0", "items": "30"}])
    for name in readings["scorers"]:
        write_csv_gz(folder / f"rows_{name}.csv.gz", [{"query_id": "q", "s01": score}])
        pair = {"query_id": "q", "haystack_id": "h", **{f"s{i:02d}": "0.1" for i in range(1, 22)},
                "items": "30", "memory_sha": "x"}  # fmt: skip
        if "stored_depth" in readings["scorers"][name]:
            pair = {**{k: v for k, v in pair.items() if k not in ("items", "memory_sha")},
                    **{f"s{i:02d}": "0.05" for i in range(22, 29)},
                    "items": "30", "memory_sha": "x"}  # fmt: skip
        write_csv_gz(folder / f"calibration_pairs_{name}.csv.gz", [pair])


def test_compare_runs_reads_both_folders_and_compares_the_shared_files(tmp_path: Path) -> None:
    first, rerun = tmp_path / "first", tmp_path / "rerun"
    _write_run(first, _first())
    _write_run(rerun, _rerun())

    result = compare.compare_runs(first, rerun)

    assert result["files"]["differences"] == []
    assert result["files"]["compared"] == 1 + 2 + 2
    assert result["stop"] is False


def test_compare_runs_stops_on_a_changed_memory_row(tmp_path: Path) -> None:
    first, rerun = tmp_path / "first", tmp_path / "rerun"
    _write_run(first, _first())
    _write_run(rerun, _rerun(), score="0.6")

    result = compare.compare_runs(first, rerun)

    assert result["files"]["differences"] == [
        {"file": "rows_bge-small.csv.gz", "rows": 1, "differing_rows": 1},
        {"file": "rows_e5-base.csv.gz", "rows": 1, "differing_rows": 1},
    ]
    assert result["stop"] is True


def test_the_report_states_the_outcome_and_every_difference(tmp_path: Path) -> None:
    first, rerun = tmp_path / "first", tmp_path / "rerun"
    _write_run(first, _first())
    _write_run(rerun, _rerun())

    text = compare.render(compare.compare_runs(first, rerun))

    assert "**Equality check passed.**" in text
    assert "| scorers/bge-small/frozen/f5_prediction/0.1/3 | 0.25 | 0.27 |" in text


@pytest.mark.parametrize("name", ["readings.json", "memories.csv.gz"])
def test_compare_runs_needs_both_runs_complete(tmp_path: Path, name: str) -> None:
    first, rerun = tmp_path / "first", tmp_path / "rerun"
    _write_run(first, _first())
    _write_run(rerun, _rerun())
    (rerun / name).unlink()

    with pytest.raises(FileNotFoundError):
        compare.compare_runs(first, rerun)


def _edit(path: Path, change: Any) -> None:
    write_csv_gz(path, change(read_csv_gz(path)))


@pytest.mark.parametrize(
    ("name", "change"),
    [
        ("calibration_pairs_bge-small.csv.gz", lambda rows: [{**rows[0], "s05": "0.11"}]),
        ("memories.csv.gz", lambda rows: [{**rows[0], "items": "31"}]),
        ("calibration_pairs_e5-base.csv.gz", lambda rows: [*rows, dict(rows[0])]),
    ],
)
def test_compare_runs_stops_on_a_changed_shared_file(
    tmp_path: Path, name: str, change: Any
) -> None:
    first, rerun = tmp_path / "first", tmp_path / "rerun"
    _write_run(first, _first())
    _write_run(rerun, _rerun())
    _edit(rerun / name, change)

    result = compare.compare_runs(first, rerun)

    assert [d["file"] for d in result["files"]["differences"]] == [name]
    assert result["stop"] is True


def test_main_writes_the_report_and_exits_only_when_the_work_stops(tmp_path: Path) -> None:
    first, rerun = tmp_path / "first", tmp_path / "rerun"
    _write_run(first, _first())
    _write_run(rerun, _rerun())
    argv = ["--first", str(first), "--rerun", str(rerun)]

    compare.main(argv)
    assert "**Equality check passed.**" in (rerun / "COMPARE.md").read_text(encoding="utf-8")
    assert (rerun / "compare.json").exists()

    _edit(rerun / "memories.csv.gz", lambda rows: [{**rows[0], "items": "31"}])
    with pytest.raises(SystemExit):
        compare.main(argv)
    assert "the work stops" in (rerun / "COMPARE.md").read_text(encoding="utf-8")
