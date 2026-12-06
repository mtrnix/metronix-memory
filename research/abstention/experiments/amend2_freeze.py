"""Freeze builder of Amendment 2 (``docs/research/PROPOSAL.md``, Section 8.2.10, Freeze).

    python -m research.abstention.experiments.amend2_freeze [--replace]

Writes ``research/abstention/config/amendment2_frozen.json`` from the committed gate rerun
(8.2.9, Rerun), in this order:

1. refuse an existing config without ``--replace``, and any build once a held-out output
   (``freeze.heldout_scores_present``) exists on disk or on any ref in history (8.2.10,
   "the single held-out run"; U43);
2. every source committed and clean: PROPOSAL.md, PROOFS.md, both development runs, the
   development id list, the package and the dataset loader; every hashed file tracked;
3. the amendment, PROOFS.md and first-run commits, the first run unchanged since ``122ab8a``
   (8.2.9 Rerun step 5; U9, U48);
4. the rerun passed its gate and its equality check (8.2.9 Rerun step 4), and no existing
   package or loader file changed since the rerun's code commit (U47);
5. per scorer, every copied number recomputed from the hashed calibration pairs and
   development rows (``freeze.recheck_frozen``, ``recheck_gate``, ``recheck_depth``);
6. the code digest at HEAD and the draw digests (U44, U45); the sealed config.

Development data only: no held-out question is read and nothing is embedded or scored.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from research.abstention.amendment2.dev_analysis import MemoryRows
from research.abstention.amendment2.estimator import Calibration
from research.abstention.amendment2.freeze import (
    DEVELOPMENT_QUESTIONS,
    HELDOUT_FOLDER_PREFIX,
    RERUN_FILES,
    SCORER_ORDER,
    STREAM_KEYS,
    HashedFile,
    build_freeze,
    check_commit,
    check_commits,
    check_rerun,
    code_digest,
    draw_digests,
    heldout_scores_present,
    recheck_depth,
    recheck_frozen,
    recheck_gate,
    required,
    scorer_entry,
)
from research.abstention.amendment2.heldout_stats import memory_table
from research.abstention.experiments.amend2_dev import CODE_PATHSPEC as PACKAGE_PATHSPEC
from research.abstention.experiments.amend2_dev import SCORERS, _calibration, _git
from research.abstention.experiments.common import REPO_ROOT, read_csv_gz, write_json

GitRunner = Callable[..., str]

CONFIG_PATH = "research/abstention/config/amendment2_frozen.json"
RESULTS_PATH, _, HELDOUT_FOLDER_NAME = HELDOUT_FOLDER_PREFIX.rpartition("/")
RERUN_PATH = f"{RESULTS_PATH}/amend2_dev_rerun"
FIRST_RUN_PATH = f"{RESULTS_PATH}/amend2_dev"
DEV_IDS_PATH = f"{RESULTS_PATH}/step2/dev_question_ids.txt"
PROPOSAL_PATH = "docs/research/PROPOSAL.md"
PROOFS_PATH = "docs/research/PROOFS.md"
PACKAGE_PATH = "research/abstention"
LOADER_PATH = "benchmarks/longmemeval/scripts"
CODE_PATHSPEC = (*PACKAGE_PATHSPEC, LOADER_PATH)
HELDOUT_HISTORY = f":(glob){HELDOUT_FOLDER_PREFIX}*/**"
# Every path under HELDOUT_HISTORY ever committed: on every ref (a side branch counts) and
# with no history simplification (outputs added, deleted and merged away count), U43.
HELDOUT_LOG = ("log", "--all", "--full-history", "--format=", "--name-only", "--", HELDOUT_HISTORY)
COMMITTED_PATHS = (
    PROPOSAL_PATH,
    PROOFS_PATH,
    RERUN_PATH,
    FIRST_RUN_PATH,
    DEV_IDS_PATH,
    PACKAGE_PATH,
    LOADER_PATH,
)
ADDED = "A\t"  # git diff --name-status: an added file


@dataclass(frozen=True)
class Sources:
    """The repository the builder reads and writes, with its fixed layout under ``root``.

    There is no path option: the paths are those of 8.2.10 and 8.2.8. ``development_questions``
    is the size of the development list (199, 8.2.8); tests point ``root`` at a toy tree.
    """

    root: Path
    development_questions: int = DEVELOPMENT_QUESTIONS

    def path(self, relative: str) -> Path:
        return self.root / relative

    def relative(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()


REPOSITORY = Sources(REPO_ROOT)


def last_commit(path: str, run: GitRunner = _git) -> str:
    """The last commit that touched ``path`` (the amendment commit for PROPOSAL.md, U9)."""
    commit = run("log", "-1", "--format=%H", "--", path)
    if not commit:
        raise ValueError(f"no commit touches {path}")
    return check_commit(commit, f"the last commit of {path}")


def check_committed(paths: Sequence[str], run: GitRunner = _git) -> None:
    """Refuse while any of ``paths`` holds a changed or untracked file."""
    dirty = run("status", "--porcelain", "--", *paths)
    if dirty:
        raise RuntimeError(f"commit these before the freeze:\n{dirty}")


def check_tracked(paths: Sequence[str], run: GitRunner = _git) -> None:
    """Refuse unless every file in ``paths`` is tracked, so its hash names committed bytes."""
    tracked = set(run("ls-files", "--", *paths).splitlines())
    missing = [path for path in paths if path not in tracked]
    if missing:
        raise RuntimeError(f"not committed, so not hashed into the freeze: {missing}")


def check_unchanged_since(commit: str, run: GitRunner = _git) -> None:
    """Refuse unless ``commit`` is an ancestor of HEAD and the code since it only adds files.

    The code is the package (results aside) and the dataset loader; a modified, deleted,
    renamed or retyped file means the frozen numbers came from other code (section 0, U47).
    """
    check_commit(commit, "the rerun's code commit")
    try:
        run("merge-base", "--is-ancestor", commit, "HEAD")
    except subprocess.CalledProcessError as error:
        raise RuntimeError(
            f"the rerun's code commit {commit} is not an ancestor of HEAD"
        ) from error
    listing = run("diff", "--name-status", "--no-renames", commit, "HEAD", "--", *CODE_PATHSPEC)
    changed = [
        line for line in listing.splitlines() if line.strip() and not line.startswith(ADDED)
    ]
    if changed:
        raise RuntimeError(f"code changed since the rerun's commit {commit}: {changed}")


def file_sha256(path: Path) -> str:
    """SHA-256 of a file's bytes."""
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def heldout_outputs(sources: Sources, run: GitRunner = _git) -> list[str]:
    """Held-out outputs on disk under ``results`` or in any commit of any ref (``HELDOUT_LOG``)."""
    results = sources.path(RESULTS_PATH)
    folders = (
        sorted(
            p for p in results.iterdir() if p.is_dir() and p.name.startswith(HELDOUT_FOLDER_NAME)
        )
        if results.is_dir()
        else []
    )
    disk = [sources.relative(f) for folder in folders for f in folder.rglob("*") if f.is_file()]
    committed = run(*HELDOUT_LOG).splitlines()
    return heldout_scores_present(disk, committed)


