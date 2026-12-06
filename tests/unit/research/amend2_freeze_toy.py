"""A toy development rerun and a fake git runner for the freeze-builder tests (PROPOSAL 8.2.10).

Four development questions; per question 101 calibration pairs of 40 items (so 8.2.3's
second guard holds at 100x), whose first pair has 24 scores near the top (so the stored depth
``k`` is above 21); five I-a rows per question and size with one false fire per size (so the
gate's pooled FRR is 1/20 at 10x and 100x) and one III row. The stored depth and the reading
come from the committed procedures (``depth_floor``, ``stored_depth``,
``amend2_dev.analyse_scorer``). Nothing real is read or scored.
"""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from research.abstention.amendment2 import freeze
from research.abstention.amendment2.bm25 import stop_list_sha
from research.abstention.amendment2.estimator import depth_floor, stored_depth
from research.abstention.amendment2.resamples import development_draws
from research.abstention.amendment2.rows import score_columns
from research.abstention.experiments import amend2_dev, amend2_freeze
from research.abstention.experiments.common import write_csv_gz, write_json

QUESTIONS = ("d0", "d1", "d2", "d3")  # d2 is gate fold 0, the others fold 1
PAIRS_PER_QUESTION = 101  # (100 - 1) N0 < n_q - N0: 8.2.3's second guard holds at 100x
POOL_ITEMS = 40  # N0 of every toy calibration pair
DEEP_SCORES = 24  # the first pair of each question has this many scores near the top
IA_PER_SIZE = 5
TOP = 21
SIZES = ("N0", "3x", "10x", "30x", "100x")
HEAD, AMENDMENT, PROOFS_COMMIT, RERUN_COMMIT = "b" * 40, "c" * 40, "d" * 40, "a" * 40
FIRST_RUN_COMMIT = "122ab8a" + "0" * 33
RERUN, FIRST_RUN = amend2_freeze.RERUN_PATH, amend2_freeze.FIRST_RUN_PATH
DRAW_KEYS = ("bootstrap", "procedure_development", "procedure_heldout")
LS_TREE = "\n".join(
    f"100644 blob {sha * 40}\t{path}"
    for sha, path in (
        ("1", "benchmarks/longmemeval/scripts/dataset.py"),
        ("2", "research/abstention/amendment2/estimator.py"),
        ("3", "research/abstention/results/amend2_dev/readings.json"),
    )
)
Row = dict[str, Any]


def _full_scores() -> dict[tuple[str, int], np.ndarray]:
    rng = np.random.default_rng(20261206)
    scores = {}
    for index, question in enumerate(QUESTIONS):
        for pair in range(PAIRS_PER_QUESTION):
            values = rng.normal(0.5 + 0.02 * index, 0.1, POOL_ITEMS)
            if pair == 0:
                values[:DEEP_SCORES] = rng.uniform(0.97, 0.99, DEEP_SCORES)
            scores[(question, pair)] = np.sort(values)[::-1]
    return scores


def _pair_rows(scores: Mapping[tuple[str, int], np.ndarray], depth: int) -> list[Row]:
    columns = score_columns(depth)
    return [
        {"query_id": q, "haystack_id": f"h{p}",
         **dict(zip(columns, (float(v) for v in values[:depth]), strict=True)),
         "items": POOL_ITEMS, "memory_sha": f"{q}-{p}"}
        for (q, p), values in scores.items()
    ]  # fmt: skip


def _memory_row(category: str, size: str, question: str, haystack: str, top: float) -> Row:
    scores = (top - 0.001 * i for i in range(TOP))
    return {
        "category": category, "size": size, "query_id": question, "haystack_id": haystack,
        **dict(zip(score_columns(TOP), scores, strict=True)),
        "top_is_evidence": category == "III" and question != "d3",
    }  # fmt: skip


def _memory_rows() -> list[Row]:
    """Five I-a rows per question and size (one false fire per size), one III row each."""
    rows = []
    for question in QUESTIONS:
        for size in SIZES:
            for h in range(IA_PER_SIZE):
                top = 5.0 if (question, h) == ("d0", 0) else 0.1 + 0.01 * h
                rows.append(_memory_row("I-a", size, question, f"f{h}", top))
            rows.append(_memory_row("III", size, question, question, 0.9))
    return rows


