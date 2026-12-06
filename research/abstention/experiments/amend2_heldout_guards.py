"""The development-only guards of the held-out run of Amendment 2 (``docs/research/PROPOSAL.md``
8.2.10, Runner guards).

Everything here runs before the dataset file is opened (design section 7.6): 8.2.10, "Held-out
data are read only after these checks."

- guard 1: "No tracked changes", and no changed or untracked package file (U27) or file
  the run imports outside the package;
- guard 2: "The amendment and freeze commits are ancestors of HEAD." (U8, U9);
- guard 3: "The config hash matches.": the config bytes equal the freeze commit's blob, the
  seal holds, every code constant equals the config, the development files hash as recorded
  and the draw digests are the code's (U10, U32, U44);
- the code digest at HEAD (U30, U45) and the single-run guard (U43);
- guard 5 (gate review of 2026-12-06): ``t_low`` and the stored depth recomputed exactly from
  the frozen development calibration pairs;
- the development side of the procedure draws and the 8.2.3 guards at every refitted resample
  use (U19).

Guard 4, the complement of the development list, needs the dataset file; it is the runner's
(``amend2_heldout.heldout_ids``). Every stop raises ``RunStopped``; no check uses ``assert``.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from research.abstention.amendment2.bm25 import K1, N_REF, STOP_WORDS, B, stop_list_sha
from research.abstention.amendment2.estimator import Calibration
from research.abstention.amendment2.freeze import (
    DEVELOPMENT_QUESTIONS,
    FREEZE_SCHEMA,
    HELDOUT_QUESTIONS,
    SCORER_ORDER,
    bands_record,
    check_commit,
    code_digest,
    constants_record,
    draw_digests,
    first_difference,
    heldout_scores_present,
    recheck_cross_fit,
    recheck_depth,
    recheck_frozen,
    required,
    seeds_record,
    verify_seal,
)
from research.abstention.amendment2.heldout_stats import (
    DevelopmentSide,
    RunStopped,
    development_side,
    guard_resample_uses,
    memory_table,
)
from research.abstention.amendment2.resamples import development_draws
from research.abstention.embed import EncoderSpec
from research.abstention.experiments.amend2_dev import (
    SCORERS,
    _calibration,
    _git,
    ensure_code_committed,
)
from research.abstention.experiments.amend2_freeze import (
    CONFIG_PATH,
    DEV_IDS_PATH,
    HELDOUT_FOLDER_NAME,
    HELDOUT_LOG,
    RESULTS_PATH,
    file_sha256,
    last_commit,
    read_dev_ids,
)
from research.abstention.experiments.amend2_heldout_analysis import Resamples
from research.abstention.experiments.common import REPO_ROOT, read_csv_gz

PRE_REGISTERED = "pre-registered"
POST_HOC = "post hoc, not pre-registered"  # 8.2.10, "a corrected rerun is labelled ..."
PARTIAL_SUFFIX = ".partial"
IMPORTED_OUTSIDE_THE_PACKAGE = (  # what a run imports outside research/abstention (guard 1)
    "benchmarks/longmemeval/scripts",
    "research/__init__.py",
    "benchmarks/__init__.py",
    "benchmarks/longmemeval/__init__.py",
)
FREEZE_HELD_PATHS = (  # what the freeze commit must hold (design 7.1, U8)
    "research/abstention/experiments/amend2_heldout.py",
    "research/abstention/experiments/amend2_heldout_guards.py",
    "research/abstention/experiments/amend2_heldout_analysis.py",
    "research/abstention/experiments/amend2_heldout_report.py",
    "research/abstention/experiments/amend2_freeze.py",
    "research/abstention/amendment2/chains.py",
    "research/abstention/amendment2/heldout_pairs.py",
    "research/abstention/amendment2/heldout_stats.py",
    "research/abstention/amendment2/verdicts.py",
    "research/abstention/amendment2/freeze.py",
    "tests/unit/research/test_amend2_heldout_runner.py",
    "tests/unit/research/test_amend2_heldout_readings.py",
    "tests/unit/research/amend2_heldout_toy.py",
    "tests/unit/research/test_amend2_chains.py",
    "tests/unit/research/test_amend2_heldout_pairs.py",
    "tests/unit/research/test_amend2_heldout_stats.py",
    "tests/unit/research/test_amend2_verdicts.py",
    "tests/unit/research/test_amend2_freeze.py",
    "tests/unit/research/amend2_freeze_toy.py",
)

GitRunner = Callable[..., str]
BlobReader = Callable[[str, str], bytes]


def _git_blob(commit: str, path: str) -> bytes:
    """``git cat-file blob <commit>:<path>``, the committed bytes."""
    completed = subprocess.run(
        ["git", "cat-file", "blob", f"{commit}:{path}"],
        cwd=REPO_ROOT,
        capture_output=True,
        check=True,
    )
    return completed.stdout


@dataclass(frozen=True)
class Layout:
    """The repository the runner reads and writes, under ``root``, and the run's sizes.

    The paths are fixed (8.2.8, 8.2.10; the runner has no ``--config`` option). Tests point
    ``root`` at a toy tree with fewer questions and resamples, under a config sealed for them.
    """

    root: Path
    development_questions: int = DEVELOPMENT_QUESTIONS
    heldout_questions: int = HELDOUT_QUESTIONS
    resamples: Resamples = field(default_factory=Resamples)

    def path(self, relative: str) -> Path:
        return self.root / relative

    def relative(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()


REPOSITORY = Layout(REPO_ROOT)


@dataclass(frozen=True, eq=False)
class Checked:
    """What the development-only guards established, before the dataset file is opened."""

    config: Mapping[str, Any]
    config_sha256: str
    freeze_commit: str
    code_digest: str
    label: str
    earlier_outputs: tuple[str, ...]
    dev_ids: tuple[str, ...]
    calibrations: Mapping[str, Calibration]
    sides: Mapping[str, DevelopmentSide]


# ------------------------------------------------------------------ guards 1 and 2


def guard_clean_tree(run: GitRunner = _git) -> None:
    """Guard 1: "No tracked changes (``git status --porcelain --untracked-files=no``)."

    Also no changed or untracked package file (``amend2_dev.ensure_code_committed``, U27),
    and none at the code a run imports outside the package (the dataset loader, the
    ``__init__.py`` files above it and ``research/__init__.py``): an untracked module could
    be imported.
    """
    tracked = run("status", "--porcelain", "--untracked-files=no")
    if tracked:
        raise RunStopped(f"guard 1: tracked changes (8.2.10):\n{tracked}")
    try:
        ensure_code_committed(run)
    except RuntimeError as error:
        raise RunStopped(f"guard 1: changed or untracked package files (U27):\n{error}") from error
    imported = run("status", "--porcelain", "--", *IMPORTED_OUTSIDE_THE_PACKAGE)
    if imported:
        raise RunStopped(f"guard 1: changed or untracked files the run imports:\n{imported}")


def freeze_commit(run: GitRunner = _git) -> str:
    """The last commit that changed the config (U8); it must hold every file of the run."""
    try:
        commit = last_commit(CONFIG_PATH, run)
    except ValueError as error:
        raise RunStopped(f"guard 2: {error}") from error
    missing = []
    for path in FREEZE_HELD_PATHS:
        try:
            run("cat-file", "-e", f"{commit}:{path}")
        except subprocess.CalledProcessError:
            missing.append(path)
    if missing:
        raise RunStopped(f"guard 2: the freeze commit {commit} does not hold {missing} (U8)")
    return commit


def guard_ancestors(amendment: str, freeze: str, run: GitRunner = _git) -> None:
    """Guard 2: "The amendment and freeze commits are ancestors of HEAD." (U8, U9)"""
    for what, commit in (("amendment", amendment), ("freeze", freeze)):
        try:
            check_commit(commit, f"the {what} commit")
            run("merge-base", "--is-ancestor", commit, "HEAD")
        except (ValueError, subprocess.CalledProcessError) as error:
            raise RunStopped(
                f"guard 2: the {what} commit {commit!r} is not an ancestor of HEAD"
            ) from error


# ------------------------------------------------------------------ guard 3


def _check_freeze_blob(raw_bytes: bytes, freeze: str, blob: BlobReader) -> None:
    try:
        committed = blob(freeze, CONFIG_PATH)
    except subprocess.CalledProcessError as error:
        raise RunStopped(f"guard 3: no {CONFIG_PATH} in the freeze commit {freeze}") from error
    if committed != raw_bytes:
        raise RunStopped(
            f"guard 3: the bytes of {CONFIG_PATH} differ from the freeze blob of {freeze} (U10)"
        )


def _scorer_rule(spec: EncoderSpec | None) -> dict[str, Any]:
    if spec is not None:
        return {"kind": "dense", "spec": asdict(spec), "cache_name": spec.cache_name}
    return {
        "kind": "bm25",
        "stop_list_sha256": stop_list_sha(),
        "k1": K1,
        "b": B,
        "n_ref": N_REF,
        "stop_words": len(STOP_WORDS),
    }


def _code_records(layout: Layout) -> dict[str, Any]:
    """Every value of the config that the code also holds (U32)."""
    seeds = {
        **seeds_record(),
        "bootstrap_resamples": layout.resamples.bootstrap,
        "procedure_resamples": layout.resamples.procedure,
    }
    return {
        "schema": FREEZE_SCHEMA,
        "constants": constants_record(),
        "bands": bands_record(),
        "seeds": seeds,
        "scorers": {name: _scorer_rule(spec) for name, spec in SCORERS.items()},
    }


def _check_code_constants(config: Mapping[str, Any], layout: Layout) -> None:
    expected = _code_records(layout)
    recorded = {key: required(config, key) for key in expected if key != "scorers"}
    rules = {
        name: {key: required(config, "scorers", name, key) for key in rule}
        for name, rule in expected["scorers"].items()
    }
    difference = first_difference({**recorded, "scorers": rules}, expected)
    if difference is not None:
        raise RunStopped(f"guard 3: the config differs from the code at {difference} (U32)")


def _hashed_files(config: Mapping[str, Any]) -> list[tuple[str, str]]:
    """``(path, sha256)`` of the development id list and every calibration pair file."""
    if required(config, "development_ids", "path") != DEV_IDS_PATH:
        raise RunStopped(f"guard 3: the development id list is not {DEV_IDS_PATH}")
    pair_files = [
        (
            str(required(config, "scorers", name, "calibration_pairs", "path")),
            str(required(config, "scorers", name, "calibration_pairs", "sha256")),
        )
        for name in SCORER_ORDER
    ]
    return [(DEV_IDS_PATH, str(required(config, "development_ids", "file_sha256"))), *pair_files]


def _check_file_hashes(config: Mapping[str, Any], layout: Layout) -> None:
    for path, recorded in _hashed_files(config):
        if not path.startswith(f"{RESULTS_PATH}/") or ".." in Path(path).parts:
            raise RunStopped(f"guard 3: {path} is not a committed result file")
        found = file_sha256(layout.path(path))
        if found != recorded:
            raise RunStopped(f"guard 3: {path} hashes to {found}; the config records {recorded}")


def _check_draw_digests(config: Mapping[str, Any], layout: Layout) -> None:
    keys = required(config, "constants", "stream_keys")
    for name in SCORER_ORDER:
        found = draw_digests(keys[name], layout.development_questions, layout.heldout_questions)
        if found != required(config, "draw_digests", name):
            raise RunStopped(f"guard 3: the draw digests of {name} differ from the code's (U44)")


def _parsed(raw_bytes: bytes) -> dict[str, Any]:
    try:
        config = json.loads(raw_bytes)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RunStopped(f"{CONFIG_PATH} is not JSON: {error}") from error
    if not isinstance(config, dict):
        raise RunStopped(f"{CONFIG_PATH} does not hold a JSON object")
    return config


def guard_config(
    raw_bytes: bytes, freeze: str, layout: Layout = REPOSITORY, blob: BlobReader = _git_blob
) -> dict[str, Any]:
    """Guard 3, "The config hash matches." (U10), with the checks of U32 and U44.

    The bytes read from the fixed path equal the freeze commit's blob; the seal holds; every
    code constant, encoder spec and BM25 rule equals the config; the development id list and
    every calibration pair file hash as recorded; the draw digests of 8.2.7 are the code's.
    """
    _check_freeze_blob(raw_bytes, freeze, blob)
    config = _parsed(raw_bytes)
    try:
        verify_seal(config)
        _check_code_constants(config, layout)
        _check_file_hashes(config, layout)
        _check_draw_digests(config, layout)
    except (ValueError, OSError) as error:
        raise RunStopped(f"guard 3: {error}") from error
    return config


# ------------------------------------------------------------------ code check, single run


def guard_code(
    config: Mapping[str, Any], post_hoc: bool, run: GitRunner = _git
) -> tuple[str, str]:
    """The run's label and the code digest at HEAD (U30, U45).

    A digest that differs from the freeze's stops the run unless ``--post-hoc``; a run with
    ``--post-hoc`` is labelled "post hoc, not pre-registered" (8.2.10).
    """
    try:
        digest = code_digest(run("ls-tree", "-r", "--full-tree", "HEAD").splitlines())
        frozen = required(config, "code", "digest")
    except ValueError as error:
        raise RunStopped(f"code check: {error}") from error
    if digest != frozen and not post_hoc:
        raise RunStopped(
            f"code check: the code digest at HEAD {digest} differs from the freeze's {frozen}; "
            "a corrected run needs --post-hoc and is labelled 'post hoc, not pre-registered' "
            "(8.2.10; U30, U45)"
        )
    return (POST_HOC if post_hoc else PRE_REGISTERED), digest


def partial_dir(out: Path) -> Path:
    """``<out>.partial``: where the run works until it finishes."""
    return out.with_name(out.name + PARTIAL_SUFFIX)


def guard_single_run(
    layout: Layout, out: Path, post_hoc: bool, run: GitRunner = _git
) -> tuple[str, ...]:
    """Held-out outputs on disk or on any ref in history stop the run unless ``--post-hoc``
    (U43): every file of an ``amend2_heldout*`` folder but ``state.json`` and
    ``manifest.json`` (``freeze.heldout_scores_present``).

    The partial folder of this run is left out on disk while it is resumed (U29); a folder
    holding only a first-step stop or a crash during the first step has no held-out output
    (8.2.10: "this is not a read of held-out scores").
    """
    committed = run(*HELDOUT_LOG).splitlines()
    results = layout.path(RESULTS_PATH)
    folders = sorted(
        p for p in (results.iterdir() if results.is_dir() else ()) if p.is_dir()
        and p.name.startswith(HELDOUT_FOLDER_NAME)
    )  # fmt: skip
    disk = [layout.relative(f) for d in folders for f in sorted(d.rglob("*")) if f.is_file()]
    partial = partial_dir(out)
    resumed = layout.relative(partial) if partial.is_dir() else None
    present = tuple(heldout_scores_present(disk, committed, resumed))
    if present and not post_hoc:
        raise RunStopped(
            f"held-out score outputs exist ({list(present[:5])}): the run of 8.2.10 is the "
            "single held-out run; a corrected run needs --post-hoc (U43)"
        )
    return present


# ------------------------------------------------------------------ guard 5 and the dev side


def load_calibrations(
    config: Mapping[str, Any], dev_ids: Sequence[str], layout: Layout = REPOSITORY
) -> dict[str, Calibration]:
    """Each scorer's frozen calibration pairs (hashes checked by guard 3); dev ids only."""
    wanted = tuple(sorted(dev_ids))
    calibrations = {}
    for name in SCORER_ORDER:
        path = layout.path(str(required(config, "scorers", name, "calibration_pairs", "path")))
        cal = _calibration(read_csv_gz(path))
        if cal.questions != wanted:
            raise RunStopped(f"{name}: the calibration questions are not the development ids")
        calibrations[name] = cal
    return calibrations


