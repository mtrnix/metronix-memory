"""Amendment 2 development stage and gate (``docs/research/PROPOSAL.md``, Section 8.2.9).

    python -m research.abstention.experiments.amend2_dev

Development data only:
1. every development memory (I-a, I-b, III, II-a at N0, 3x, 10x, 30x, 100x) and every
   calibration pair (8.2.8), scored by bge-small, MiniLM, e5 and BM25 with frozen statistics;
2. the regression check against the pilot rows (bge-small);
3. the Section 3 check on the development flags;
4. per scorer: the gate of 8.2.9, the values the freeze records (8.2.10) and descriptive
   development rates.
Calibration pairs are stored at the depth of 8.2.3 (gate review of 2026-12-06): every score
above the lowest threshold at which the estimate is used, and at least 21.
Outputs go to ``research/abstention/results/amend2_dev/`` (``--out`` for the rerun). No
held-out question is read.
"""

from __future__ import annotations

import argparse
import functools
import logging
import subprocess
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, overload

import numpy as np
from numpy.typing import NDArray

from research.abstention.amendment2.bm25 import Bm25Index, Bm25Stats, stop_list_sha
from research.abstention.amendment2.dev_analysis import (
    MemoryRows,
    development_readings,
    frozen_values,
)
from research.abstention.amendment2.estimator import (
    DEPTH_ALPHA,
    Calibration,
    depth_floor,
    gate,
    stored_depth,
)
from research.abstention.amendment2.memories import (
    MemoryTooSmall,
    calibration_pairs,
    memory_sha,
    split_memories,
)
from research.abstention.amendment2.resamples import PROCEDURE_RESAMPLES, development_draws
from research.abstention.amendment2.rows import (
    SCORE_COLUMNS,
    TOP,
    nested_readings,
    pair_reading,
    score_columns,
)
from research.abstention.data.longmemeval import Corpus, _answer_sessions, turn_text
from research.abstention.data.memories import dedup
from research.abstention.embed import (
    BGE_SMALL,
    DEFAULT_CACHE,
    E5_BASE,
    MINILM,
    Encode,
    EncoderSpec,
    _load,
    embed_cached,
)
from research.abstention.experiments.amend2_dev_report import render_summary
from research.abstention.experiments.common import (
    REPO_ROOT,
    environment,
    git_revision,
    read_csv_gz,
    write_csv_gz,
    write_json,
)

OUT = REPO_ROOT / "research" / "abstention" / "results" / "amend2_dev"
PILOT_ROWS = REPO_ROOT / "research" / "abstention" / "results" / "step2" / "rows.csv.gz"
SCORERS: Mapping[str, EncoderSpec | None] = {
    "bge-small": BGE_SMALL,
    "minilm": MINILM,
    "e5-base": E5_BASE,
    "bm25": None,
}
GATE_SIZES = ("10x", "100x")
REGRESSION_TOLERANCE = 1e-12
CODE_PATHSPEC = ("research/abstention", ":(exclude)research/abstention/results")
LOG = logging.getLogger("amend2-dev")

QueryScores = Callable[[str], NDArray[np.float64]]
Row = dict[str, Any]


@dataclass(frozen=True)
class ItemTable:
    """Every item text of the split, sorted, with its row."""

    texts: tuple[str, ...]
    row: Mapping[str, int]

    @classmethod
    def build(cls, corpus: Corpus) -> ItemTable:
        texts = tuple(sorted({text for texts in corpus.sessions.values() for text in texts}))
        return cls(texts, {text: i for i, text in enumerate(texts)})


class _Texts(Sequence[str]):
    """The texts of a memory, looked up lazily (only the top item's text is read)."""

    def __init__(self, table: ItemTable, rows: NDArray[np.int32]) -> None:
        self._table, self._rows = table, rows

    def __len__(self) -> int:
        return int(self._rows.size)

    @overload
    def __getitem__(self, index: int) -> str: ...
    @overload
    def __getitem__(self, index: slice) -> Sequence[str]: ...
    def __getitem__(self, index: int | slice) -> str | Sequence[str]:
        if isinstance(index, slice):
            return [self._table.texts[int(i)] for i in self._rows[index]]
        return self._table.texts[int(self._rows[index])]


