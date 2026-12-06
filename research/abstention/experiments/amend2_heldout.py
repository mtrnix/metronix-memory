"""The held-out run of Amendment 2 (``docs/research/PROPOSAL.md``, Section 8.2.10).

    python -m research.abstention.experiments.amend2_heldout [--out DIR] [--cache DIR]
                                                              [--post-hoc]

The single read of held-out LongMemEval in this study (7.2: "The run of Section 8.2.10 is the
only read of held-out LongMemEval in this study"). In this order (8.2.10, Runner guards and
Running it; design section 7.6):

1. development data only: a clean tree and a committed package (guard 1); the amendment and
   freeze commits are ancestors of HEAD (guard 2); the config bytes equal the freeze blob,
   its seal, every code constant, the hashed development files and the draw digests
   (guard 3); the code digest at HEAD (U30, U45); no earlier held-out output (U43);
   ``t_low`` and the stored depth recomputed exactly (guard 5); the 8.2.3 guards at every
   refitted resample use (U19);
2. the dataset file is opened, once; only ``question_id`` and ``question_type`` are read
   until the held-out ids are the complement of the development list (guard 4);
3. the first step: every held-out memory's chain from ids alone; a memory that cannot be
   built stops the run before any score exists;
4. one scoring pass: every scorer, category, size and held-out pair;
5. the readings and labels, from the rows read back from disk, and ``SUMMARY.md``.

The development-only guards are in ``amend2_heldout_guards``; the readings in
``amend2_heldout_analysis``; ``SUMMARY.md`` in ``amend2_heldout_report``.

Work goes to ``<out>.partial`` and appears under ``<out>`` only by an atomic rename: nothing
is overwritten (8.2.8). A crash may be resumed with unchanged code (8.2.10; U29). No text and
no vector is written ("Committed results. No text and no vectors.").
"""

from __future__ import annotations

import argparse
import functools
import json
import logging
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, Protocol, cast

from research.abstention.amendment2.chains import chain_report
from research.abstention.amendment2.dev_analysis import SIZES
from research.abstention.amendment2.freeze import (
    DEVELOPMENT_QUESTIONS,
    FIRST_STEP_FILES,
    HELDOUT_FOLDER_PREFIX,
    HELDOUT_QUESTIONS,
    first_difference,
    required,
)
from research.abstention.amendment2.heldout_pairs import heldout_pair_reading, pair_thresholds
from research.abstention.amendment2.heldout_stats import RunStopped
from research.abstention.data.longmemeval import VARIANT, Corpus, build_corpus, development_ids
from research.abstention.embed import DEFAULT_CACHE, Encode, EncoderSpec
from research.abstention.experiments.amend2_dev import SCORERS as DEVELOPMENT_SCORERS
from research.abstention.experiments.amend2_dev import (
    ItemTable,
    Split,
    _cache_keys,
    _git,
    _scorer_scores,
    _Texts,
    _versions,
    index_split,
    memory_records,
    score_split,
    section3_check,
)
from research.abstention.experiments.amend2_freeze import (
    HELDOUT_FOLDER_NAME,
    RESULTS_PATH,
    file_sha256,
)
from research.abstention.experiments.amend2_heldout_analysis import analyse_folder, json_ready
from research.abstention.experiments.amend2_heldout_guards import (
    PARTIAL_SUFFIX,
    REPOSITORY,
    BlobReader,
    Checked,
    GitRunner,
    Layout,
    _git_blob,
    development_checks,
    partial_dir,
)
from research.abstention.experiments.amend2_heldout_report import render_summary
from research.abstention.experiments.common import environment, write_csv_gz, write_json

OUT_PATH = HELDOUT_FOLDER_PREFIX  # research/abstention/results/amend2_heldout (8.2.8)
STATE_FILE = "state.json"
MEMORIES_FILE = "memories.csv.gz"
FIRST_STEP_STOP = "first step"
SCORERS = DEVELOPMENT_SCORERS  # same order: bge-small, minilm, e5-base, bm25
BM25_RULE = "bm25, statistics of the held-out growth pool (8.2.8)"
LOG = logging.getLogger("amend2-heldout")