def guard_depth(config: Mapping[str, Any], calibrations: Mapping[str, Calibration]) -> None:
    """Guard 5 (8.2.10, gate review): ``t_low`` exact, every last stored score at or below it.

    ``freeze.recheck_depth`` with the scorer keys recorded in the freeze; development data
    only, before the dataset file is opened (8.2.14).
    """
    keys = required(config, "constants", "stream_keys")
    for name in SCORER_ORDER:
        depth = required(config, "scorers", name, "stored_depth")
        try:
            recheck_depth(calibrations[name], depth, str(keys[name]))
        except ValueError as error:
            raise RunStopped(f"guard 5 ({name}): {error}") from error


def guard_frozen(
    config: Mapping[str, Any], calibrations: Mapping[str, Calibration], layout: Layout = REPOSITORY
) -> None:
    """The frozen numbers and the gate, recomputed from the development files; else a stop.

    The author's freeze review of 2026-12-06: before the dataset is opened, each scorer's
    development rows are checked against their recorded hash, and ``frozen`` and
    ``gate_cross_fit`` must equal their recomputation (``freeze.recheck_frozen``,
    ``recheck_cross_fit``) exactly. Development data only.
    """
    for name in SCORER_ORDER:
        entry = required(config, "scorers", name)
        path = str(required(entry, "development_rows", "path"))
        found = file_sha256(layout.path(path))
        if found != required(entry, "development_rows", "sha256"):
            raise RunStopped(f"{path} hashes to {found}; the config records another hash")
        rows = memory_table(read_csv_gz(layout.path(path)))
        try:
            recheck_frozen(calibrations[name], rows, required(entry, "frozen"))
            recheck_cross_fit(calibrations[name], rows, required(entry, "gate_cross_fit"))
        except ValueError as error:
            raise RunStopped(f"{name}: {error}") from error