def refuse_existing(sources: Sources, replace: bool, run: GitRunner = _git) -> None:
    """No overwrite without ``--replace``; no build at all once held-out outputs exist (U43).

    A held-out output is any file in an ``amend2_heldout*`` folder but a first step's
    ``state.json`` and ``manifest.json`` (``freeze.heldout_scores_present``).
    """
    config = sources.path(CONFIG_PATH)
    if config.exists() and not replace:
        raise FileExistsError(f"{config} exists; pass --replace to rebuild it")
    present = heldout_outputs(sources, run)
    if present:
        raise FileExistsError(
            f"held-out score outputs exist ({present[:5]}): the freeze is never built or "
            "rebuilt after them (8.2.10, the single held-out run)"
        )


def read_dev_ids(path: Path, expected: int) -> tuple[str, ...]:
    """The sorted development ids of the committed list; exactly ``expected`` distinct ids."""
    ids = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{path} lists an id twice")
    if len(ids) != expected:
        raise ValueError(f"{path} lists {len(ids)} ids; the development split has {expected}")
    return tuple(sorted(ids))


def _read_json(path: Path) -> dict[str, Any]:
    loaded = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError(f"{path} does not hold a JSON object")
    return loaded


def _csv_rows(path: Path) -> list[dict[str, str]]:
    rows = read_csv_gz(path)
    if not rows:
        raise ValueError(f"{path} holds no row")
    return rows


def _hashed_paths() -> list[str]:
    """Every file whose content enters the config."""
    scorer_files = [
        f"{RERUN_PATH}/{kind}_{name}.csv.gz"
        for name in SCORER_ORDER
        for kind in ("calibration_pairs", "rows")
    ]
    rerun_files = [f"{RERUN_PATH}/{name}.json" for name in RERUN_FILES]
    first_run = f"{FIRST_RUN_PATH}/readings.json"
    return [PROPOSAL_PATH, PROOFS_PATH, DEV_IDS_PATH, first_run, *rerun_files, *scorer_files]


def _check_development(
    name: str, cal: Calibration, rows: MemoryRows, dev_ids: tuple[str, ...]
) -> None:
    if cal.questions != dev_ids:
        raise ValueError(f"{name}: the calibration questions are not the development ids")
    outside = sorted(set(rows.query_id.tolist()) - set(dev_ids))
    if outside:
        raise ValueError(
            f"{name}: development rows name questions outside the list: {outside[:5]}"
        )