Row = dict[str, Any]


class DatasetLoader(Protocol):
    """The two functions of ``benchmarks.longmemeval.scripts.dataset`` the run uses."""

    def load_dataset(self, variant: str) -> Sequence[Mapping[str, Any]]: ...

    def dataset_identity(self, variant: str, *, question_count: int) -> Mapping[str, object]: ...


class FirstStepStopped(RunStopped):
    """The stop of the first step (8.2.10): a held-out memory cannot be built, no score exists.

    ``record`` is the first step's manifest block, naming every unbuildable memory.
    """

    def __init__(self, message: str, record: Mapping[str, Any]) -> None:
        super().__init__(message)
        self.record: Mapping[str, Any] = MappingProxyType(dict(record))


@dataclass(frozen=True)
class Scoring:
    """The scorers and how they score: the encoders, the embedding cache, the device."""

    scorers: Mapping[str, EncoderSpec | None]
    encode_for: Callable[[EncoderSpec], Encode]
    cache: Path
    device: str
    libraries: Callable[[], Mapping[str, str]]


# ------------------------------------------------------------------ guard 4 and the first step


def check_development_ids(raw: Sequence[Mapping[str, Any]], dev_ids: Sequence[str]) -> None:
    """The dataset's development ids (ids and question types only) equal the committed list."""
    if development_ids(raw) != tuple(dev_ids):
        raise RunStopped("the development ids of the dataset differ from the committed list")


def heldout_ids(
    all_ids: Sequence[str],
    dev_ids: Sequence[str],
    expected: int = HELDOUT_QUESTIONS,
    development: int = DEVELOPMENT_QUESTIONS,
) -> tuple[str, ...]:
    """Guard 4: "The held-out ids are the complement of the development list, asserted to
    be 301." (8.2.10, 8.2.8; U11). The sorted complement; raises ``RunStopped`` otherwise."""
    ids = [str(question_id) for question_id in all_ids]
    if len(set(ids)) != len(ids):
        raise RunStopped("guard 4: the dataset lists a question id twice")
    if len(set(dev_ids)) != len(dev_ids) or len(dev_ids) != development:
        raise RunStopped(
            f"guard 4: the development list holds {len(dev_ids)} ids, not {development}"
        )
    missing = sorted(set(dev_ids) - set(ids))
    if missing:
        raise RunStopped(f"guard 4: development ids not in the dataset: {missing[:5]}")
    complement = tuple(sorted(set(ids) - set(dev_ids)))
    if len(complement) != expected:
        raise RunStopped(f"guard 4: {len(complement)} held-out ids, not {expected}")
    return complement


def _differs(observed: object, expected: object) -> bool:
    if isinstance(observed, Mapping):
        return any(value != expected for value in observed.values())
    return observed != expected


def count_record(
    counts: Mapping[str, int], questions: int, expected: Mapping[str, int]
) -> dict[str, Any]:
    """The first step's counts beside the expected ones; recorded, never a stop (U13)."""
    observed = {
        "heldout_questions": questions,
        "ia_rows_per_size": {size: counts.get(f"I-a {size}", 0) for size in SIZES},
        "iii_memories": counts.get("III N0", 0),
        "ii_a_memories": counts.get("II-a N0", 0),
    }
    differing = sorted(key for key in expected if _differs(observed.get(key), expected[key]))
    return {"expected": dict(expected), "observed": observed, "differing": differing}