def development_sides(
    calibrations: Mapping[str, Calibration], keys: Mapping[str, str], layout: Layout = REPOSITORY
) -> dict[str, DevelopmentSide]:
    """The development side of the procedure draws per scorer (8.2.7; U19)."""
    return {
        name: development_side(
            calibrations[name],
            development_draws(
                keys[name], layout.development_questions, layout.resamples.procedure
            ),
        )
        for name in SCORER_ORDER
    }


def development_checks(
    layout: Layout, out: Path, post_hoc: bool, run: GitRunner = _git, blob: BlobReader = _git_blob
) -> Checked:
    """Every guard that needs development data only, in the order of design 7.6."""
    guard_clean_tree(run)
    raw_bytes = layout.path(CONFIG_PATH).read_bytes()
    commit = freeze_commit(run)
    guard_ancestors(str(_parsed(raw_bytes).get("amendment_commit")), commit, run)
    config = guard_config(raw_bytes, commit, layout, blob)
    label, digest = guard_code(config, post_hoc, run)
    earlier = guard_single_run(layout, out, post_hoc, run)
    try:
        dev = read_dev_ids(layout.path(DEV_IDS_PATH), layout.development_questions)
    except ValueError as error:
        raise RunStopped(str(error)) from error
    calibrations = load_calibrations(config, dev, layout)
    guard_depth(config, calibrations)
    guard_frozen(config, calibrations, layout)
    keys = {name: str(key) for name, key in required(config, "constants", "stream_keys").items()}
    sides = development_sides(calibrations, keys, layout)
    guard_resample_uses(sides)
    return Checked(
        config=config,
        config_sha256=hashlib.sha256(raw_bytes).hexdigest(),
        freeze_commit=commit,
        code_digest=digest,
        label=label,
        earlier_outputs=earlier,
        dev_ids=dev,
        calibrations=calibrations,
        sides=sides,
    )
