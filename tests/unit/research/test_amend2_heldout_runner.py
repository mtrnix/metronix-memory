"""Tests for the held-out runner of Amendment 2 (``docs/research/PROPOSAL.md`` 8.2.10).

Toy data only (``amend2_heldout_toy``): the freeze builder's toy development rerun and
config, toy held-out questions, a fake encoder, a fake dataset loader, a fake git runner and
tmp paths. ``main()`` is only ever called with those fakes; no real question, dataset file,
encoder or repository state is read.
"""

from __future__ import annotations

import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from research.abstention.amendment2 import freeze, verdicts
from research.abstention.amendment2.estimator import Calibration, depth_floor
from research.abstention.amendment2.heldout_pairs import COUNT_FACTORS, count_column
from research.abstention.amendment2.heldout_stats import DevelopmentSide, RunStopped
from research.abstention.amendment2.memories import calibration_pairs
from research.abstention.amendment2.resamples import development_draws
from research.abstention.data.longmemeval import build_corpus
from research.abstention.data.memories import haystack
from research.abstention.embed import BGE_SMALL, MINILM
from research.abstention.experiments import amend2_freeze, amend2_heldout
from research.abstention.experiments import amend2_heldout_guards as guards
from research.abstention.experiments.amend2_dev import ItemTable
from research.abstention.experiments.amend2_freeze import CONFIG_PATH
from research.abstention.experiments.amend2_heldout import OUT_PATH, FirstStepStopped, Scoring
from research.abstention.experiments.amend2_heldout_analysis import analyse_folder
from research.abstention.experiments.amend2_heldout_guards import (
    FREEZE_HELD_PATHS,
    POST_HOC,
    PRE_REGISTERED,
    Layout,
)
from research.abstention.experiments.amend2_heldout_report import render_summary
from research.abstention.experiments.common import (
    REPO_ROOT,
    cell_rng,
    read_csv_gz,
    write_csv_gz,
)
from research.abstention.experiments.step2_analysis import bootstrap_draws, percentile_interval
from tests.unit.research.amend2_freeze_toy import (
    AMENDMENT,
    HELDOUT_LOG_KEY,
    LS_TREE,
    FakeGit,
    ToyScorer,
    toy_scorer,
)
from tests.unit.research.amend2_heldout_toy import (
    DEV,
    FREEZE,
    MARK,
    SMALL_ABSTENTION,
    SMALL_ANSWERABLE,
    CountingEncoder,
    FakeBlob,
    FakeLoader,
    Gate,
    Guarded,
    ToyRepo,
    buildable_raw,
    failure,
    fake_encode,
    heldout_of,
    resealed,
    runner_config,
    runner_git,
    unbuildable_raw,
    write_repo,
)

SMALL = heldout_of(unbuildable_raw())
BIG = heldout_of(buildable_raw())
# h102_abs and h103_abs share the turn "TOYTEXT abs b", an evidence text of both (no
# flagged turn: the whole answer session is evidence), so neither pairs with the other.
ELIGIBLE_PAIRS = len(BIG) * (len(BIG) - 1) - 2
SCORERS = freeze.SCORER_ORDER
LIBRARIES = {"toy": "1"}


# ------------------------------------------------------------------ fixtures


@pytest.fixture(scope="module")
def toy() -> dict[str, ToyScorer]:
    return {name: toy_scorer(freeze.STREAM_KEYS[name]) for name in SCORERS}


@pytest.fixture(scope="module")
def base_config(toy: Mapping[str, ToyScorer], tmp_path_factory: pytest.TempPathFactory) -> Any:
    from tests.unit.research.amend2_freeze_toy import write_tree

    sources = write_tree(tmp_path_factory.mktemp("freeze"), toy)
    return amend2_freeze.build_config(sources, FakeGit())


@pytest.fixture
def small(tmp_path: Path, toy: Mapping[str, ToyScorer], base_config: Any) -> ToyRepo:
    return write_repo(tmp_path / "repo", toy, runner_config(base_config, len(SMALL)), len(SMALL))


@pytest.fixture(scope="module")
def big(
    tmp_path_factory: pytest.TempPathFactory, toy: Mapping[str, ToyScorer], base_config: Any
) -> ToyRepo:
    root = tmp_path_factory.mktemp("big") / "repo"
    return write_repo(root, toy, runner_config(base_config, len(BIG)), len(BIG))


def _loader(raw: list[Any], config: Mapping[str, Any]) -> FakeLoader:
    return FakeLoader(raw, config["dataset"])


def _main(
    repo: ToyRepo,
    argv: list[str],
    *,
    run: FakeGit | None = None,
    blob: FakeBlob | None = None,
    loader: FakeLoader | None = None,
    encode_for: Callable[..., Any] = lambda spec: fake_encode,
) -> FakeLoader:
    found = loader or _loader(unbuildable_raw(), repo.config)
    amend2_heldout.main(
        argv, layout=repo.layout, run=run or runner_git(),
        blob=blob or FakeBlob(repo.config_bytes), loader=found, encode_for=encode_for,
        device="cpu", libraries=lambda: LIBRARIES,
    )  # fmt: skip
    return found


@dataclass(frozen=True)
class BigRun:
    out: Path
    readings: dict[str, Any]
    manifest: dict[str, Any]


@pytest.fixture(scope="module")
def big_checked(big: ToyRepo, tmp_path_factory: pytest.TempPathFactory) -> Any:
    """The development checks of the big toy, made before ``big_run`` writes any score."""
    out = big.layout.path(f"{OUT_PATH}_checks")
    return guards.development_checks(
        big.layout, out, False, runner_git(), FakeBlob(big.config_bytes)
    )


@pytest.fixture(scope="module")
def big_run(big: ToyRepo, big_checked: Any, tmp_path_factory: pytest.TempPathFactory) -> BigRun:
    cache = tmp_path_factory.mktemp("cache")
    loader = _loader(buildable_raw(), big.config)
    _main(big, ["--cache", str(cache)], loader=loader)
    out = big.layout.path(OUT_PATH)
    assert loader.calls == ["s"]
    return BigRun(
        out,
        json.loads((out / "readings.json").read_text()),
        json.loads((out / "manifest.json").read_text()),
    )


def _scoring(cache: Path, encode_for: Callable[..., Any]) -> Scoring:
    return Scoring(
        scorers=amend2_heldout.SCORERS, encode_for=encode_for, cache=cache, device="cpu",
        libraries=lambda: LIBRARIES,
    )  # fmt: skip


# ------------------------------------------------------------------ guards 1 and 2