def first_step(
    corpus: Corpus,
    ids: Sequence[str],
    raw: Sequence[Mapping[str, Any]],
    dev_session_ids: frozenset[str],
    expected: Mapping[str, int],
) -> tuple[ItemTable, Split, dict[str, Any]]:
    """The first step of 8.2.10, before any text is embedded or scored (U12, U13, U14).

    Every held-out memory's chain from ids alone (``chains.chain_report``); the Section 3
    check; the sessions shared with the development split; the counts beside the expected
    ones. "A memory that cannot be built stops the run." (``FirstStepStopped``, naming every
    one). Otherwise the item table and the split; no scorer exists yet.
    """
    report = chain_report(corpus, ids)
    record = {
        "section3": section3_check(raw, ids),
        "chains": {"unbuildable": list(report.unbuildable), "counts": dict(report.counts),
                   "min_headroom": report.min_headroom, "heldout_pairs": report.pairs},
        "shared_sessions_with_development": len(set(corpus.sessions) & dev_session_ids),
        "counts": count_record(report.counts, len(ids), expected),
    }  # fmt: skip
    if report.unbuildable:
        raise FirstStepStopped(
            f"first step: {len(report.unbuildable)} held-out memories cannot be built; the "
            "run stops before any score exists (8.2.10)",
            record,
        )
    table = ItemTable.build(corpus)
    split = index_split(corpus, ids, table)
    if split.unbuilt:
        raise FirstStepStopped(f"first step: memories cannot be built: {split.unbuilt}", record)
    return table, split, record


# ------------------------------------------------------------------ the scoring pass


def score_scorer(
    name: str,
    spec: EncoderSpec | None,
    split: Split,
    table: ItemTable,
    context: tuple[Corpus, Sequence[str], Path],
    encode_for: Callable[[EncoderSpec], Encode],
    thresholds: Mapping[str, float],
) -> tuple[list[Row], list[Row], Row]:
    """One scorer's memory rows, held-out pair rows and scoring record (8.2.8, 8.2.10).

    Dense scores from the embedding cache; BM25 with the statistics of the held-out pool
    (8.2.8; U25). Pair rows: ``s01``, ``s02``, ``items``, ``memory_sha`` and the ten counts
    above C's frozen thresholds (U33).
    """
    corpus, ids, cache = context
    score_of, info = _scorer_scores(name, spec, (corpus, ids, table, cache), encode_for)
    rows, _ = score_split(
        replace(split, pairs=()), table, score_of, require_positive_top=spec is None
    )
    cached = functools.lru_cache(maxsize=2)(score_of)
    pairs = [
        {"query_id": p.query_id, "haystack_id": p.haystack_id,
         **heldout_pair_reading(cached(p.query_id)[p.rows], _Texts(table, p.rows), thresholds)}
        for p in split.pairs
    ]  # fmt: skip
    return rows, pairs, info


# ------------------------------------------------------------------ outputs and resume


def refuse_existing(out: Path) -> None:
    """Nothing is overwritten (8.2.8)."""
    if out.exists():
        raise FileExistsError(f"{out} exists; the held-out runner never overwrites its outputs")