@dataclass(frozen=True)
class IndexedMemory:
    category: str
    query_id: str
    haystack_id: str
    rows: NDArray[np.int32]
    cuts: Mapping[str, int]
    sessions_added: Mapping[str, int]
    pool_sessions: int
    evidence: NDArray[np.bool_]
    shas: Mapping[str, str]


@dataclass(frozen=True)
class IndexedPair:
    query_id: str
    haystack_id: str
    rows: NDArray[np.int32]


@dataclass(frozen=True)
class Split:
    memories: tuple[IndexedMemory, ...]
    pairs: tuple[IndexedPair, ...]
    unbuilt: tuple[str, ...]


def _rows_of(table: ItemTable, texts: Sequence[str]) -> NDArray[np.int32]:
    return np.fromiter((table.row[t] for t in texts), dtype=np.int32, count=len(texts))


def _indexed_memories(
    corpus: Corpus, ids: Sequence[str], table: ItemTable
) -> Iterator[IndexedMemory]:
    for memory in split_memories(corpus, ids):
        yield IndexedMemory(
            category=memory.category,
            query_id=memory.query_id,
            haystack_id=memory.haystack_id,
            rows=_rows_of(table, memory.items),
            cuts=dict(memory.cuts),
            sessions_added=dict(memory.sessions_added),
            pool_sessions=memory.pool_sessions,
            evidence=np.fromiter((t in memory.evidence for t in memory.items), dtype=np.bool_),
            shas={s: memory_sha(memory.items[:cut]) for s, cut in memory.cuts.items()},
        )


def index_split(corpus: Corpus, ids: Sequence[str], table: ItemTable) -> Split:
    """Every memory and calibration pair of the split as item rows (8.2.8).

    A memory that cannot reach its largest size stops the build; it is reported in
    ``unbuilt`` and the gate fails (8.2.9).
    """
    memories: list[IndexedMemory] = []
    try:
        memories.extend(_indexed_memories(corpus, ids, table))
    except MemoryTooSmall as error:
        return Split(tuple(memories), (), (str(error),))
    pairs = tuple(
        IndexedPair(q, h, _rows_of(table, items)) for q, h, items in calibration_pairs(corpus, ids)
    )
    return Split(tuple(memories), pairs, ())


def memory_records(split: Split) -> list[Row]:
    """``memories.csv.gz``: one row per memory and size (8.2.8)."""
    return [
        {
            "category": m.category,
            "size": size,
            "query_id": m.query_id,
            "haystack_id": m.haystack_id,
            "items": cut,
            "sessions_added": m.sessions_added[size],
            "pool_sessions": m.pool_sessions,
            "memory_sha": m.shas[size],
        }
        for m in split.memories
        for size, cut in m.cuts.items()
    ]


def score_split(
    split: Split, table: ItemTable, score_of: QueryScores, *, require_positive_top: bool
) -> tuple[list[Row], list[Row]]:
    """``rows_<scorer>`` and ``calibration_pairs_<scorer>`` rows (8.2.8)."""
    cached = functools.lru_cache(maxsize=2)(score_of)
    rows = []
    for m in split.memories:
        scores = cached(m.query_id)[m.rows]
        readings = nested_readings(
            scores, m.evidence, _Texts(table, m.rows), m.cuts,
            require_positive_top=require_positive_top,
        )  # fmt: skip
        keys = {"category": m.category, "query_id": m.query_id, "haystack_id": m.haystack_id}
        rows += [{**keys, "size": size, **reading} for size, reading in readings.items()]
    pairs = [
        {"query_id": p.query_id, "haystack_id": p.haystack_id,
         **pair_reading(cached(p.query_id)[p.rows], _Texts(table, p.rows))}
        for p in split.pairs
    ]  # fmt: skip
    return [_ordered(r) for r in rows], pairs


def _ordered(row: Row) -> Row:
    head = ("category", "size", "query_id", "haystack_id")
    return {**{k: row[k] for k in head}, **{k: v for k, v in row.items() if k not in head}}