def test_guard_refuses_tracked_changes() -> None:
    git = runner_git({("status", "--porcelain", "--untracked-files=no"): " M README.md"})

    with pytest.raises(RunStopped, match="tracked changes"):
        guards.guard_clean_tree(git)
    assert git.calls[0] == ("status", "--porcelain", "--untracked-files=no")


def test_guard_refuses_untracked_package_files() -> None:
    git = runner_git({("status", "--porcelain", "--"): "?? research/abstention/extra.py"})

    with pytest.raises(RunStopped, match="extra.py"):
        guards.guard_clean_tree(git)
    assert guards.guard_clean_tree(runner_git()) is None


IMPORTED_OUTSIDE_THE_PACKAGE = (  # code a run imports that lies outside research/abstention
    "benchmarks/longmemeval/scripts",
    "research/__init__.py",
    "benchmarks/__init__.py",
    "benchmarks/longmemeval/__init__.py",
)


@pytest.mark.parametrize(
    "dirty",
    [
        "?? benchmarks/longmemeval/scripts/extra.py",
        " M benchmarks/longmemeval/scripts/dataset.py",
        " M research/__init__.py",
        "?? benchmarks/__init__.py",
        "?? benchmarks/longmemeval/__init__.py",
    ],
)
def test_guard_refuses_changed_or_untracked_files_imported_outside_the_package(dirty: str) -> None:
    status = ("status", "--porcelain", "--", *IMPORTED_OUTSIDE_THE_PACKAGE)
    git = runner_git({status: dirty})

    with pytest.raises(RunStopped, match=f"guard 1: .*\n{re.escape(dirty)}"):
        guards.guard_clean_tree(git)
    assert status in git.calls


def test_freeze_commit_is_the_last_commit_changing_the_config_and_must_hold_the_runner() -> None:
    git = runner_git()

    commit = guards.freeze_commit(git)

    assert commit == FREEZE
    assert git.calls[0] == ("log", "-1", "--format=%H", "--", CONFIG_PATH)
    held = {call[2] for call in git.calls if call[:2] == ("cat-file", "-e")}
    assert held == {f"{FREEZE}:{path}" for path in FREEZE_HELD_PATHS}
    assert "research/abstention/experiments/amend2_heldout.py" in FREEZE_HELD_PATHS
    assert "research/abstention/experiments/amend2_heldout_guards.py" in FREEZE_HELD_PATHS
    assert "tests/unit/research/test_amend2_heldout_runner.py" in FREEZE_HELD_PATHS
    assert "tests/unit/research/test_amend2_heldout_readings.py" in FREEZE_HELD_PATHS
    runner = f"{FREEZE}:research/abstention/experiments/amend2_heldout.py"
    missing = runner_git({("cat-file", "-e", runner): failure("cat-file")})
    with pytest.raises(RunStopped, match="amend2_heldout.py"):
        guards.freeze_commit(missing)


@pytest.mark.parametrize("commit", [AMENDMENT, FREEZE])
def test_guard_refuses_when_the_freeze_or_amendment_commit_is_not_an_ancestor(
    commit: str,
) -> None:
    git = runner_git({("merge-base", "--is-ancestor", commit): failure("merge-base")})

    with pytest.raises(RunStopped, match="ancestor"):
        guards.guard_ancestors(AMENDMENT, FREEZE, git)
    assert guards.guard_ancestors(AMENDMENT, FREEZE, runner_git()) is None


# ------------------------------------------------------------------ guard 3


def test_guard_refuses_a_config_whose_seal_differs_or_whose_bytes_differ_from_the_freeze_blob(
    small: ToyRepo,
) -> None:
    raw = small.config_bytes
    unsealed = json.loads(raw)
    unsealed["constants"]["gap_k"] = 21  # changed without sealing again
    changed = json.dumps(unsealed).encode()

    assert guards.guard_config(raw, FREEZE, small.layout, FakeBlob(raw)) == small.config
    with pytest.raises(RunStopped, match="freeze blob"):
        guards.guard_config(raw + b" ", FREEZE, small.layout, FakeBlob(raw))
    with pytest.raises(RunStopped, match="seal"):
        guards.guard_config(changed, FREEZE, small.layout, FakeBlob(changed))


def test_runner_parser_has_no_config_option() -> None:
    parser = amend2_heldout.build_parser()

    options = {option for action in parser._actions for option in action.option_strings}
    assert options == {"-h", "--help", "--out", "--cache", "--post-hoc"}
    with pytest.raises(SystemExit):
        parser.parse_args(["--config", "other.json"])


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("seeds", "bootstrap_resamples"), 41),
        (("constants", "stream_keys", "minilm"), "bge-small"),
        (("bands", "frr_component", "0.05"), ["0.025", "0.08"]),
        (("scorers", "minilm", "spec", "max_seq_length"), 512),
        (("scorers", "bm25", "k1"), 1.5),
    ],
)
def test_guard_refuses_when_a_code_constant_differs_from_the_config(
    small: ToyRepo, path: tuple[str, ...], value: object
) -> None:
    config = resealed(small.config, path, value)
    raw = json.dumps(config).encode()

    with pytest.raises(RunStopped, match="differs from the code"):
        guards.guard_config(raw, FREEZE, small.layout, FakeBlob(raw))


def test_guard_refuses_when_a_calibration_file_hash_differs(small: ToyRepo) -> None:
    path = small.layout.path(small.config["scorers"]["e5-base"]["calibration_pairs"]["path"])
    rows = read_csv_gz(path)
    write_csv_gz(path, [*rows[1:], rows[0]])  # same rows, another order: other bytes

    with pytest.raises(RunStopped, match="calibration_pairs_e5-base"):
        guards.guard_config(small.config_bytes, FREEZE, small.layout, FakeBlob(small.config_bytes))


def test_guard_refuses_when_a_draw_digest_differs(small: ToyRepo) -> None:
    other = freeze.draw_digests("minilm", len(DEV), len(SMALL) + 1)["bootstrap"]
    config = resealed(small.config, ("draw_digests", "minilm", "bootstrap"), other)
    raw = json.dumps(config).encode()

    with pytest.raises(RunStopped, match="draw digests"):
        guards.guard_config(raw, FREEZE, small.layout, FakeBlob(raw))


def _calibrations(repo: ToyRepo) -> dict[str, Any]:
    dev = sorted(DEV)
    return guards.load_calibrations(repo.config, dev, repo.layout)


def test_frozen_numbers_and_gate_recompute_from_the_development_files(small: ToyRepo) -> None:
    guards.guard_frozen(small.config, _calibrations(small), small.layout)