def _write_json_atomic(path: Path, payload: Mapping[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    write_json(temporary, payload)
    os.replace(temporary, path)


def write_atomic_csv(path: Path, rows: Sequence[Row]) -> str:
    """Write ``rows`` by a temporary file and a rename; returns the file's SHA-256."""
    temporary = path.with_name(f".{path.name}.tmp")
    write_csv_gz(temporary, rows)
    os.replace(temporary, path)
    return file_sha256(path)


def finish(partial: Path, out: Path) -> None:
    """The finished folder appears under its name only by an atomic rename (U29)."""
    refuse_existing(out)
    os.replace(partial, out)


def scoring_environment(scoring: Scoring) -> dict[str, Any]:
    """The device, the library versions and the embedding cache a run scores with."""
    return {
        "device": scoring.device,
        "libraries": dict(scoring.libraries()),
        "cache": str(scoring.cache.resolve()),
    }


def resume_state(
    partial: Path, code: str, config_sha: str, dataset_sha: str, env: Mapping[str, Any]
) -> dict[str, Any]:
    """The partial run's state, or a new one; a resume needs unchanged code (8.2.10; U29).

    Code digest, config, dataset and environment (device, libraries, cache; the author's
    freeze review of 2026-12-06) must equal the partial run's (a docs-only commit does not
    block a resume). A refused resume leaves the partial folder in place.
    """
    expected = {
        "code_digest": code,
        "config_sha256": config_sha,
        "dataset_sha256": dataset_sha,
        "environment": json_ready(dict(env)),
    }
    path = partial / STATE_FILE
    if not path.exists():
        state = {**expected, "files": {}, "scoring": {}}
        partial.mkdir(parents=True, exist_ok=True)
        _write_json_atomic(path, state)
        return state
    found = json.loads(path.read_text(encoding="utf-8"))
    differing = sorted(key for key, value in expected.items() if found.get(key) != value)
    if differing:
        raise RunStopped(
            f"resume refused: {differing} differ from the partial run's (8.2.10, 'with "
            f"unchanged code'); {partial} is kept, and each file in it but "
            f"{' and '.join(FIRST_STEP_FILES)} counts as an earlier held-out output and is "
            "reported (U29, U43)"
        )
    return dict(found)


def check_cache_state(state: Mapping[str, Any], scoring: Scoring) -> None:
    """Each finished dense scorer's cache still holds the key count its pass ended with.

    The author's freeze review of 2026-12-06: a resume is refused when the embedding cache
    state differs from the one recorded per scorer.
    """
    for name, info in state["scoring"].items():
        spec = scoring.scorers.get(name)
        if spec is None or "cache_keys_after" not in info:
            continue
        found = _cache_keys(scoring.cache / spec.cache_name)
        if found != info["cache_keys_after"]:
            raise RunStopped(
                f"resume refused: {name}'s embedding cache holds {found} keys; its pass "
                f"ended with {info['cache_keys_after']} (the author's freeze review)"
            )


def _reusable(partial: Path, state: Mapping[str, Any], name: str) -> bool:
    path, recorded = partial / name, state["files"].get(name)
    return recorded is not None and path.is_file() and file_sha256(path) == recorded


def _saved_state(
    partial: Path, state: Mapping[str, Any], files: Mapping[str, str], scoring: Mapping[str, Any]
) -> dict[str, Any]:
    new = {
        **state,
        "files": {**state["files"], **files},
        "scoring": {**state["scoring"], **scoring},
    }
    _write_json_atomic(partial / STATE_FILE, json_ready(new))
    return new


def _score_files(name: str) -> tuple[str, str]:
    return f"rows_{name}.csv.gz", f"heldout_pairs_{name}.csv.gz"


def _score_all(
    partial: Path,
    state: Mapping[str, Any],
    scoring: Scoring,
    work: tuple[Split, ItemTable, Corpus, Sequence[str]],
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """One pass over every scorer; a scorer whose files the partial run finished is reused."""
    split, table, corpus, ids = work
    current = dict(state)
    for name, spec in scoring.scorers.items():
        rows_file, pairs_file = _score_files(name)
        if name in current["scoring"] and all(
            _reusable(partial, current, f) for f in (rows_file, pairs_file)
        ):
            LOG.info("%s: reusing the partial run's files", name)
            continue
        thresholds = pair_thresholds(required(config, "scorers", name, "frozen"))
        rows, pairs, info = score_scorer(
            name, spec, split, table, (corpus, ids, scoring.cache), scoring.encode_for,
            thresholds,
        )  # fmt: skip
        files = {
            rows_file: write_atomic_csv(partial / rows_file, rows),
            pairs_file: write_atomic_csv(partial / pairs_file, pairs),
        }
        recorded = {**info, "environment": scoring_environment(scoring)}
        current = _saved_state(partial, current, files, {name: recorded})
    return current


def _git_state(run: GitRunner) -> dict[str, Any]:
    return {
        "commit": run("rev-parse", "HEAD"),
        "tracked_changes": bool(run("status", "--porcelain", "--untracked-files=no")),
    }


def _manifest_base(
    checked: Checked, ids: Sequence[str], layout: Layout, run: GitRunner, device: str
) -> dict[str, Any]:
    config = checked.config
    return {
        "purpose": "Amendment 2 held-out run (PROPOSAL.md 8.2.10): the single read of "
        "held-out LongMemEval",
        "label": checked.label,
        "freeze_commit": checked.freeze_commit,
        "amendment_commit": required(config, "amendment_commit"),
        "config_sha256": checked.config_sha256,
        "code_digest": checked.code_digest,
        "code_unchanged_since_freeze": checked.code_digest == required(config, "code", "digest"),
        "earlier_heldout_outputs": list(checked.earlier_outputs),
        "development_questions": len(checked.dev_ids),
        "heldout_questions": len(ids),
        "resamples": asdict(layout.resamples),
        "procedure_guards": {
            name: {"resamples": int(side.draws.shape[0]), "guard_failures": side.guard_failures}
            for name, side in checked.sides.items()
        },
        "git": _git_state(run),
        "environment": environment(),
        "rerun_environment": required(config, "rerun", "environment"),
        "rerun_libraries": required(config, "rerun", "libraries"),
        "device": device,
    }


def _write_outputs(
    partial: Path, readings: Mapping[str, Any], manifest: Mapping[str, Any], versions: Row
) -> None:
    write_json(partial / "readings.json", json_ready(readings))
    write_json(partial / "manifest.json", json_ready(manifest))
    write_json(partial / "versions.json", json_ready(versions))
    (partial / "SUMMARY.md").write_text(render_summary(readings, manifest), encoding="utf-8")


# ------------------------------------------------------------------ the run


def _dataset(
    loader: DatasetLoader, checked: Checked, layout: Layout
) -> tuple[Sequence[Mapping[str, Any]], dict[str, Any], tuple[str, ...]]:
    """The dataset, opened once; its identity; guard 4 on ids and question types only."""
    raw = loader.load_dataset(VARIANT)  # the first opening of the dataset file
    identity = dict(loader.dataset_identity(VARIANT, question_count=len(raw)))
    difference = first_difference(identity, dict(required(checked.config, "dataset")))
    if difference is not None:
        raise RunStopped(f"the dataset differs from the one the freeze records at {difference}")
    check_development_ids(raw, checked.dev_ids)
    ids = heldout_ids(
        [str(entry["question_id"]) for entry in raw], checked.dev_ids,
        expected=layout.heldout_questions, development=layout.development_questions,
    )  # fmt: skip
    return raw, identity, ids


def _heldout_corpus(
    raw: Sequence[Mapping[str, Any]], ids: Sequence[str], dev_ids: Sequence[str]
) -> tuple[Corpus, frozenset[str], list[Mapping[str, Any]]]:
    """Held-out data are read from here on (guard 4 passed)."""
    wanted, development = frozenset(ids), frozenset(dev_ids)
    heldout_raw = [entry for entry in raw if entry["question_id"] in wanted]
    dev_sessions = frozenset(
        str(session) for entry in raw if entry["question_id"] in development
        for session in entry["haystack_session_ids"]
    )  # fmt: skip
    return build_corpus(heldout_raw, wanted), dev_sessions, heldout_raw


def run_heldout(
    checked: Checked,
    loader: DatasetLoader,
    out: Path,
    scoring: Scoring,
    layout: Layout = REPOSITORY,
    run: GitRunner = _git,
) -> dict[str, Any]:
    """Everything after the development-only guards (design 7.6, steps 5 to 12)."""
    refuse_existing(out)
    raw, identity, ids = _dataset(loader, checked, layout)
    partial = partial_dir(out)
    state = resume_state(
        partial, checked.code_digest, checked.config_sha256, str(identity["sha256"]),
        scoring_environment(scoring),
    )  # fmt: skip
    check_cache_state(state, scoring)
    corpus, dev_sessions, heldout_raw = _heldout_corpus(raw, ids, checked.dev_ids)
    expected = required(checked.config, "constants", "expected_counts")
    base = _manifest_base(checked, ids, layout, run, scoring.device)
    try:
        table, split, first = first_step(corpus, ids, heldout_raw, dev_sessions, expected)
    except FirstStepStopped as stop:
        stopped = {**base, "stopped": FIRST_STEP_STOP, "first_step": stop.record}
        _write_json_atomic(partial / "manifest.json", json_ready(stopped))
        finish(partial, out)
        raise
    if not _reusable(partial, state, MEMORIES_FILE):
        sha = write_atomic_csv(partial / MEMORIES_FILE, memory_records(split))
        state = _saved_state(partial, state, {MEMORIES_FILE: sha}, {})
    state = _score_all(partial, state, scoring, (split, table, corpus, ids), checked.config)
    readings = {
        **{key: base[key] for key in ("label", "freeze_commit", "amendment_commit")},
        **{key: base[key] for key in ("config_sha256", "code_digest")},
        **analyse_folder(
            partial, checked.config, checked.calibrations, checked.sides, ids, layout.resamples
        ),
    }
    scorers = {n: asdict(s) if s is not None else BM25_RULE for n, s in scoring.scorers.items()}
    manifest = {**base, "first_step": first, "scoring": state["scoring"],
                "files": state["files"], "scorers": scorers}  # fmt: skip
    versions = {"dataset": identity, "libraries": dict(scoring.libraries())}
    _write_outputs(partial, json_ready(readings), json_ready(manifest), versions)
    finish(partial, out)
    return readings


# ------------------------------------------------------------------ main


def build_parser() -> argparse.ArgumentParser:
    """``--out``, ``--cache`` and ``--post-hoc``; there is no ``--config`` option (U10)."""
    parser = argparse.ArgumentParser(
        description="Amendment 2 held-out run (PROPOSAL.md 8.2.10)", allow_abbrev=False
    )
    parser.add_argument(
        "--out", type=Path, default=None, help=f"a new folder {OUT_PATH}* (default {OUT_PATH})"
    )
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE, help="embedding cache")
    parser.add_argument(
        "--post-hoc",
        action="store_true",
        help="a corrected rerun, labelled 'post hoc, not pre-registered' (8.2.10)",
    )
    return parser


def checked_out(out: Path | None, layout: Layout) -> Path:
    """The output folder: a new ``amend2_heldout*`` folder under the results (8.2.8)."""
    results = layout.path(RESULTS_PATH)
    found = layout.path(OUT_PATH) if out is None else out
    if (
        found.resolve().parent != results.resolve()
        or not found.name.startswith(HELDOUT_FOLDER_NAME)
        or found.name.endswith(PARTIAL_SUFFIX)
    ):
        raise ValueError(
            f"--out must be a folder {RESULTS_PATH}/{HELDOUT_FOLDER_NAME}*, got {found}"
        )
    return results / found.name


def _scoring(
    cache: Path,
    encode_for: Callable[[EncoderSpec], Encode] | None,
    device: str | None,
    libraries: Callable[[], Mapping[str, str]] | None,
) -> Scoring:
    if encode_for is not None:
        return Scoring(SCORERS, encode_for, cache, device or "injected", libraries or _versions)
    from research.abstention.embed import default_device, sentence_transformer_encoder

    found = device or default_device()
    return Scoring(
        SCORERS,
        lambda spec: sentence_transformer_encoder(spec, found),
        cache,
        found,
        libraries or _versions,
    )


def main(
    argv: list[str] | None = None,
    *,
    layout: Layout = REPOSITORY,
    run: GitRunner = _git,
    blob: BlobReader = _git_blob,
    loader: DatasetLoader | None = None,
    encode_for: Callable[[EncoderSpec], Encode] | None = None,
    device: str | None = None,
    libraries: Callable[[], Mapping[str, str]] | None = None,
) -> None:
    """The held-out run of 8.2.10 in the order of design 7.6; the dataset loader is imported
    only after every development-only guard has passed."""
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    out = checked_out(args.out, layout)
    refuse_existing(out)
    checked = development_checks(layout, out, args.post_hoc, run, blob)
    if loader is None:  # the loader is imported here only, after every development-only guard
        from benchmarks.longmemeval.scripts import dataset  # (design 7.6; U42)

        found = cast(DatasetLoader, dataset)
    else:
        found = loader
    readings = run_heldout(
        checked, found, out, _scoring(args.cache, encode_for, device, libraries), layout, run
    )
    LOG.info("held-out run finished (%s): %s", readings["label"], readings["labels"])


if __name__ == "__main__":
    main()