@dataclass(frozen=True)
class ToyScorer:
    pairs: list[Row]
    rows: list[Row]
    reading: dict[str, Any]


def toy_scorer(stream_key: str) -> ToyScorer:
    """The rerun's procedure on toy data: depth as ``deepen_pairs``, reading as the dev stage."""
    scores = _full_scores()
    shallow = amend2_dev._calibration(_pair_rows(scores, TOP))
    t_low = depth_floor(shallow, development_draws(stream_key, len(QUESTIONS)))
    above = np.array([np.count_nonzero(v > t_low) for v in scores.values()], dtype=np.int64)
    depth = stored_depth(above)
    pairs, rows = _pair_rows(scores, depth), _memory_rows()
    stored = {
        "t_low": t_low, "alpha": 0.1, "resamples": 2000, "k": depth,
        "pairs_needing_more_than_21": int(np.count_nonzero(above >= TOP)),
        "largest_count_above_t_low": int(above.max()),
    }  # fmt: skip
    reading = {**amend2_dev.analyse_scorer(rows, pairs, True), "stored_depth": stored}
    return ToyScorer(pairs, rows, json.loads(json.dumps(reading)))


def documents(toy: Mapping[str, ToyScorer]) -> dict[str, dict[str, Any]]:
    """The rerun's four JSON files, as read back from disk."""
    dense = {"cache_keys_before": 10, "cache_keys_after": 10, "items": 9, "queries": 4}
    bm25 = {"n": 9, "avgdl": 2.5, "stop_list_sha": stop_list_sha()}
    files = {
        "readings": {
            "all_memories_built": True, "gate_passed": True, "unbuilt": [],
            "section3": {"questions": 4, "unflagged": [], "all_unflagged_are_abstention": True},
            "regression": {"within_tolerance": True, "max_abs_score_difference": 0.0,
                           "matched_rows": 12, "pilot_rows": 12},
            "scorers": {name: scorer.reading for name, scorer in toy.items()},
        },
        "manifest": {
            "git": {"commit": RERUN_COMMIT, "tracked_changes": False},
            "scoring": {**{n: dense for n in ("bge-small", "minilm", "e5-base")}, "bm25": bm25},
            "environment": {"python": "3.13", "numpy": "2"},
        },
        "versions": {"dataset": {"variant": "s", "sha256": "f" * 64, "question_count": 500},
                     "libraries": {"torch": "2"}},
        "compare": {"first": FIRST_RUN, "rerun": RERUN, "stop": False,
                    "must_equal": {"compared": 200, "differences": []},
                    "other_differences": [], "files": {"differences": []}},
    }  # fmt: skip
    loaded: dict[str, dict[str, Any]] = json.loads(json.dumps(files))
    return loaded


def hashed_file(kind: str, name: str, rows: int) -> freeze.HashedFile:
    path = f"{RERUN}/{kind}_{name}.csv.gz"
    return freeze.HashedFile(path, hashlib.sha256(path.encode()).hexdigest(), rows, 4)


def freeze_inputs(toy: Mapping[str, ToyScorer]) -> dict[str, Any]:
    """Keyword arguments of ``freeze.build_freeze`` for the toy rerun."""
    docs = documents(toy)
    entries = {
        name: freeze.scorer_entry(
            name, amend2_dev.SCORERS[name], docs["readings"]["scorers"][name],
            hashed_file("calibration_pairs", name, len(toy[name].pairs)),
            hashed_file("rows", name, len(toy[name].rows)),
            docs["manifest"]["scoring"][name] if amend2_dev.SCORERS[name] is None else None,
        )
        for name in freeze.SCORER_ORDER
    }  # fmt: skip
    digests = {
        name: {key: hashlib.sha256(f"{name}{key}".encode()).hexdigest() for key in DRAW_KEYS}
        for name in freeze.SCORER_ORDER
    }
    commits = {"amendment": AMENDMENT, "proofs": PROOFS_COMMIT, "first_run": FIRST_RUN_COMMIT}
    return {
        **docs, "entries": entries, "digests": digests, "commits": commits,
        "file_hashes": {k: hashlib.sha256(k.encode()).hexdigest() for k in freeze.FILE_HASH_KEYS},
        "dev_ids": freeze.HashedFile(amend2_freeze.DEV_IDS_PATH, "9" * 64, 4, 4),
        "code": {"commit": HEAD, "digest": "e" * 64},
        "rerun_folder": RERUN, "first_run_folder": FIRST_RUN,
    }  # fmt: skip


