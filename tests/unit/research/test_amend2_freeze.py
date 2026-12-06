"""Tests for the freeze builder of Amendment 2 (``docs/research/PROPOSAL.md`` 8.2.10, Freeze).

A toy development rerun (``amend2_freeze_toy``: four questions, a toy calibration whose 8.2.3
guards hold and whose gate passes, toy memory rows), a fake git runner and tmp paths only.
Nothing real is read, loaded, embedded or scored, and the builder's ``main()`` never sees the
repository.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import subprocess
from collections.abc import Callable, Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from research.abstention.amendment2 import freeze
from research.abstention.amendment2.bm25 import stop_list_sha
from research.abstention.amendment2.estimator import Calibration
from research.abstention.amendment2.heldout_stats import RunStopped, memory_table
from research.abstention.amendment2.resamples import procedure_draws
from research.abstention.amendment2.rows import score_columns
from research.abstention.experiments import amend2_dev, amend2_freeze
from research.abstention.experiments import amend2_heldout_guards as guards
from research.abstention.experiments.common import (
    REPO_ROOT,
    cell_rng,
    read_csv_gz,
    write_csv_gz,
    write_json,
)
from research.abstention.experiments.step2_analysis import bootstrap_draws
from tests.unit.research.amend2_freeze_toy import (
    AMENDMENT,
    FIRST_RUN,
    FIRST_RUN_COMMIT,
    HEAD,
    HELDOUT_LOG_KEY,
    LS_TREE,
    PROOFS_COMMIT,
    QUESTIONS,
    RERUN,
    RERUN_COMMIT,
    SIZES,
    FakeGit,
    ToyScorer,
    as_csv,
    freeze_inputs,
    hashed_file,
    leaves,
    set_leaf,
    toy_scorer,
    write_text,
    write_tree,
)


@pytest.fixture(scope="module")
def toy() -> dict[str, ToyScorer]:
    scorers = {name: toy_scorer(freeze.STREAM_KEYS[name]) for name in freeze.SCORER_ORDER}
    assert all(s.reading["gate"]["passed"] for s in scorers.values())
    assert all(s.reading["stored_depth"]["k"] > 21 for s in scorers.values())
    return scorers


@pytest.fixture
def tree(tmp_path: Path, toy: Mapping[str, ToyScorer]) -> amend2_freeze.Sources:
    return write_tree(tmp_path / "repo", toy)


# ---------------------------------------------------------------- seal and canonical JSON


def test_content_hash_ignores_key_order_and_formatting() -> None:
    first = {"b": [1, {"y": 2.5, "x": "t"}], "a": {"d": True, "c": None}}
    second = json.loads(json.dumps({"a": {"c": None, "d": True}, "b": [1, {"x": "t", "y": 2.5}]}))

    digest = freeze.content_sha256(first)

    assert digest == freeze.content_sha256(second)
    canonical = b'{"a":{"c":null,"d":true},"b":[1,{"x":"t","y":2.5}]}'
    assert freeze.canonical_json(first) == canonical
    assert digest == hashlib.sha256(canonical).hexdigest()


def test_sealed_config_verifies_and_any_changed_value_fails_verification(tmp_path: Path) -> None:
    sealed = freeze.seal({"a": {"tau": 0.7112918219521533}, "b": ["x"], "n": 3})
    write_json(tmp_path / "config.json", sealed)
    loaded = json.loads((tmp_path / "config.json").read_text())

    freeze.verify_seal(loaded)

    spoiled = (
        set_leaf(loaded, ("a", "tau"), float(np.nextafter(0.7112918219521533, 1.0))),
        set_leaf(loaded, ("b",), ["y"]),
        set_leaf(loaded, ("extra",), 1),
        {k: v for k, v in loaded.items() if k != "n"},
    )
    for config in spoiled:
        with pytest.raises(ValueError, match="seal"):
            freeze.verify_seal(config)
    with pytest.raises(ValueError, match="no content_sha256"):
        freeze.verify_seal({k: v for k, v in loaded.items() if k != "content_sha256"})
    with pytest.raises(ValueError, match="already sealed"):
        freeze.seal(loaded)


def test_seal_refuses_a_value_json_cannot_hold_exactly() -> None:
    with pytest.raises(ValueError):
        freeze.seal({"frr": float("nan")})


def test_first_difference_compares_types_and_values_exactly_and_names_the_path() -> None:
    tree = {"c": {"0.05": [0.7, 3]}, "ok": True}

    assert freeze.first_difference(tree, {"ok": True, "c": {"0.05": (0.7, 3)}}) is None
    assert freeze.first_difference(tree, set_leaf(tree, ("c", "0.05"), [0.7, 3.0])) == (
        "/c/0.05/1: 3 against 3.0"
    )
    assert freeze.first_difference(tree, set_leaf(tree, ("ok",), 1)) == "/ok: True against 1"
    assert freeze.first_difference(tree, {"c": tree["c"]}) == "/ok: present on one side only"
    assert freeze.first_difference([1], [1, 2]) == "/: 1 entries against 2"


# ---------------------------------------------------------------- the config of section 2


def test_build_freeze_copies_every_frozen_value_of_each_scorer_unchanged(
    toy: Mapping[str, ToyScorer],
) -> None:
    config = freeze.build_freeze(**freeze_inputs(toy))

    freeze.verify_seal(config)
    for name, scorer in toy.items():
        entry, gate = config["scorers"][name], scorer.reading["gate"]
        assert leaves(entry["frozen"]) == leaves(scorer.reading["frozen"])
        assert entry["stored_depth"] == scorer.reading["stored_depth"]
        assert entry["gate_cross_fit"]["pooled"] == gate["pooled"]
        for copied, source in zip(
            entry["gate_cross_fit"]["directions"], gate["directions"], strict=True
        ):
            assert copied == {
                k: source[k] for k in ("fit_fold", "apply_fold", "fit_questions")
            } | {"sizes": source["sizes"]}
        k = scorer.reading["stored_depth"]["k"]
        assert entry["guards"] == {"full_fit_ok": True, "folds_ok": True, "stored_depth": k}
        predictions = config["predictions"][name]
        assert predictions["f5_u"] == scorer.reading["frozen"]["f5_prediction"]
        assert predictions["f5_own_haystack"] == scorer.reading["frozen"]["f5_own_haystack"]
        assert predictions["c_cross_fit"] == {s: gate["pooled"][s]["frr"] for s in ("10x", "100x")}


ALLOWED_NUMBERS = tuple(
    re.compile(pattern)
    for pattern in (
        r"^rerun/cache_keys/[^/]+/[01]$",  # copied from the rerun manifest
        r"^rerun/regression/(max_abs_score_difference|matched_rows)$",
        r"^rerun/section3/questions$",
        r"^dataset/question_count$",
        r"^development_ids/count$",
        r"^scorers/[^/]+/(calibration_pairs|development_rows)/(rows|questions)$",
        r"^scorers/[^/]+/spec/(max_seq_length|batch_size)$",
        r"^scorers/bm25/development_statistics/(n|avgdl)$",
        r"^scorers/[^/]+/(stored_depth|frozen|gate_cross_fit)/.+$",  # copied, recomputed
        r"^scorers/[^/]+/guards/stored_depth$",
        r"^predictions/[^/]+/(f5_u|f5_own_haystack|c_cross_fit)/.+$",
    )
)
NAMED_CONSTANTS = {
    "constants/gap_k": 20, "constants/gap_j": 1, "constants/holm_family": 16,
    "constants/expected_counts/heldout_questions": 301,
    "constants/expected_counts/ia_rows_per_size": 1505,
    "constants/expected_counts/iii_memories": 282, "constants/expected_counts/ii_a_memories": 19,
    "seeds/base_seed": 20261205, "seeds/bootstrap_resamples": 10_000,
    "seeds/procedure_resamples": 2000, "scorers/bm25/k1": 1.2, "scorers/bm25/b": 0.75,
    "scorers/bm25/n_ref": 87_631, "scorers/bm25/stop_words": 33,
    **{f"constants/factors/{s}": m for s, m in zip(SIZES, (1, 3, 10, 30, 100), strict=True)},
}  # fmt: skip


def test_every_number_in_the_freeze_is_from_readings_a_named_constant_or_a_hash(
    toy: Mapping[str, ToyScorer],
) -> None:
    config = freeze.build_freeze(**freeze_inputs(toy))

    numbers = {
        path: value
        for path, value in leaves(config).items()
        if isinstance(value, int | float) and not isinstance(value, bool)
    }

    unexplained = sorted(
        p
        for p in numbers
        if p not in NAMED_CONSTANTS and not any(rule.search(p) for rule in ALLOWED_NUMBERS)
    )
    assert unexplained == []
    assert {p: numbers[p] for p in NAMED_CONSTANTS} == NAMED_CONSTANTS
    hashes = [v for p, v in leaves(config).items() if re.search(r"sha256|digest", p)]
    assert hashes and all(re.fullmatch(r"[0-9a-f]{64}", str(v)) for v in hashes)


@pytest.mark.parametrize(
    ("document", "path", "value"),
    [
        ("readings", ("gate_passed",), False),
        ("readings", ("all_memories_built",), False),
        ("readings", ("scorers", "minilm", "gate", "passed"), False),
        ("manifest", ("git", "tracked_changes"), True),
    ],
)
def test_build_freeze_refuses_a_rerun_whose_gate_did_not_pass(
    toy: Mapping[str, ToyScorer], document: str, path: tuple[str, ...], value: object
) -> None:
    inputs = freeze_inputs(toy)
    spoiled = {**inputs, document: set_leaf(inputs[document], path, value)}

    with pytest.raises(ValueError, match="8.2.9"):
        freeze.build_freeze(**spoiled)


@pytest.mark.parametrize(
    ("path", "value"),
    [(("stop",), True), (("must_equal", "differences"), [{"path": "scorers/bm25/x"}])],
)
def test_build_freeze_refuses_when_the_equality_check_stopped(
    toy: Mapping[str, ToyScorer], path: tuple[str, ...], value: object
) -> None:
    inputs = freeze_inputs(toy)

    with pytest.raises(ValueError, match="equality check|must-equal"):
        freeze.build_freeze(**{**inputs, "compare": set_leaf(inputs["compare"], path, value)})


def test_scorer_entry_records_specs_and_refuses_a_stop_list_other_than_the_code_s(
    toy: Mapping[str, ToyScorer],
) -> None:
    reading = toy["bm25"].reading
    pairs = hashed_file("calibration_pairs", "bm25", len(toy["bm25"].pairs))
    rows = hashed_file("rows", "bm25", len(toy["bm25"].rows))
    stats = {"n": 9, "avgdl": 2.5, "stop_list_sha": stop_list_sha()}

    entry = freeze.scorer_entry("bm25", None, reading, pairs, rows, stats)

    assert entry["stop_list_sha256"] == stop_list_sha()
    assert entry["development_statistics"] == {"n": 9, "avgdl": 2.5}
    dense = freeze.scorer_entry("minilm", amend2_dev.SCORERS["minilm"], reading, pairs, rows, None)
    assert dense["spec"]["revision"] == "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
    with pytest.raises(ValueError, match="stop list"):
        freeze.scorer_entry("bm25", None, reading, pairs, rows, {**stats, "stop_list_sha": "0"})
    with pytest.raises(ValueError, match="rows"):
        freeze.scorer_entry(
            "bm25", None, reading, hashed_file("calibration_pairs", "bm25", 3), rows, stats
        )


# ---------------------------------------------------------------- recomputation checks


def _cal_and_table(scorer: ToyScorer) -> tuple[Calibration, Any]:
    return amend2_dev._calibration(as_csv(scorer.pairs)), memory_table(as_csv(scorer.rows))


def test_recheck_frozen_passes_on_values_computed_from_the_same_pairs_and_rows(
    toy: Mapping[str, ToyScorer],
) -> None:
    cal, table = _cal_and_table(toy["bge-small"])

    freeze.recheck_frozen(cal, table, toy["bge-small"].reading["frozen"])


@pytest.mark.parametrize(
    "path",
    [
        ("c", "0.05", "10"),
        ("c", "0.1", "1"),
        ("o_dev", "0.1", "100x"),
        ("margin_deployed", "0.05"),
        ("p3_shift", "0.05", "3"),
        ("f5_prediction", "0.1", "100"),
    ],
)
def test_recheck_frozen_fails_when_one_threshold_differs_in_the_last_bit(
    toy: Mapping[str, ToyScorer], path: tuple[str, ...]
) -> None:
    cal, table = _cal_and_table(toy["bge-small"])
    frozen = toy["bge-small"].reading["frozen"]
    value = frozen
    for key in path:
        value = value[key]

    spoiled = set_leaf(frozen, path, float(np.nextafter(value, np.inf)))

    with pytest.raises(ValueError, match=re.escape("/".join(path))):
        freeze.recheck_frozen(cal, table, spoiled)


def test_recheck_frozen_fails_when_a_side_rule_is_recorded_as_not_computed(
    toy: Mapping[str, ToyScorer],
) -> None:
    cal, table = _cal_and_table(toy["bge-small"])
    frozen = toy["bge-small"].reading["frozen"]
    assert "not_computed" not in frozen["own_haystack"]

    spoiled = set_leaf(frozen, ("own_haystack",), {"not_computed": "no candidate threshold"})

    with pytest.raises(ValueError, match="own_haystack"):
        freeze.recheck_frozen(cal, table, spoiled)


def test_recheck_gate_reproduces_the_cross_fit_values_and_fails_on_a_changed_fire_count(
    toy: Mapping[str, ToyScorer],
) -> None:
    cal, table = _cal_and_table(toy["e5-base"])
    gate = toy["e5-base"].reading["gate"]
    fires = gate["directions"][0]["sizes"]["10x"]["fires"]

    freeze.recheck_gate(cal, table, gate)

    spoiled = set_leaf(gate, ("directions",), copy.deepcopy(gate["directions"]))
    spoiled["directions"][0]["sizes"]["10x"]["fires"] = fires + 1
    with pytest.raises(ValueError, match="directions/0/sizes/10x/fires"):
        freeze.recheck_gate(cal, table, spoiled)
    with pytest.raises(ValueError, match="pooled/100x/rows"):
        freeze.recheck_gate(cal, table, set_leaf(gate, ("pooled", "100x", "rows"), 21))


def _hand_calibration(count_above: int, depth: int) -> Calibration:
    """Four identical questions of 20 pairs: ``z_1`` 1.00, 0.99 twice, then 0.90 down to 0.74.

    At alpha 0.10, ``tau_1 = 0.99`` for every weight set (1 of 20 pairs above it; at 0.90,
    3 of 20), so ``t_low = 0.99``. The first pair holds ``count_above`` scores above 0.99.
    """
    tail = [0.5 - 0.001 * i for i in range(depth)]
    first = [1.0 - 0.0002 * i for i in range(count_above)] + tail
    tops = [first, [0.99, *tail], [0.99, *tail]]
    tops += [[0.9 - 0.01 * r, *tail] for r in range(17)]
    rows = [top[:depth] for top in tops]
    return Calibration(
        query_id=np.repeat(QUESTIONS, len(rows)),
        n0=np.full(len(rows) * len(QUESTIONS), 40, dtype=np.int64),
        top=np.array(rows * len(QUESTIONS)),
    )


def test_recheck_depth_recovers_k_from_the_stored_scores_by_hand() -> None:
    deep, shallow = _hand_calibration(23, 24), _hand_calibration(20, 21)

    reading, plain = freeze.depth_reading(deep, "bge-small"), freeze.depth_reading(shallow, "bm25")

    fixed = {"t_low": 0.99, "alpha": 0.1, "resamples": 2000}
    assert reading == {**fixed, "k": 24, "pairs_needing_more_than_21": 4,
                       "largest_count_above_t_low": 23}  # fmt: skip
    assert plain == {**fixed, "k": 21, "pairs_needing_more_than_21": 0,
                     "largest_count_above_t_low": 20}  # fmt: skip
    freeze.recheck_depth(deep, reading, "bge-small")
    freeze.recheck_depth(shallow, plain, "bm25")


def test_recheck_depth_refuses_a_moved_t_low_a_wrong_k_and_a_last_score_above_t_low() -> None:
    deep = _hand_calibration(23, 24)
    reading = freeze.depth_reading(deep, "minilm")

    moved = {**reading, "t_low": float(np.nextafter(0.99, np.inf))}
    with pytest.raises(ValueError, match="t_low"):
        freeze.recheck_depth(deep, moved, "minilm")
    with pytest.raises(ValueError, match="stores 25 scores"):
        freeze.recheck_depth(_hand_calibration(23, 25), reading, "minilm")
    with pytest.raises(ValueError, match="above t_low"):
        freeze.recheck_depth(_hand_calibration(23, 23), {**reading, "k": 23}, "minilm")
    with pytest.raises(ValueError, match="/k"):
        freeze.recheck_depth(
            _hand_calibration(23, 25), {**reading, "k": 25}, "minilm"
        )  # one score more than needed is not the stored depth of 8.2.3


# ---------------------------------------------------------------- constants and quotes


def test_band_limits_are_exact_fractions_of_8_2_6() -> None:
    bands = freeze.bands_record()
    constants = freeze.constants_record()

    def exact(texts: Sequence[str]) -> list[Fraction]:
        return [Fraction(text) for text in texts]

    assert Fraction("0.025") == Fraction(1, 40)
    assert exact(bands["frr_component"]["0.05"]) == [Fraction(1, 40), Fraction(3, 40)]
    assert exact(bands["frr_component"]["0.1"]) == [Fraction(1, 20), Fraction(3, 20)]
    assert exact(bands["u_transfer_n0"]) == [Fraction(1, 40), Fraction(3, 40)]
    assert exact(bands["deployed_margin_sentence"]) == [Fraction(1, 40), Fraction(3, 40)]
    assert exact(bands["gate"]) == [Fraction(1, 50), Fraction(1, 10)]
    assert Fraction(constants["f4_level"]) == Fraction(1, 120)
    assert Fraction(constants["hub_limit"]) == Fraction(1, 10)


@pytest.mark.parametrize(
    ("value", "text"),
    [(Fraction(1, 40), "0.025"), (Fraction(1, 50), "0.02"), (Fraction(3, 20), "0.15"),
     (Fraction(1, 120), "1/120"), (Fraction(-3, 4), "-0.75"), (Fraction(2), "2")],
)  # fmt: skip
def test_exact_text_writes_a_terminating_fraction_as_a_decimal(value: Fraction, text: str) -> None:
    assert freeze.exact_text(value) == text
    assert Fraction(freeze.exact_text(value)) == value


def test_constants_name_the_scorers_their_stream_keys_and_roles() -> None:
    constants = freeze.constants_record()

    assert constants["scorer_order"] == ["bge-small", "minilm", "e5-base", "bm25"]
    assert constants["stream_keys"] == {s: s for s in constants["scorer_order"]}
    assert constants["roles"] == {"bge-small": "decides", "minilm": "replication",
                                  "e5-base": "replication", "bm25": "scope"}  # fmt: skip
    assert constants["alphas"] == ["0.05", "0.1"] and constants["deciding_alpha"] == "0.05"


def test_quoted_predictions_appear_verbatim_in_the_proposal() -> None:
    text = (REPO_ROOT / "docs" / "research" / "PROPOSAL.md").read_text(encoding="utf-8")
    words = " ".join(text.split())  # line breaks inside a quoted value become one space
    section = words[words.index("#### 8.2.5") : words.index("#### 8.2.6")]

    missing = [
        q.text for q in freeze.QUOTED_PREDICTIONS if " ".join(q.text.split()) not in section
    ]

    assert missing == []
    texts = {q.text for q in freeze.QUOTED_PREDICTIONS}
    assert {"$-0.024$ $[-0.056,+0.009]$", "Predicted: 0.049 and 0.056"} <= texts


# ---------------------------------------------------------------- digests and outputs


def _tree_line(path: str, blob: str) -> str:
    return f"100644 blob {blob * 40}\t{path}"


def test_code_digest_ignores_results_and_config_and_covers_the_dataset_loader() -> None:
    loader = _tree_line("benchmarks/longmemeval/scripts/dataset.py", "1")
    package = _tree_line("research/abstention/amendment2/estimator.py", "2")
    others = [
        _tree_line("research/abstention/results/amend2_dev/readings.json", "3"),
        _tree_line("research/abstention/config/amendment2_frozen.json", "4"),
        _tree_line("docs/research/PROPOSAL.md", "5"),
        _tree_line("src/metronix/retrieval/x.py", "6"),
    ]

    digest = freeze.code_digest([package, *others, loader])

    assert digest == hashlib.sha256(f"{loader}\n{package}".encode()).hexdigest()
    moved = [_tree_line(line.split("\t")[1], "9") for line in others]
    assert freeze.code_digest([loader, *moved, package]) == digest
    changed_loader = _tree_line("benchmarks/longmemeval/scripts/dataset.py", "7")
    assert freeze.code_digest([package, changed_loader]) != digest
    with pytest.raises(ValueError, match="ls-tree"):
        freeze.code_digest(["not a tree line"])
    with pytest.raises(ValueError, match="no code file"):
        freeze.code_digest(others)


def test_code_digest_covers_research_init_which_runs_on_every_research_import() -> None:
    package = _tree_line("research/abstention/amendment2/estimator.py", "2")
    init = _tree_line("research/__init__.py", "1")
    changed_init = _tree_line("research/__init__.py", "7")
    beside = _tree_line("research/other/__init__.py", "8")

    digest = freeze.code_digest([package, init, beside])

    assert digest == hashlib.sha256(f"{init}\n{package}".encode()).hexdigest()
    assert freeze.code_digest([package, changed_init, beside]) != digest


def _array_sha(array: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(array, dtype="<i8").tobytes()).hexdigest()


def test_draw_digests_change_with_the_stream_key_and_not_between_calls() -> None:
    first, again, other = (freeze.draw_digests(k) for k in ("bge-small", "bge-small", "minilm"))

    assert first == again
    assert all(first[key] != other[key] for key in first)
    development, heldout = procedure_draws("bge-small", 199, 301)
    assert first == {
        "bootstrap": _array_sha(
            bootstrap_draws(301, 10_000, cell_rng("amend2-bootstrap", "bge-small"))
        ),
        "procedure_development": _array_sha(development),
        "procedure_heldout": _array_sha(heldout),
    }


def test_recorded_procedure_stream_is_the_one_the_procedure_draws_come_from() -> None:
    development, _ = procedure_draws("e5-base", 7, 11, resamples=5)

    expected = bootstrap_draws(7, 5, cell_rng(freeze.PROCEDURE_STREAM, "e5-base"))

    assert np.array_equal(development, expected)
    assert freeze.seeds_record()["procedure"] == ["amend2-procedure", "<stream key>"]


def test_heldout_scores_present_skips_a_first_step_stop_and_the_partial_being_resumed() -> None:
    held = "research/abstention/results/amend2_heldout"
    disk = [
        f"{held}/manifest.json",
        f"{held}/state.json",
        f"{held}.partial/rows_bge-small.csv.gz",
        "research/abstention/results/amend2_dev/rows_bge-small.csv.gz",
    ]

    assert freeze.heldout_scores_present(disk, [], resumed=f"{held}.partial") == []
    assert freeze.heldout_scores_present(disk, []) == [f"{held}.partial/rows_bge-small.csv.gz"]
    committed = [
        "",
        f"{held}.partial/rows_bge-small.csv.gz",
        f"{held}_b/heldout_pairs_bm25.csv.gz",
    ]
    assert freeze.heldout_scores_present(disk, committed, resumed=f"{held}.partial") == sorted(
        committed[1:]
    )


def test_every_heldout_file_but_state_and_manifest_counts_on_disk_and_in_history() -> None:
    partial = "research/abstention/results/amend2_heldout.partial"
    crashed = [  # held-out memories built, then a crash while scoring the first scorer
        f"{partial}/state.json",
        f"{partial}/memories.csv.gz",
        f"{partial}/.rows_bge-small.csv.gz.tmp",
    ]
    stop = "research/abstention/results/amend2_heldout_stop"
    first_step = [f"{stop}/state.json", f"{stop}/manifest.json"]  # finished first-step stop
    counted = [f"{partial}/.rows_bge-small.csv.gz.tmp", f"{partial}/memories.csv.gz"]

    assert freeze.heldout_scores_present([*crashed, *first_step], []) == counted
    assert freeze.heldout_scores_present([], [*crashed, *first_step]) == counted
    assert freeze.heldout_scores_present([*crashed, *first_step], [], resumed=partial) == []
    assert freeze.heldout_scores_present(first_step, first_step) == []
    assert freeze.heldout_scores_present(crashed[:1], crashed[:1]) == []  # first-step crash


def test_builder_counts_a_crashed_partial_folder_on_disk(tree: amend2_freeze.Sources) -> None:
    partial = tree.path("research/abstention/results/amend2_heldout.partial")
    for name in ("state.json", "memories.csv.gz", ".rows_bge-small.csv.gz.tmp"):
        write_text(partial / name, "x")

    found = amend2_freeze.heldout_outputs(tree, FakeGit())

    assert found == [
        "research/abstention/results/amend2_heldout.partial/.rows_bge-small.csv.gz.tmp",
        "research/abstention/results/amend2_heldout.partial/memories.csv.gz",
    ]
    with pytest.raises(FileExistsError, match="memories.csv.gz"):
        amend2_freeze.refuse_existing(tree, True, FakeGit())


# ---------------------------------------------------------------- the builder (fake git)

# ---------------------------------------------------------------- the builder (fake git)


def _config(sources: amend2_freeze.Sources) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(sources.path(amend2_freeze.CONFIG_PATH).read_text())
    return loaded


def test_builder_writes_a_sealed_config_whose_numbers_are_the_rerun_s(
    tree: amend2_freeze.Sources, toy: Mapping[str, ToyScorer]
) -> None:
    amend2_freeze.main([], sources=tree, run=FakeGit())

    config = _config(tree)
    freeze.verify_seal(config)
    assert (config["amendment_commit"], config["proofs_commit"]) == (AMENDMENT, PROOFS_COMMIT)
    assert config["first_run"]["commit"] == FIRST_RUN_COMMIT
    assert config["rerun"]["code_commit"] == RERUN_COMMIT
    assert config["code"] == {"commit": HEAD, "digest": freeze.code_digest(LS_TREE.splitlines())}
    assert config["draw_digests"]["minilm"] == freeze.draw_digests("minilm")
    for name, scorer in toy.items():
        entry = config["scorers"][name]
        assert entry["frozen"] == scorer.reading["frozen"]
        assert entry["stored_depth"] == scorer.reading["stored_depth"]
        pairs = tree.path(f"{RERUN}/calibration_pairs_{name}.csv.gz")
        assert (
            entry["calibration_pairs"]["sha256"] == hashlib.sha256(pairs.read_bytes()).hexdigest()
        )
    ids = tree.path(amend2_freeze.DEV_IDS_PATH).read_bytes()
    assert config["development_ids"]["file_sha256"] == hashlib.sha256(ids).hexdigest()


def test_freeze_refuses_to_overwrite_an_existing_config(tree: amend2_freeze.Sources) -> None:
    write_text(tree.path(amend2_freeze.CONFIG_PATH), "{}")
    git = FakeGit()

    with pytest.raises(FileExistsError, match="--replace"):
        amend2_freeze.main([], sources=tree, run=git)

    assert tree.path(amend2_freeze.CONFIG_PATH).read_text() == "{}"
    assert git.calls == []


def test_amendment_commit_is_the_last_commit_touching_the_proposal() -> None:
    calls: list[tuple[str, ...]] = []

    def run(*args: str) -> str:
        calls.append(args)
        return AMENDMENT

    commit = amend2_freeze.last_commit("docs/research/PROPOSAL.md", run)

    assert commit == AMENDMENT
    assert calls == [("log", "-1", "--format=%H", "--", "docs/research/PROPOSAL.md")]
    with pytest.raises(ValueError, match="no commit"):
        amend2_freeze.last_commit("docs/research/PROPOSAL.md", lambda *args: "")


def test_builder_refuses_when_a_package_file_changed_since_the_rerun_commit(
    tree: amend2_freeze.Sources,
) -> None:
    changed = FakeGit()
    changed.answers[("diff",)] = (
        "A\tresearch/abstention/x.py\nM\tbenchmarks/longmemeval/scripts/d.py"
    )
    not_ancestor = FakeGit()
    not_ancestor.answers[("merge-base", "--is-ancestor")] = subprocess.CalledProcessError(1, "git")

    with pytest.raises(RuntimeError, match="changed since"):
        amend2_freeze.main([], sources=tree, run=changed)
    with pytest.raises(RuntimeError, match="not an ancestor"):
        amend2_freeze.main([], sources=tree, run=not_ancestor)

    diff = next(call for call in changed.calls if call[0] == "diff")
    assert diff[1:5] == ("--name-status", "--no-renames", RERUN_COMMIT, "HEAD")
    assert {"research/abstention", "benchmarks/longmemeval/scripts"} <= set(diff)
    assert not tree.path(amend2_freeze.CONFIG_PATH).exists()


def test_builder_refuses_when_the_first_run_folder_changed_after_122ab8a(
    tree: amend2_freeze.Sources,
) -> None:
    git = FakeGit()
    git.answers[("log", "-1", "--format=%H", "--", FIRST_RUN)] = "f" * 40

    with pytest.raises(ValueError, match="122ab8a"):
        amend2_freeze.main([], sources=tree, run=git)


def test_builder_records_the_proofs_commit_and_refuses_a_dirty_proofs_file(
    tree: amend2_freeze.Sources,
) -> None:
    git = FakeGit()
    git.answers[("status", "--porcelain")] = " M docs/research/PROOFS.md"

    with pytest.raises(RuntimeError, match="PROOFS.md"):
        amend2_freeze.main([], sources=tree, run=git)

    status = next(call for call in git.calls if call[0] == "status")
    assert amend2_freeze.PROOFS_PATH in status and "research/abstention" in status
    amend2_freeze.main([], sources=tree, run=FakeGit())
    assert _config(tree)["proofs_commit"] == PROOFS_COMMIT


def test_builder_refuses_an_untracked_rerun_file(tree: amend2_freeze.Sources) -> None:
    git = FakeGit()
    untracked = f"{RERUN}/rows_e5-base.csv.gz"
    git.answers[("ls-files",)] = lambda args: "\n".join(a for a in args[2:] if a != untracked)

    with pytest.raises(RuntimeError, match="rows_e5-base"):
        amend2_freeze.main([], sources=tree, run=git)


def test_builder_refuses_calibration_questions_other_than_the_development_ids(
    tree: amend2_freeze.Sources,
) -> None:
    write_text(tree.path(amend2_freeze.DEV_IDS_PATH), "d0\nd1\nd2\nd9\n")

    with pytest.raises(ValueError, match="development ids"):
        amend2_freeze.main([], sources=tree, run=FakeGit())


def test_builder_recomputes_the_gate_from_the_hashed_rows_file(
    tree: amend2_freeze.Sources,
) -> None:
    path = tree.path(f"{RERUN}/rows_e5-base.csv.gz")
    rows = read_csv_gz(path)
    low = {c: str(0.05 - 0.001 * i) for i, c in enumerate(score_columns(21))}
    false_fire = ("I-a", "10x", "d0", "f0")
    tampered = [
        {**r, **low} if (r["category"], r["size"], r["query_id"], r["haystack_id"]) == false_fire
        else r
        for r in rows
    ]  # fmt: skip
    write_csv_gz(path, tampered)

    with pytest.raises(ValueError, match="gate"):
        amend2_freeze.main([], sources=tree, run=FakeGit())


def test_replace_refuses_once_any_heldout_score_output_exists(tree: amend2_freeze.Sources) -> None:
    write_text(tree.path(amend2_freeze.CONFIG_PATH), "{}")
    on_disk = tree.path("research/abstention/results/amend2_heldout_b/heldout_pairs_bm25.csv.gz")
    write_text(on_disk, "x")
    in_history = FakeGit()
    in_history.answers[HELDOUT_LOG_KEY] = (
        "\nresearch/abstention/results/amend2_heldout/rows_bge-small.csv.gz\n"
    )

    with pytest.raises(FileExistsError, match="held-out score"):
        amend2_freeze.main(["--replace"], sources=tree, run=FakeGit())
    on_disk.unlink()
    with pytest.raises(FileExistsError, match="held-out score"):
        amend2_freeze.main(["--replace"], sources=tree, run=in_history)

    write_text(tree.path("research/abstention/results/amend2_heldout/manifest.json"), "{}")
    amend2_freeze.main(["--replace"], sources=tree, run=FakeGit())  # a first-step stop only
    freeze.verify_seal(_config(tree))


# ---------------------------------------------------------------- held-out history (real git)

GIT_IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false")
HELD = "research/abstention/results/amend2_heldout"


def _scratch_git(root: Path) -> Callable[..., str]:
    """``git`` in a scratch repository under ``root``; no GIT_* variable or global config."""
    environment = {key: v for key, v in os.environ.items() if not key.startswith("GIT_")}
    environment |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

    def run(*args: str) -> str:
        done = subprocess.run(
            ["git", *args], cwd=root, env=environment, capture_output=True, text=True, check=True
        )
        return done.stdout.strip()

    return run


def _commit(git: Callable[..., str], message: str) -> None:
    git("add", "-A")
    git(*GIT_IDENTITY, "commit", "-q", "--no-verify", "-m", message)


def _outputs_on_a_side_branch(git: Callable[..., str], root: Path, merged: bool) -> None:
    """Held-out outputs committed on ``side``; with ``merged``, deleted there and merged."""
    write_text(root / "README.md", "toy\n")
    _commit(git, "start")
    git("checkout", "-q", "-b", "side")
    write_text(root / HELD / "rows_bge-small.csv.gz", "x")
    _commit(git, "held-out outputs")
    if merged:
        git("rm", "-q", "-r", HELD)
        _commit(git, "remove the held-out outputs")
    git("checkout", "-q", "main")
    if merged:
        git(*GIT_IDENTITY, "merge", "-q", "--no-ff", "--no-verify", "-m", "merge", "side")
        git("branch", "-q", "-D", "side")  # only --full-history still sees the outputs


@pytest.mark.parametrize("merged", [False, True], ids=["unmerged", "deleted-then-merged"])
def test_heldout_history_is_read_on_every_ref_and_the_full_history(
    tmp_path: Path, merged: bool
) -> None:
    git = _scratch_git(tmp_path)
    git("init", "-q", "-b", "main")
    _outputs_on_a_side_branch(git, tmp_path, merged)
    layout = guards.Layout(tmp_path)
    assert not (tmp_path / HELD).exists() and git("status", "--porcelain") == ""

    with pytest.raises(RunStopped, match="amend2_heldout/rows_bge-small"):
        guards.guard_single_run(layout, layout.path(f"{HELD}_second"), False, git)
    with pytest.raises(FileExistsError, match="amend2_heldout/rows_bge-small"):
        amend2_freeze.refuse_existing(amend2_freeze.Sources(tmp_path), True, git)