def deepen_pairs(
    split: Split,
    table: ItemTable,
    score_of: QueryScores,
    pairs: Sequence[Row],
    scorer: str,
    ids: Sequence[str],
) -> tuple[list[Row], Row]:
    """Calibration pairs at the stored depth of 8.2.3 (gate review of 2026-12-06).

    ``t_low`` is the smallest ``tau_1`` at alpha 0.10 over the full fit, the gate folds and
    the development side of the procedure resamples (8.2.7); ``tau_1`` reads only ``z_1``,
    so the 21-score ``pairs`` give it. ``k`` is one more than the largest count above it.
    """
    cal = _calibration(pairs)
    if cal.questions != tuple(sorted(set(ids))):
        raise ValueError("the calibration questions must be exactly the development ids")
    floor = depth_floor(cal, development_draws(scorer, len(cal.questions)))
    cached = functools.lru_cache(maxsize=2)(score_of)
    above = np.array(
        [np.count_nonzero(cached(p.query_id)[p.rows] > floor) for p in split.pairs],
        dtype=np.int64,
    )
    depth = stored_depth(above)
    deep = [
        {"query_id": p.query_id, "haystack_id": p.haystack_id,
         **pair_reading(cached(p.query_id)[p.rows], _Texts(table, p.rows), depth=depth)}
        for p in split.pairs
    ]  # fmt: skip
    return deep, {
        "t_low": floor,
        "alpha": DEPTH_ALPHA,
        "resamples": PROCEDURE_RESAMPLES,
        "k": depth,
        "pairs_needing_more_than_21": int(np.count_nonzero(above >= TOP)),
        "largest_count_above_t_low": int(above.max()),
    }


def _cache_keys(directory: Path) -> int:
    return len(_load(directory)[0])


def dense_scores(
    spec: EncoderSpec,
    corpus: Corpus,
    ids: Sequence[str],
    table: ItemTable,
    cache: Path,
    encode: Encode,
) -> tuple[QueryScores, Row]:
    """Cosine scores (float64 dot of normalised float32 vectors) of every item per query."""
    directory = cache / spec.cache_name
    before = _cache_keys(directory)
    queries = dedup(spec.query_prefix + corpus.questions[q].text for q in ids)
    start = time.perf_counter()
    items = embed_cached([spec.item_prefix + t for t in table.texts], spec, encode, directory)
    vectors = embed_cached(queries, spec, encode, directory)
    seconds = time.perf_counter() - start
    by_query = dict(zip(queries, vectors.astype(np.float64), strict=True))
    matrix = items.astype(np.float64)

    def score_of(query_id: str) -> NDArray[np.float64]:
        return np.asarray(matrix @ by_query[spec.query_prefix + corpus.questions[query_id].text])

    timing = {
        "items": len(table.texts),
        "queries": len(queries),
        "seconds": round(seconds, 1),
        "cache_keys_before": before,
        "cache_keys_after": _cache_keys(directory),
    }
    return score_of, timing


def bm25_scores(corpus: Corpus, ids: Sequence[str], table: ItemTable) -> tuple[QueryScores, Row]:
    """BM25 with statistics frozen on the split's growth pool (8.2.8)."""
    stats = Bm25Stats.from_texts(table.texts)
    index = Bm25Index.build(table.texts, stats)

    def score_of(query_id: str) -> NDArray[np.float64]:
        return index.score(corpus.questions[query_id].text)

    info = {"n": stats.n, "avgdl": stats.avgdl, "stop_list_sha": stop_list_sha()}
    return score_of, info


def _key(row: Mapping[str, Any]) -> tuple[str, str, str, str]:
    return (str(row["category"]), str(row["size"]), str(row["query_id"]), str(row["haystack_id"]))


def regression_check(
    new: Sequence[Row],
    pilot: Sequence[Mapping[str, str]],
    items_by_key: Mapping[tuple[str, str, str, str], int],
) -> Row:
    """New bge-small rows and item counts against the pilot's, scores within 1e-12 (8.2.9)."""
    by_key = {_key(row): row for row in new}
    differences, changes, matched, item_mismatches = [0.0], [], 0, 0
    for old in pilot:
        row = by_key.get(_key(old))
        if row is None:
            continue
        matched += 1
        item_mismatches += int(old["items"]) != items_by_key.get(_key(old))
        differences += [abs(float(row[c]) - float(old[c])) for c in SCORE_COLUMNS]
        was, now = old["top_is_evidence"] == "True", bool(row["top_is_evidence"])
        if was != now:
            keys = dict(
                zip(("category", "size", "query_id", "haystack_id"), _key(old), strict=True)
            )
            changes.append({**keys, "pilot": was, "new": now})
    largest = max(differences)
    return {
        "pilot_rows": len(pilot),
        "matched_rows": matched,
        "max_abs_score_difference": largest,
        "tolerance": REGRESSION_TOLERANCE,
        "item_count_mismatches": item_mismatches,
        "within_tolerance": (
            matched == len(pilot) and largest <= REGRESSION_TOLERANCE and item_mismatches == 0
        ),
        "top_is_evidence_changes": changes,
    }