def set_leaf(tree: Mapping[str, Any], path: Sequence[str], value: object) -> dict[str, Any]:
    """A deep copy of ``tree`` with the leaf at ``path`` replaced."""
    copied: dict[str, Any] = copy.deepcopy(dict(tree))
    node = copied
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return copied


def leaves(node: object, prefix: str = "") -> dict[str, object]:
    """Every leaf of a JSON value by its path (``a/b/0/c``)."""
    if isinstance(node, Mapping):
        items: list[tuple[object, object]] = list(node.items())
    elif isinstance(node, list):
        items = list(enumerate(node))
    else:
        return {prefix: node}
    found: dict[str, object] = {}
    for key, value in items:
        found |= leaves(value, f"{prefix}/{key}" if prefix else str(key))
    return found


def as_csv(rows: Sequence[Row]) -> list[dict[str, str]]:
    """Rows as ``read_csv_gz`` returns them (``csv`` writes ``str`` of every value)."""
    return [{key: str(value) for key, value in row.items()} for row in rows]


Answer = str | Callable[[tuple[str, ...]], str] | Exception
# the held-out history read: every ref, full history (amend2_freeze.HELDOUT_LOG; U43)
HELDOUT_LOG_KEY = ("log", "--all", "--full-history", "--format=", "--name-only")


def _answers() -> dict[tuple[str, ...], Answer]:
    def last(path: str) -> tuple[str, ...]:
        return ("log", "-1", "--format=%H", "--", path)

    return {
        HELDOUT_LOG_KEY: "",
        ("status", "--porcelain"): "",
        ("ls-files",): lambda args: "\n".join(args[2:]),
        last(amend2_freeze.PROPOSAL_PATH): AMENDMENT,
        last(amend2_freeze.PROOFS_PATH): PROOFS_COMMIT,
        last(FIRST_RUN): FIRST_RUN_COMMIT,
        ("merge-base", "--is-ancestor"): "",
        ("diff",): "A\tresearch/abstention/amendment2/freeze.py",
        ("rev-parse", "HEAD"): HEAD,
        ("ls-tree", "-r", "--full-tree", HEAD): LS_TREE,
    }


@dataclass
class FakeGit:
    """Answers git calls by their longest matching argv prefix; records every call."""

    answers: dict[tuple[str, ...], Answer] = field(default_factory=_answers)
    calls: list[tuple[str, ...]] = field(default_factory=list)

    def __call__(self, *args: str) -> str:
        self.calls.append(args)
        for prefix in sorted(self.answers, key=len, reverse=True):
            if args[: len(prefix)] == prefix:
                answer = self.answers[prefix]
                if isinstance(answer, Exception):
                    raise answer
                return answer(args) if callable(answer) else answer
        raise AssertionError(f"unexpected git call {args}")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_tree(root: Path, toy: Mapping[str, ToyScorer]) -> amend2_freeze.Sources:
    """A toy repository holding the committed sources the builder reads."""
    write_text(root / amend2_freeze.PROPOSAL_PATH, "toy proposal\n")
    write_text(root / amend2_freeze.PROOFS_PATH, "toy proofs\n")
    write_text(root / amend2_freeze.DEV_IDS_PATH, "\n".join(QUESTIONS) + "\n")
    write_json(root / FIRST_RUN / "readings.json", {"gate_passed": False})
    for name, document in documents(toy).items():
        write_json(root / RERUN / f"{name}.json", document)
    for name, scorer in toy.items():
        write_csv_gz(root / RERUN / f"calibration_pairs_{name}.csv.gz", scorer.pairs)
        write_csv_gz(root / RERUN / f"rows_{name}.csv.gz", scorer.rows)
    return amend2_freeze.Sources(root, development_questions=len(QUESTIONS))