def _entry(
    name: str, sources: Sources, dev_ids: tuple[str, ...], documents: Mapping[str, Any]
) -> dict[str, Any]:
    """One scorer: read the hashed files, recompute every copied number, build its block."""
    pair_path = f"{RERUN_PATH}/calibration_pairs_{name}.csv.gz"
    rows_path = f"{RERUN_PATH}/rows_{name}.csv.gz"
    cal = _calibration(_csv_rows(sources.path(pair_path)))
    table = memory_table(_csv_rows(sources.path(rows_path)))  # strict "True"/"False" parser
    _check_development(name, cal, table, dev_ids)
    reading = required(documents["readings"], "scorers", name)
    recheck_frozen(cal, table, required(reading, "frozen"))
    recheck_gate(cal, table, required(reading, "gate"))
    recheck_depth(cal, required(reading, "stored_depth"), STREAM_KEYS[name])
    spec = SCORERS[name]
    pair_file = HashedFile(
        pair_path, file_sha256(sources.path(pair_path)), int(cal.query_id.size), len(cal.questions)
    )
    rows_file = HashedFile(
        rows_path,
        file_sha256(sources.path(rows_path)),
        int(table.query_id.size),
        len(set(table.query_id.tolist())),
    )
    bm25 = required(documents["manifest"], "scoring", name) if spec is None else None
    return scorer_entry(name, spec, reading, pair_file, rows_file, bm25)


def _commits(run: GitRunner) -> dict[str, str]:
    commits = {
        "amendment": last_commit(PROPOSAL_PATH, run),
        "proofs": last_commit(PROOFS_PATH, run),
        "first_run": last_commit(FIRST_RUN_PATH, run),
    }
    check_commits(commits)
    return commits


def _rerun_documents(sources: Sources, run: GitRunner) -> dict[str, dict[str, Any]]:
    """The rerun's four JSON files, checked: passed gate and equality check, code unchanged."""
    documents = {
        name: _read_json(sources.path(f"{RERUN_PATH}/{name}.json")) for name in RERUN_FILES
    }
    check_rerun(documents["readings"], documents["manifest"], documents["compare"])
    folders = (required(documents["compare"], "first"), required(documents["compare"], "rerun"))
    if folders != (FIRST_RUN_PATH, RERUN_PATH):
        raise ValueError(f"the equality check compared {folders}, not the two development runs")
    check_unchanged_since(required(documents["manifest"], "git", "commit"), run)
    return documents


def build_config(sources: Sources = REPOSITORY, run: GitRunner = _git) -> dict[str, Any]:
    """Steps 2 to 6 of the module docstring; returns the sealed config, writes nothing."""
    check_committed(COMMITTED_PATHS, run)
    check_tracked(_hashed_paths(), run)
    commits = _commits(run)
    documents = _rerun_documents(sources, run)
    dev_path = sources.path(DEV_IDS_PATH)
    dev_ids = read_dev_ids(dev_path, sources.development_questions)
    entries = {name: _entry(name, sources, dev_ids, documents) for name in SCORER_ORDER}
    head = check_commit(run("rev-parse", "HEAD"), "HEAD")
    tree = run("ls-tree", "-r", "--full-tree", head).splitlines()
    hashes = {name: file_sha256(sources.path(f"{RERUN_PATH}/{name}.json")) for name in RERUN_FILES}
    return build_freeze(
        readings=documents["readings"],
        manifest=documents["manifest"],
        versions=documents["versions"],
        compare=documents["compare"],
        entries=entries,
        file_hashes={
            **hashes,
            "first_run_readings": file_sha256(sources.path(f"{FIRST_RUN_PATH}/readings.json")),
        },
        dev_ids=HashedFile(DEV_IDS_PATH, file_sha256(dev_path), len(dev_ids), len(dev_ids)),
        commits=commits,
        code={"commit": head, "digest": code_digest(tree)},
        digests={name: draw_digests(STREAM_KEYS[name]) for name in SCORER_ORDER},
        rerun_folder=RERUN_PATH,
        first_run_folder=FIRST_RUN_PATH,
    )


def main(
    argv: list[str] | None = None, *, sources: Sources = REPOSITORY, run: GitRunner = _git
) -> None:
    """Build and write the frozen config (8.2.10); development data only."""
    parser = argparse.ArgumentParser(description="Amendment 2 freeze (PROPOSAL.md 8.2.10)")
    parser.add_argument(
        "--replace",
        action="store_true",
        help="rebuild an existing config; refused once any held-out score output exists",
    )
    args = parser.parse_args(argv)
    refuse_existing(sources, args.replace, run)
    write_json(sources.path(CONFIG_PATH), build_config(sources, run))


if __name__ == "__main__":
    main()