def section3_check(raw: Sequence[Mapping[str, Any]], ids: Sequence[str]) -> Row:
    """Development questions with no flagged ``has_answer`` turn; each must end in ``_abs``."""
    wanted = set(ids)
    unflagged = sorted(
        str(e["question_id"])
        for e in raw
        if e["question_id"] in wanted
        and not any(
            t.get("has_answer") and turn_text(t) is not None
            for session in _answer_sessions(e)
            for t in session
        )
    )
    return {
        "questions": len(wanted),
        "unflagged": unflagged,
        "all_unflagged_are_abstention": all(q.endswith("_abs") for q in unflagged),
    }


def _memory_rows(rows: Sequence[Row]) -> MemoryRows:
    def column(name: str) -> NDArray[np.str_]:
        return np.array([str(r[name]) for r in rows])

    top = np.array([[float(r[c]) for c in SCORE_COLUMNS] for r in rows], dtype=np.float64)
    evidence = np.array([bool(r["top_is_evidence"]) for r in rows], dtype=np.bool_)
    return MemoryRows(column("category"), column("size"), column("query_id"), top, evidence)


def _calibration(pairs: Sequence[Row]) -> Calibration:
    """The calibration of the pair rows, at whatever depth they store (``s01`` on)."""
    depth = sum(1 for key in pairs[0] if key[:1] == "s" and key[1:].isdigit())
    columns = score_columns(depth)
    return Calibration(
        query_id=np.array([str(p["query_id"]) for p in pairs]),
        n0=np.array([int(p["items"]) for p in pairs], dtype=np.int64),
        top=np.array([[float(p[c]) for c in columns] for p in pairs], dtype=np.float64),
    )


def analyse_scorer(rows: Sequence[Row], pairs: Sequence[Row], built: bool) -> Row:
    """Gate, frozen values and development rates of one scorer (8.2.9, 8.2.10)."""
    table, cal = _memory_rows(rows), _calibration(pairs)
    ia = {size: table.cell("I-a", size) for size in GATE_SIZES}
    reading = gate(cal, {s: (table.query_id[r], table.top[r, 0]) for s, r in ia.items()})
    frozen = frozen_values(cal, table)
    per_question = np.unique(cal.query_id, return_counts=True)[1]
    return {
        "gate": {
            **reading,
            "all_memories_built": built,
            "passed": bool(reading["frr_in_band"] and reading["guards_ok"] and built),
        },
        "frozen": frozen,
        "development": {str(a): development_readings(table, frozen, a) for a in (0.05, 0.10)},
        "calibration_pairs": {
            "rows": int(cal.query_id.size),
            "questions": len(cal.questions),
            "per_question_min": int(per_question.min()),
            "per_question_max": int(per_question.max()),
        },
    }


def _scorer_scores(
    name: str,
    spec: EncoderSpec | None,
    context: tuple[Corpus, Sequence[str], ItemTable, Path],
    encode_for: Callable[[EncoderSpec], Encode],
) -> tuple[QueryScores, Row]:
    corpus, ids, table, cache = context
    if spec is None:
        return bm25_scores(corpus, ids, table)
    LOG.info("embedding with %s", name)
    return dense_scores(spec, corpus, ids, table, cache, encode_for(spec))