@pytest.mark.parametrize(
    ("path", "match"),
    [
        (("scorers", "minilm", "frozen", "c", "0.05", "100"), "frozen value"),
        (("scorers", "e5-base", "gate_cross_fit", "pooled", "10x", "fires"), "gate"),
    ],
)
def test_guard_stops_when_a_frozen_number_differs_from_its_recomputation(
    small: ToyRepo, path: tuple[str, ...], match: str
) -> None:
    node: Any = small.config
    for key in path:
        node = node[key]
    changed = resealed(small.config, path, node + 1)

    with pytest.raises(RunStopped, match=match):
        guards.guard_frozen(changed, _calibrations(small), small.layout)


def test_guard_stops_when_a_development_rows_file_hash_differs(small: ToyRepo) -> None:
    path = small.layout.path(small.config["scorers"]["bm25"]["development_rows"]["path"])
    rows = read_csv_gz(path)
    write_csv_gz(path, [*rows[1:], rows[0]])  # same rows, another order: other bytes

    with pytest.raises(RunStopped, match="rows_bm25"):
        guards.guard_frozen(small.config, _calibrations(small), small.layout)


# ------------------------------------------------------------------ the order of main()


def _no_side(*args: Any, **kwargs: Any) -> DevelopmentSide:
    resamples = 2
    return DevelopmentSide(
        draws=np.zeros((resamples, len(DEV)), dtype=np.intp), alphas=(0.05, 0.10),
        taus=np.ones((resamples, 2, 5)), predictions=np.zeros((resamples, 2, 4)),
        guard_failures=1, max_rows_last_stored_above=1, max_rows_d_not_below_other_items=0,
    )  # fmt: skip


def _differs(*args: Any) -> None:
    raise ValueError("a frozen value differs from its recomputation")


def _t_low_moved(repo: ToyRepo) -> dict[str, Any]:
    t_low = repo.config["scorers"]["bge-small"]["stored_depth"]["t_low"]
    moved = float(np.nextafter(t_low, 1.0))
    return resealed(repo.config, ("scorers", "bge-small", "stored_depth", "t_low"), moved)


FAILURES: dict[str, Callable[[ToyRepo, pytest.MonkeyPatch], dict[str, Any]]] = {
    "guard 1, tracked change": lambda repo, mp: {
        "run": runner_git({("status", "--porcelain", "--untracked-files=no"): " M x.py"})
    },
    "guard 1, untracked package file": lambda repo, mp: {
        "run": runner_git({("status", "--porcelain", "--"): "?? research/abstention/x.py"})
    },
    "guard 2, amendment not an ancestor": lambda repo, mp: {
        "run": runner_git({("merge-base", "--is-ancestor", AMENDMENT): failure("merge-base")})
    },
    "guard 2, freeze lacks the runner's tests": lambda repo, mp: {
        "run": runner_git(
            {
                (
                    "cat-file",
                    "-e",
                    f"{FREEZE}:tests/unit/research/test_amend2_heldout_runner.py",
                ): failure("cat-file")
            }
        )
    },  # fmt: skip
    "guard 3, bytes differ from the freeze blob": lambda repo, mp: {
        "blob": FakeBlob(repo.config_bytes + b"\n")
    },
    "code check": lambda repo, mp: {
        "run": runner_git({("ls-tree", "-r", "--full-tree", "HEAD"): LS_TREE.replace("2", "7")})
    },
    "single-run guard": lambda repo, mp: {
        "run": runner_git(
            {
                HELDOUT_LOG_KEY: (
                    "research/abstention/results/amend2_heldout_old/rows_bge-small.csv.gz"
                )
            }
        )
    },
    "resample-use guard": lambda repo, mp: mp.setattr(guards, "development_side", _no_side) or {},
    "frozen-number recheck": lambda repo, mp: mp.setattr(guards, "recheck_frozen", _differs) or {},
}


@pytest.mark.parametrize("name", sorted(FAILURES))
def test_dataset_is_not_loaded_when_any_development_only_guard_fails(
    name: str, small: ToyRepo, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    built: list[object] = []
    monkeypatch.setattr(amend2_heldout, "build_corpus", lambda *a: built.append(a))
    loader = _loader(unbuildable_raw(), small.config)
    fakes = FAILURES[name](small, monkeypatch)

    with pytest.raises(RunStopped):
        _main(small, ["--cache", str(tmp_path / "cache")], loader=loader, **fakes)

    assert loader.calls == []
    assert built == []
    assert not small.layout.path(OUT_PATH).exists()


def test_guard_5_failure_stops_before_the_dataset_is_loaded(
    small: ToyRepo, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = _t_low_moved(small)
    repo = write_repo(small.layout.root, {}, config, len(SMALL))
    loader = _loader(unbuildable_raw(), config)

    with pytest.raises(RunStopped, match="guard 5"):
        _main(repo, ["--cache", str(tmp_path / "cache")], loader=loader)
    assert loader.calls == []


def test_dataset_is_loaded_once_after_every_development_only_guard_passes(
    small: ToyRepo, tmp_path: Path
) -> None:
    loader = _loader(unbuildable_raw(), small.config)

    with pytest.raises(FirstStepStopped):
        _main(small, ["--cache", str(tmp_path / "cache")], loader=loader)

    assert loader.calls == ["s"]


def test_no_heldout_corpus_is_built_when_guard_depth_stops(
    small: ToyRepo, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = _t_low_moved(small)
    repo = write_repo(small.layout.root, {}, config, len(SMALL))
    built: list[object] = []
    monkeypatch.setattr(amend2_heldout, "build_corpus", lambda *a: built.append(a))
    loader = _loader(unbuildable_raw(), config)

    with pytest.raises(RunStopped, match="guard 5"):
        _main(repo, ["--cache", str(tmp_path / "cache")], loader=loader)

    assert built == [] and loader.calls == []


def test_a_guard_failure_at_a_refitted_use_stops_before_the_dataset_is_opened(
    small: ToyRepo, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(guards, "development_side", _no_side)
    loader = _loader(unbuildable_raw(), small.config)

    with pytest.raises(RunStopped, match="refitted resample uses"):
        _main(small, ["--cache", str(tmp_path / "cache")], loader=loader)
    assert loader.calls == []


def test_out_must_be_an_amend2_heldout_folder_under_results(small: ToyRepo) -> None:
    git = runner_git()

    with pytest.raises(ValueError, match="amend2_heldout"):
        _main(small, ["--out", str(small.layout.root / "elsewhere")], run=git)
    assert git.calls == []


def test_out_must_not_be_named_like_a_partial_folder(tmp_path: Path) -> None:
    layout = Layout(tmp_path)

    with pytest.raises(ValueError, match="amend2_heldout"):
        amend2_heldout.checked_out(layout.path(f"{OUT_PATH}.partial"), layout)
    found = amend2_heldout.checked_out(layout.path(f"{OUT_PATH}_b"), layout)
    assert found == layout.path(f"{OUT_PATH}_b")


def test_runner_refuses_to_overwrite_existing_outputs(small: ToyRepo) -> None:
    out = small.layout.path(OUT_PATH)
    out.mkdir(parents=True)
    git = runner_git()
    loader = _loader(unbuildable_raw(), small.config)

    with pytest.raises(FileExistsError):
        _main(small, [], run=git, loader=loader)
    assert git.calls == [] and loader.calls == []


# ------------------------------------------------------------------ guard 4 and guard 5


def test_heldout_ids_are_the_sorted_complement_and_must_number_the_expected_count() -> None:
    every = ["q3", "d1", "q1", "d0", "q2"]

    found = amend2_heldout.heldout_ids(every, ("d0", "d1"), expected=3, development=2)

    assert found == ("q1", "q2", "q3")
    with pytest.raises(RunStopped, match="3 held-out ids, not 4"):
        amend2_heldout.heldout_ids(every, ("d0", "d1"), expected=4, development=2)
    with pytest.raises(RunStopped, match="development list"):
        amend2_heldout.heldout_ids(every, ("d0", "d1"), expected=3, development=3)
    with pytest.raises(RunStopped, match="not in the dataset"):
        amend2_heldout.heldout_ids(every, ("d0", "d9"), expected=3, development=2)
    with pytest.raises(RunStopped, match="twice"):
        amend2_heldout.heldout_ids([*every, "q1"], ("d0", "d1"), expected=3, development=2)


def _calibrations(repo: ToyRepo) -> dict[str, Calibration]:
    return guards.load_calibrations(repo.config, DEV, repo.layout)


def test_guard_depth_passes_on_the_frozen_calibration(small: ToyRepo) -> None:
    assert guards.guard_depth(small.config, _calibrations(small)) is None


def test_guard_depth_stops_when_recomputed_t_low_differs_from_the_freeze(small: ToyRepo) -> None:
    config = _t_low_moved(small)

    with pytest.raises(RunStopped, match="guard 5 .bge-small.*differs from its recomputation"):
        guards.guard_depth(config, _calibrations(small))


def test_guard_depth_stops_when_a_last_stored_score_is_above_t_low(small: ToyRepo) -> None:
    cal = _calibrations(small)["minilm"]
    depth = small.config["scorers"]["minilm"]["stored_depth"]
    top = cal.top.copy()
    row = int(np.argmax(top[:, -2] > depth["t_low"]))
    assert top[row, -2] > depth["t_low"]
    top[row, -1] = top[row, -2]
    raised = Calibration(query_id=cal.query_id, n0=cal.n0, top=top)

    with pytest.raises(RunStopped, match="last stored score"):
        guards.guard_depth(small.config, {**_calibrations(small), "minilm": raised})


def _wide_calibration() -> Calibration:
    """40 questions of 5 pairs: unlike the 4-question toy, 2,000 draws do not reach every
    multiset, so the stream key changes ``t_low``."""
    rng = np.random.default_rng(20261206)
    questions = [f"w{q:02d}" for q in range(40) for _ in range(5)]
    top = np.sort(rng.normal(0.5, 0.1, (len(questions), 21)), axis=1)[:, ::-1]
    return Calibration(query_id=np.array(questions), n0=np.full(len(questions), 30), top=top)


def test_guard_depth_draws_with_the_scorer_keys_recorded_in_the_freeze() -> None:
    cal = _wide_calibration()
    keys = {name: freeze.STREAM_KEYS[name] for name in SCORERS}
    depth = {name: {"stored_depth": freeze.depth_reading(cal, keys[name])} for name in SCORERS}
    config = {"constants": {"stream_keys": keys}, "scorers": depth}
    other = {"constants": {"stream_keys": {**keys, "bge-small": "other-key"}}, "scorers": depth}
    floor = depth_floor(cal, development_draws("other-key", len(cal.questions)))
    assert floor != depth["bge-small"]["stored_depth"]["t_low"]

    assert guards.guard_depth(config, {name: cal for name in SCORERS}) is None
    with pytest.raises(RunStopped, match="guard 5 .bge-small.*differs from its recomputation"):
        guards.guard_depth(other, {name: cal for name in SCORERS})


def test_load_calibrations_refuses_questions_other_than_the_development_ids(
    small: ToyRepo,
) -> None:
    with pytest.raises(RunStopped, match="development ids"):
        guards.load_calibrations(small.config, (*DEV[:3], "d9"), small.layout)


def test_development_ids_mismatch_raises_under_python_O() -> None:  # noqa: N802 - design 10, 9f
    program = textwrap.dedent(
        """
        import sys
        from research.abstention.amendment2.heldout_stats import RunStopped
        from research.abstention.experiments import amend2_heldout as runner

        if sys.flags.optimize != 1:
            raise SystemExit("not run with -O")
        raw = [{"question_id": q, "question_type": "t"} for q in ("a", "b")]
        for check in (
            lambda: runner.check_development_ids(raw, ("zzz",)),
            lambda: runner.heldout_ids(["a", "b"], ("a",), expected=2, development=1),
        ):
            try:
                check()
            except RunStopped:
                continue
            raise SystemExit("no stop under -O")
        """
    )
    environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}

    result = subprocess.run(
        [sys.executable, "-O", "-c", program], cwd=REPO_ROOT, env=environment,
        capture_output=True, text=True, check=False,
    )  # fmt: skip

    assert result.returncode == 0, result.stderr + result.stdout


# ------------------------------------------------------------------ the dataset and first step


def test_no_heldout_entry_is_read_before_the_complement_check(
    small: ToyRepo, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    gate = Gate()
    loader = FakeLoader([Guarded(e, gate) for e in unbuildable_raw()], small.config["dataset"])
    real = amend2_heldout.heldout_ids

    def opening(*args: Any, **kwargs: Any) -> tuple[str, ...]:
        found = real(*args, **kwargs)
        gate.open = True
        return found

    monkeypatch.setattr(amend2_heldout, "heldout_ids", opening)

    with pytest.raises(FirstStepStopped):
        _main(small, ["--cache", str(tmp_path / "cache")], loader=loader)

    assert gate.open is True
    assert gate.early == []
    assert loader.calls == ["s"]


def test_first_step_lists_every_unbuildable_memory_and_stops_before_any_score(
    small: ToyRepo, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    encoder = CountingEncoder()
    scored: list[str] = []
    monkeypatch.setattr(amend2_heldout, "score_scorer", lambda name, *a: scored.append(name))

    with pytest.raises(FirstStepStopped, match="cannot be built"):
        _main(small, ["--cache", str(tmp_path / "cache")], encode_for=encoder)

    out = small.layout.path(OUT_PATH)
    manifest = json.loads((out / "manifest.json").read_text())
    unbuildable = manifest["first_step"]["chains"]["unbuildable"]
    first, *others = SMALL_ANSWERABLE
    abstention = SMALL_ABSTENTION
    expected = {f"I-a {first}:"}  # 4 eligible foreign haystacks: one entry for its I-a
    for query in (*others, abstention):
        expected |= {f"I-a {query}/{target}:" for target in SMALL if target != query}
    expected |= {f"III {q}/{q}:" for q in SMALL_ANSWERABLE}
    expected |= {f"II-a {abstention}/{abstention}:"}
    assert len(unbuildable) == len(expected) == 1 + 5 * 5 + 6
    assert {text[: text.index(":") + 1] for text in unbuildable} == expected
    assert next(t for t in unbuildable if t.startswith(f"I-a {first}:")).endswith(
        "only 4 eligible foreign haystacks"
    )
    assert manifest["stopped"] == "first step"
    assert encoder.specs == [] and scored == []
    assert sorted(p.name for p in out.iterdir()) == ["manifest.json", "state.json"]
    assert not amend2_heldout.partial_dir(out).exists()


def test_first_step_records_section3_chain_counts_and_shared_sessions(big_run: BigRun) -> None:
    first = big_run.manifest["first_step"]

    assert first["section3"] == {
        "questions": len(BIG),
        "unflagged": ["h102_abs", "h103_abs"],
        "all_unflagged_are_abstention": True,
    }
    counts = first["chains"]["counts"]
    for size in ("N0", "3x", "10x", "30x", "100x"):
        assert counts[f"I-a {size}"] == 5 * len(BIG)
        assert counts[f"III {size}"] == 102 and counts[f"II-a {size}"] == 2
    assert counts["I-b N0"] == 102
    assert first["chains"]["unbuildable"] == []
    assert first["chains"]["heldout_pairs"] == ELIGIBLE_PAIRS
    assert first["shared_sessions_with_development"] == 1


def test_first_step_counts_differing_from_expected_are_recorded_not_a_stop(
    big_run: BigRun,
) -> None:
    counts = big_run.manifest["first_step"]["counts"]

    assert counts["expected"] == dict(freeze.EXPECTED_COUNTS)
    assert counts["observed"]["heldout_questions"] == len(BIG)
    assert counts["observed"]["ia_rows_per_size"]["100x"] == 5 * len(BIG)
    assert counts["differing"] == sorted(freeze.EXPECTED_COUNTS)
    assert (big_run.out / "readings.json").exists()


# ------------------------------------------------------------------ the scoring pass


def test_one_pass_writes_rows_and_heldout_pairs_for_every_scorer(big_run: BigRun) -> None:
    memories = read_csv_gz(big_run.out / "memories.csv.gz")
    rows_per_question = {"answerable": 5 * 5 + 1 + 5, "abstention": 5 * 5 + 5}

    assert (
        len(memories)
        == 102 * rows_per_question["answerable"] + 2 * rows_per_question["abstention"]
    )
    for name in SCORERS:
        rows = read_csv_gz(big_run.out / f"rows_{name}.csv.gz")
        pairs = read_csv_gz(big_run.out / f"heldout_pairs_{name}.csv.gz")
        assert [(r["category"], r["size"], r["query_id"], r["haystack_id"]) for r in rows] == [
            (m["category"], m["size"], m["query_id"], m["haystack_id"]) for m in memories
        ]
        assert len(pairs) == ELIGIBLE_PAIRS
    assert set(big_run.manifest["scoring"]) == set(SCORERS)
    assert big_run.manifest["scoring"]["bm25"]["n"] > 0


def test_heldout_pairs_hold_s01_s02_items_sha_and_ten_counts(
    big_run: BigRun, big: ToyRepo
) -> None:
    pairs = read_csv_gz(big_run.out / "heldout_pairs_bge-small.csv.gz")
    columns = [count_column(a, m) for a in ("0.05", "0.1") for m in COUNT_FACTORS]
    raw = [e for e in buildable_raw() if e["question_id"] in BIG]
    corpus = build_corpus(raw, frozenset(BIG))
    frozen_c = big.config["scorers"]["bge-small"]["frozen"]["c"]
    table = ItemTable.build(corpus)  # the scorer's arithmetic: every item, then the pair's rows
    items = fake_encode(list(table.texts)).astype(np.float64)

    assert list(pairs[0]) == ["query_id", "haystack_id", "s01", "s02", "items", "memory_sha",
                              *columns]  # fmt: skip
    expected_pairs = [(q, h) for q, h, _ in calibration_pairs(corpus, BIG)]
    assert [(p["query_id"], p["haystack_id"]) for p in pairs] == expected_pairs
    for pair in (pairs[0], pairs[len(pairs) // 2], pairs[-1]):
        texts = haystack(corpus, pair["haystack_id"])
        query = BGE_SMALL.query_prefix + corpus.questions[pair["query_id"]].text
        every = items @ fake_encode([query])[0].astype(np.float64)
        scores = every[[table.row[text] for text in texts]]
        ranked = np.sort(scores)[::-1]
        assert (float(pair["s01"]), float(pair["s02"])) == (ranked[0], ranked[1])
        assert int(pair["items"]) == len(texts)
        for a in ("0.05", "0.1"):
            for m in COUNT_FACTORS:
                above = int(np.count_nonzero(scores > frozen_c[a][str(m)]))
                assert int(pair[count_column(a, m)]) == above


def test_outputs_hold_no_item_text(big_run: BigRun) -> None:
    files = sorted(p for p in big_run.out.rglob("*") if p.is_file())

    assert {p.name for p in files} >= {"manifest.json", "readings.json", "versions.json",
                                       "SUMMARY.md", "memories.csv.gz"}  # fmt: skip
    for path in files:
        data = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
        assert MARK.encode() not in data, path.name
        assert b"User: " not in data and b"Assistant: " not in data, path.name


# ------------------------------------------------------------------ resume


def _crashed(big_checked: Any, big: ToyRepo, out: Path, fail_on: Any, cache: Path) -> None:
    loader = _loader(buildable_raw(), big.config)
    with pytest.raises(RuntimeError, match="toy crash"):
        amend2_heldout.run_heldout(
            big_checked, loader, out, _scoring(cache, CountingEncoder(fail_on=fail_on)),
            big.layout, runner_git(),
        )  # fmt: skip


def test_resume_reuses_finished_files_after_a_docs_commit_and_refuses_after_a_code_change(
    big_checked: Any, big: ToyRepo, tmp_path: Path
) -> None:
    out, cache = tmp_path / "results" / "amend2_heldout", tmp_path / "cache"
    _crashed(big_checked, big, out, MINILM, cache)
    partial = amend2_heldout.partial_dir(out)
    finished = (partial / "rows_bge-small.csv.gz").read_bytes()
    state = json.loads((partial / "state.json").read_text())
    assert set(state["scoring"]) == {"bge-small"}
    changed = replace(big_checked, code_digest="0" * 64)
    with pytest.raises(RunStopped, match="resume refused"):
        amend2_heldout.run_heldout(
            changed, _loader(buildable_raw(), big.config), out,
            _scoring(cache, CountingEncoder()), big.layout, runner_git(),
        )  # fmt: skip
    encoder = CountingEncoder()
    docs_commit = runner_git({("rev-parse", "HEAD"): "9" * 40})

    amend2_heldout.run_heldout(
        big_checked, _loader(buildable_raw(), big.config), out, _scoring(cache, encoder),
        big.layout, docs_commit,
    )  # fmt: skip

    assert BGE_SMALL not in encoder.specs and MINILM in encoder.specs
    assert (out / "rows_bge-small.csv.gz").read_bytes() == finished
    assert not partial.exists() and (out / "readings.json").exists()
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["git"]["commit"] == "9" * 40
    assert manifest["scoring"]["bge-small"] == state["scoring"]["bge-small"]


def test_resume_rescores_a_finished_file_whose_bytes_changed_after_its_hash_was_recorded(
    big_checked: Any, big: ToyRepo, tmp_path: Path
) -> None:
    out, cache = tmp_path / "results" / "amend2_heldout", tmp_path / "cache"
    _crashed(big_checked, big, out, MINILM, cache)
    partial = amend2_heldout.partial_dir(out)
    path = partial / "rows_bge-small.csv.gz"
    recorded = json.loads((partial / "state.json").read_text())["files"][path.name]
    rows = read_csv_gz(path)
    write_csv_gz(path, rows[::-1])  # other bytes than the ones the state recorded
    assert amend2_freeze.file_sha256(path) != recorded
    encoder = CountingEncoder()

    amend2_heldout.run_heldout(
        big_checked, _loader(buildable_raw(), big.config), out, _scoring(cache, encoder),
        big.layout, runner_git(),
    )  # fmt: skip

    assert BGE_SMALL in encoder.specs
    assert read_csv_gz(out / path.name) == rows


def test_state_and_each_scorer_record_device_libraries_and_cache(
    big_checked: Any, big: ToyRepo, tmp_path: Path
) -> None:
    out, cache = tmp_path / "results" / "amend2_heldout", tmp_path / "cache"
    _crashed(big_checked, big, out, MINILM, cache)
    state = json.loads((amend2_heldout.partial_dir(out) / "state.json").read_text())

    expected = {"device": "cpu", "libraries": dict(LIBRARIES), "cache": str(cache.resolve())}
    assert state["environment"] == expected
    assert state["scoring"]["bge-small"]["environment"] == expected
    assert state["scoring"]["bge-small"]["cache_keys_after"] > 0


@pytest.mark.parametrize(
    "changed",
    [
        {"device": "mps"},
        {"libraries": lambda: {**LIBRARIES, "torch": "0.0.0"}},
        {"cache": "elsewhere"},
    ],
    ids=["device", "libraries", "cache"],
)
def test_resume_is_refused_when_the_environment_differs(
    big_checked: Any, big: ToyRepo, tmp_path: Path, changed: dict[str, Any]
) -> None:
    out, cache = tmp_path / "results" / "amend2_heldout", tmp_path / "cache"
    _crashed(big_checked, big, out, MINILM, cache)
    if changed.get("cache") == "elsewhere":
        changed = {"cache": tmp_path / "other_cache"}
    scoring = replace(_scoring(cache, CountingEncoder()), **changed)

    with pytest.raises(RunStopped, match="resume refused.*environment"):
        amend2_heldout.run_heldout(
            big_checked, _loader(buildable_raw(), big.config), out, scoring, big.layout,
            runner_git(),
        )  # fmt: skip


def test_resume_is_refused_when_a_finished_scorer_s_cache_changed(
    big_checked: Any, big: ToyRepo, tmp_path: Path
) -> None:
    out, cache = tmp_path / "results" / "amend2_heldout", tmp_path / "cache"
    _crashed(big_checked, big, out, MINILM, cache)
    shutil.rmtree(cache / BGE_SMALL.cache_name)

    with pytest.raises(RunStopped, match="resume refused.*bge-small.*cache"):
        amend2_heldout.run_heldout(
            big_checked, _loader(buildable_raw(), big.config), out,
            _scoring(cache, CountingEncoder()), big.layout, runner_git(),
        )  # fmt: skip


def test_refused_resume_keeps_the_partial_folder_and_it_counts_as_an_earlier_output(
    big_checked: Any, big: ToyRepo, tmp_path: Path
) -> None:
    out, cache = tmp_path / OUT_PATH, tmp_path / "cache"
    _crashed(big_checked, big, out, BGE_SMALL, cache)
    partial = amend2_heldout.partial_dir(out)
    before = sorted(p.name for p in partial.iterdir())

    with pytest.raises(RunStopped, match="kept"):
        amend2_heldout.run_heldout(
            replace(big_checked, config_sha256="1" * 64), _loader(buildable_raw(), big.config),
            out, _scoring(cache, CountingEncoder()), big.layout, runner_git(),
        )  # fmt: skip

    assert sorted(p.name for p in partial.iterdir()) == before == ["memories.csv.gz",
                                                                   "state.json"]  # fmt: skip
    assert not out.exists()
    layout = Layout(tmp_path)
    with pytest.raises(RunStopped, match=r"amend2_heldout\.partial/memories\.csv\.gz"):
        guards.guard_single_run(layout, layout.path(f"{OUT_PATH}_second"), False, runner_git())


# ------------------------------------------------------------------ code check, single run


def test_changed_code_digest_needs_post_hoc_and_is_labelled_so(small: ToyRepo) -> None:
    changed = runner_git({("ls-tree", "-r", "--full-tree", "HEAD"): LS_TREE.replace("2", "7")})

    assert guards.guard_code(small.config, False, runner_git())[0] == PRE_REGISTERED
    with pytest.raises(RunStopped, match="post-hoc"):
        guards.guard_code(small.config, False, changed)
    label, digest = guards.guard_code(small.config, True, changed)
    assert label == POST_HOC == "post hoc, not pre-registered"
    assert digest != small.config["code"]["digest"]


def test_single_run_guard_refuses_after_heldout_scores_on_disk_or_in_history_unless_post_hoc(
    small: ToyRepo,
) -> None:
    layout, out = small.layout, small.layout.path(OUT_PATH)
    earlier = layout.path("research/abstention/results/amend2_heldout_first/rows_minilm.csv.gz")
    earlier.parent.mkdir(parents=True)
    earlier.write_bytes(b"x")
    history = "research/abstention/results/amend2_heldout/heldout_pairs_bm25.csv.gz"

    with pytest.raises(RunStopped, match="amend2_heldout_first/rows_minilm"):
        guards.guard_single_run(layout, out, False, runner_git())
    earlier.unlink()
    in_history = runner_git({HELDOUT_LOG_KEY: history})
    with pytest.raises(RunStopped, match="heldout_pairs_bm25"):
        guards.guard_single_run(layout, out, False, in_history)
    assert guards.guard_single_run(layout, out, True, in_history) == (history,)
    assert in_history.calls[0][-1] == amend2_freeze.HELDOUT_HISTORY


def test_single_run_guard_allows_a_first_step_stop_folder_and_the_partial_being_resumed(
    small: ToyRepo,
) -> None:
    layout = small.layout
    stopped = layout.path("research/abstention/results/amend2_heldout_stop/manifest.json")
    stopped.parent.mkdir(parents=True)
    stopped.write_text("{}")
    out = layout.path(f"{OUT_PATH}_second")
    resumed = amend2_heldout.partial_dir(out) / "rows_bge-small.csv.gz"
    resumed.parent.mkdir(parents=True)
    resumed.write_bytes(b"x")

    assert guards.guard_single_run(layout, out, False, runner_git()) == ()
    with pytest.raises(RunStopped, match="amend2_heldout_second.partial"):
        guards.guard_single_run(layout, layout.path(OUT_PATH), False, runner_git())


def test_single_run_guard_counts_a_partial_folder_that_crashed_before_its_first_score_file(
    small: ToyRepo,
) -> None:
    layout = small.layout
    out = layout.path(f"{OUT_PATH}_crashed")
    partial = amend2_heldout.partial_dir(out)
    partial.mkdir(parents=True)
    for name in ("state.json", "memories.csv.gz", ".rows_bge-small.csv.gz.tmp"):
        (partial / name).write_bytes(b"x")
    stop = layout.path(f"{OUT_PATH}_stop")
    stop.mkdir()
    for name in ("state.json", "manifest.json"):
        (stop / name).write_text("{}")
    folder = layout.relative(partial)

    with pytest.raises(RunStopped, match="crashed.partial/.rows_bge-small.csv.gz.tmp"):
        guards.guard_single_run(layout, layout.path(OUT_PATH), False, runner_git())
    present = guards.guard_single_run(layout, layout.path(OUT_PATH), True, runner_git())
    assert present == (f"{folder}/.rows_bge-small.csv.gz.tmp", f"{folder}/memories.csv.gz")
    assert guards.guard_single_run(layout, out, False, runner_git()) == ()  # the resumed one


# ------------------------------------------------------------------ readings


def _ia(rows: list[dict[str, str]], category: str, size: str) -> list[dict[str, str]]:
    return [r for r in rows if (r["category"], r["size"]) == (category, size)]


def test_readings_are_computed_from_the_rows_read_back_from_disk(
    big_run: BigRun, big_checked: Any, big: ToyRepo, tmp_path: Path
) -> None:
    folder = tmp_path / "copy"
    shutil.copytree(big_run.out, folder)
    path = folder / "rows_bge-small.csv.gz"
    rows = read_csv_gz(path)
    tau = big.config["scorers"]["bge-small"]["frozen"]["c"]["0.05"]["10"]
    index = next(i for i, r in enumerate(rows) if (r["category"], r["size"]) == ("I-a", "10x")
                 and float(r["s01"]) <= tau)  # fmt: skip
    tampered = [dict(r) for r in rows]
    tampered[index]["s01"] = repr(tau + 0.5)
    write_csv_gz(path, tampered)

    readings = analyse_folder(
        folder, big.config, big_checked.calibrations, big_checked.sides, BIG, big.layout.resamples
    )

    before = big_run.readings["scorers"]["bge-small"]["frr_points"]["0.05"]["10x"]
    after = readings["scorers"]["bge-small"]["frr_points"]["0.05"]["10x"]
    assert (after["fires"], after["rows"]) == (before["fires"] + 1, before["rows"])
    tau_100 = big.config["scorers"]["bge-small"]["frozen"]["c"]["0.05"]["100"]
    answer = _ia(rows, "III", "100x")
    fired_false = [
        r for r in answer if float(r["s01"]) > tau_100 and r["top_is_evidence"] == "False"
    ]
    assert fired_false  # a "False" read as true would change the strict rate
    strict = sum(float(r["s01"]) > tau_100 and r["top_is_evidence"] == "True" for r in answer)
    point = readings["scorers"]["bge-small"]["sizes"]["0.05"]["100x"]["strict/C"]["point"]
    assert point == strict / len(answer)


def test_point_rates_and_intervals_match_a_hand_count_over_the_scorer_bootstrap_stream(
    big_run: BigRun, big: ToyRepo
) -> None:
    rows = read_csv_gz(big_run.out / "rows_minilm.csv.gz")
    tau = big.config["scorers"]["minilm"]["frozen"]["c"]["0.05"]["10"]
    null = _ia(rows, "I-a", "10x")
    question = np.array([BIG.index(r["query_id"]) for r in null])
    fired = np.array([float(r["s01"]) > tau for r in null], dtype=np.float64)
    draws = bootstrap_draws(len(BIG), 40, cell_rng("amend2-bootstrap", "minilm"))
    star = []
    for draw in draws:
        weight = np.bincount(draw, minlength=len(BIG))[question].astype(np.float64)
        star.append(float((weight * fired).sum() / weight.sum()))
    low, high = percentile_interval(np.array(star))

    reading = big_run.readings["scorers"]["minilm"]["sizes"]["0.05"]["10x"]["frr/C"]

    assert reading["point"] == fired.sum() / fired.size
    assert reading["ci_low"] == pytest.approx(low, rel=1e-12, abs=1e-15)
    assert reading["ci_high"] == pytest.approx(high, rel=1e-12, abs=1e-15)
    assert reading["interval_kind"] == "conditional on the frozen threshold"


def test_delta_margin_point_is_c_minus_the_margin_matched_to_c_fires_by_hand(
    big_run: BigRun, big: ToyRepo
) -> None:
    rows = read_csv_gz(big_run.out / "rows_bge-small.csv.gz")
    tau = big.config["scorers"]["bge-small"]["frozen"]["c"]["0.05"]["100"]
    null, answer = _ia(rows, "I-a", "100x"), _ia(rows, "III", "100x")
    margins = sorted(float(r["s01"]) - float(r["s02"]) for r in null)
    c_fires = sum(float(r["s01"]) > tau for r in null)
    matched = next(m for m in margins if sum(x > m for x in margins) <= c_fires)

    def strict(fires: Callable[[dict[str, str]], bool]) -> float:
        return sum(fires(r) and r["top_is_evidence"] == "True" for r in answer) / len(answer)

    hand = strict(lambda r: float(r["s01"]) > tau) - strict(
        lambda r: float(r["s01"]) - float(r["s02"]) > matched
    )
    reading = big_run.readings["scorers"]["bge-small"]["comparisons"]["margin/100x"]

    assert reading["point"] == pytest.approx(hand, abs=1e-15)
    assert set(reading) >= {"ci_low", "ci_high", "lower_2_5", "passes", "p_one_sided"}


def test_labels_holm_and_roles_follow_8_2_6(big_run: BigRun) -> None:
    readings = big_run.readings

    assert set(readings["labels"]) == {"claim_a", "claim_b", "replications", "scope"}
    assert readings["labels"] == verdicts.labels(readings["scorers"])
    assert len(readings["holm"]) == 16
    assert {readings["scorers"][n]["role"] for n in SCORERS} == {
        "decides", "replication", "scope"
    }  # fmt: skip
    bm25 = readings["scorers"]["bm25"]
    assert "frr_component" not in bm25 and "sentence" not in bm25
    assert "passes" not in bm25["comparisons"]["margin/10x"]
    assert set(bm25["f4"]) == {"cells", "point_frr", "slope"}  # no "holds" (8.2.14)
    assert "side" not in bm25["u_transfer_n0"]
    bge = readings["scorers"]["bge-small"]
    assert bge["frr_component"]["0.05"]["component"] in {"met", "failed", "not met"}
    assert set(bge["f5"]["0.05"]["sizes"]) == {"3x", "10x", "30x", "100x"}
    assert readings["label"] == PRE_REGISTERED


def test_hub_variant_recomputes_every_reading_that_uses_100x_ia_rows_and_changes_no_label(
    big_run: BigRun, big: ToyRepo
) -> None:
    bge = big_run.readings["scorers"]["bge-small"]
    rows = read_csv_gz(big_run.out / "rows_bge-small.csv.gz")
    tau = big.config["scorers"]["bge-small"]["frozen"]["c"]["0.05"]["100"]
    null = _ia(rows, "I-a", "100x")
    hub = bge["hub"]
    assert hub["above_limit"] is True and hub["share"] > 0.10

    without = bge["without_hub"]

    kept = [r for r in null if not (float(r["s01"]) > tau and r["top_item_sha"] == hub["hub_sha"])]
    assert without["label"] == "without hub rows"
    assert without["rows_dropped"] == len(null) - len(kept) > 0
    point = without["sizes"]["0.05"]["100x"]["frr/C"]["point"]
    assert point == sum(float(r["s01"]) > tau for r in kept) / len(kept)
    assert set(without["sizes"]["0.1"]) == {"100x"}
    assert set(without["comparisons"]) == {"margin/100x", "gap/100x"}
    assert set(without["f4"]["cells"]) == {"100x/0.05", "100x/0.1"}
    assert set(without["f4"]["slope"]) == {"0.05", "0.1"}
    assert set(without["f5"]["0.05"]) == {"100x"}
    assert set(without["procedure_interval"]["0.05"]) == {"C", "U"}
    assert set(without["frr_component"]) == {"0.05", "secondary_0.1"}
    assert (
        big_run.readings["labels"]["claim_a"]["frr_component"]
        == (bge["frr_component"]["0.05"]["component"])
    )


def test_summary_lists_claim_a_and_claim_b_separately_with_no_overall_verdict(
    big_run: BigRun,
) -> None:
    text = (big_run.out / "SUMMARY.md").read_text()
    labels = big_run.readings["labels"]
    lines = text.splitlines()

    label_a, label_b = labels["claim_a"]["label"], labels["claim_b"]["label"]
    claim_a = lines.index(f"- **Claim A, calibration** (bge-small): **{label_a}**")
    claim_b = lines.index(f"- **Claim B, power** (bge-small): **{label_b}**")
    first_table = next(i for i, line in enumerate(lines) if line.startswith("|"))
    assert claim_a < claim_b < first_table
    assert "CONFIRMED" not in text and "overall" not in text.lower().replace("no overall", "")
    for name in ("minilm", "e5-base"):
        replication = labels["replications"][name]
        assert (
            f"- {name}: Claim A {replication['claim_a']}; Claim B {replication['claim_b']}" in text
        )
    assert "- bm25: reported with no label (scope statement, 8.2.6)" in text
    swapped = json.loads(json.dumps(big_run.readings))
    swapped["labels"]["claim_b"]["label"] = "met"
    assert "- **Claim B, power** (bge-small): **met**" in render_summary(swapped, big_run.manifest)


def test_manifest_records_the_run_its_commits_and_the_rerun_environment(
    big_run: BigRun, big: ToyRepo
) -> None:
    manifest = big_run.manifest

    assert manifest["label"] == PRE_REGISTERED
    assert manifest["freeze_commit"] == FREEZE
    assert manifest["amendment_commit"] == big.config["amendment_commit"]
    assert manifest["code_digest"] == big.config["code"]["digest"]
    assert manifest["rerun_environment"] == big.config["rerun"]["environment"]
    assert manifest["heldout_questions"] == len(BIG)
    versions = json.loads((big_run.out / "versions.json").read_text())
    assert versions == {"dataset": big.config["dataset"], "libraries": LIBRARIES}


def test_makefile_runs_the_freeze_builder_and_the_heldout_runner() -> None:
    makefile = (REPO_ROOT / "Makefile").read_text()
    phony = next(line for line in makefile.splitlines() if line.startswith(".PHONY:"))

    assert {"research-amend2-freeze", "research-amend2-heldout"} <= set(phony.split())
    assert (
        "research-amend2-freeze:\n"
        "\t.venv/bin/python -m research.abstention.experiments.amend2_freeze\n"
    ) in makefile
    assert (
        "research-amend2-heldout:\n"
        "\t.venv/bin/python -m research.abstention.experiments.amend2_heldout\n"
    ) in makefile


def test_layout_defaults_are_the_study_s_counts_and_resamples() -> None:
    layout = Layout(REPO_ROOT)

    assert (layout.development_questions, layout.heldout_questions) == (199, 301)
    assert (layout.resamples.bootstrap, layout.resamples.procedure) == (10_000, 2_000)
    assert layout == guards.REPOSITORY == amend2_heldout.REPOSITORY