def run_development(
    corpus: Corpus,
    ids: Sequence[str],
    raw: Sequence[Mapping[str, Any]],
    *,
    out: Path,
    cache: Path,
    scorers: Mapping[str, EncoderSpec | None],
    encode_for: Callable[[EncoderSpec], Encode],
    pilot_rows: Sequence[Mapping[str, str]] | None,
    device: str,
) -> Row:
    """Build, score, check and read the development split; write every output."""
    table = ItemTable.build(corpus)
    split = index_split(corpus, ids, table)
    records = memory_records(split)
    write_csv_gz(out / "memories.csv.gz", records)
    built = not split.unbuilt
    readings: Row = {
        "all_memories_built": built,
        "unbuilt": list(split.unbuilt),
        "section3": section3_check(raw, ids),
        "scorers": {},
    }
    scoring: Row = {}
    for name, spec in scorers.items() if built else ():
        score_of, scoring[name] = _scorer_scores(
            name, spec, (corpus, ids, table, cache), encode_for
        )
        rows, pairs = score_split(split, table, score_of, require_positive_top=spec is None)
        pairs, depth = deepen_pairs(split, table, score_of, pairs, name, ids)
        write_csv_gz(out / f"rows_{name}.csv.gz", rows)
        write_csv_gz(out / f"calibration_pairs_{name}.csv.gz", pairs)
        readings["scorers"][name] = {**analyse_scorer(rows, pairs, built), "stored_depth": depth}
        if spec == BGE_SMALL and pilot_rows is not None:
            items = {_key(r): int(r["items"]) for r in records}
            readings["regression"] = regression_check(rows, pilot_rows, items)
        LOG.info("%s: gate passed %s", name, readings["scorers"][name]["gate"]["passed"])
    gate_passed = built and all(r["gate"]["passed"] for r in readings["scorers"].values())
    readings["gate_passed"] = gate_passed
    manifest = {**_manifest(corpus, ids, split, scorers, scoring), "device": device}
    write_json(out / "readings.json", readings)
    write_json(out / "manifest.json", manifest)
    (out / "SUMMARY.md").write_text(render_summary(readings, manifest), encoding="utf-8")
    return {"gate_passed": gate_passed}


def _manifest(
    corpus: Corpus,
    ids: Sequence[str],
    split: Split,
    scorers: Mapping[str, EncoderSpec | None],
    scoring: Row,
) -> Row:
    counts: dict[str, int] = {}
    for record in memory_records(split):
        key = f"{record['category']} {record['size']}"
        counts[key] = counts.get(key, 0) + 1
    return {
        "purpose": "Amendment 2 development stage and gate (PROPOSAL.md 8.2.9); development only",
        "development_questions": len(ids),
        "items": len({t for texts in corpus.sessions.values() for t in texts}),
        "memories": counts,
        "calibration_pairs": len(split.pairs),
        "scorers": {
            n: (asdict(s) if s else "bm25, frozen statistics") for n, s in scorers.items()
        },
        "scoring": scoring,
        "git": git_revision(),
        "environment": environment(),
    }


def _versions() -> dict[str, str]:
    import sentence_transformers
    import torch
    import transformers

    return {
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "sentence_transformers": sentence_transformers.__version__,
    }


def _git(*args: str) -> str:
    completed = subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    )
    return completed.stdout.strip()


def ensure_code_committed(run: Callable[..., str] = _git) -> None:
    """Refuse to run while any package file (results aside) is changed or untracked."""
    dirty = run("status", "--porcelain", "--", *CODE_PATHSPEC)
    if dirty:
        raise RuntimeError(f"commit the amendment 2 code before the development run:\n{dirty}")


def main(argv: list[str] | None = None) -> None:
    from benchmarks.longmemeval.scripts import dataset
    from research.abstention.data.longmemeval import VARIANT, build_corpus, development_ids
    from research.abstention.embed import default_device, sentence_transformer_encoder

    parser = argparse.ArgumentParser(description="Amendment 2 development stage and gate")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    if (args.out / "readings.json").exists():
        raise FileExistsError(f"{args.out} already holds a reading; name a new --out")
    ensure_code_committed()
    raw = dataset.load_dataset(VARIANT)
    dev = development_ids(raw)
    dev_raw = [entry for entry in raw if entry["question_id"] in set(dev)]
    corpus = build_corpus(dev_raw, frozenset(dev))
    device = default_device()
    summary = run_development(
        corpus, dev, dev_raw, out=args.out, cache=args.cache, scorers=SCORERS,
        encode_for=lambda spec: sentence_transformer_encoder(spec, device),
        pilot_rows=read_csv_gz(PILOT_ROWS), device=device,
    )  # fmt: skip
    write_json(
        args.out / "versions.json",
        {
            "dataset": dataset.dataset_identity(VARIANT, question_count=len(raw)),
            "libraries": _versions(),
        },
    )
    LOG.info("gate passed: %s", summary["gate_passed"])


if __name__ == "__main__":
    main()
