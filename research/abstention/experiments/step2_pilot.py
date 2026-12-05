"""Step 2 pilot: embed the development split and score every pre-registered memory.

    python -m research.abstention.experiments.step2_pilot                # embed, score, read
    python -m research.abstention.experiments.step2_pilot --analyse-only # re-read rows.csv.gz

The protocol and the F1-F3 decision rules are fixed in ``docs/research/PROPOSAL.md``,
Section 8.1, committed before any embedding was computed. Only development questions and
development haystacks are read. Outputs go to ``research/abstention/results/step2/``.
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from research.abstention.data.longmemeval import Corpus, load_development
from research.abstention.data.memories import MemorySpec, dedup, iter_memories
from research.abstention.embed import (
    BGE_SMALL,
    DEFAULT_CACHE,
    EncoderSpec,
    default_device,
    embed_cached,
    missing_count,
    sentence_transformer_encoder,
)
from research.abstention.experiments.common import (
    BASE_SEED,
    REPO_ROOT,
    environment,
    git_revision,
    read_csv_gz,
    write_csv_gz,
    write_json,
)
from research.abstention.experiments.step2_analysis import K, PilotTable, analyse
from research.abstention.experiments.step2_report import qq_plot, render_summary

Row = dict[str, Any]
FloatArray = NDArray[np.float32]
LOG = logging.getLogger("step2-pilot")

OUT = REPO_ROOT / "research" / "abstention" / "results" / "step2"
TOP = K + 1
SCORE_COLUMNS = tuple(f"s{i:02d}" for i in range(1, TOP + 1))
LABEL_COLUMNS = ("category", "size", "query_id", "haystack_id")


def score_memory(
    memory: MemorySpec,
    vectors: FloatArray,
    row_of: Mapping[str, int],
    query: FloatArray,
    evidence: frozenset[str],
) -> Row:
    """The top ``K + 1`` cosine scores of one memory, and whether its top item is evidence."""
    if len(memory.texts) < TOP:
        raise ValueError(f"{memory.query_id}/{memory.haystack_id}: fewer than {TOP} items")
    rows = np.fromiter((row_of[t] for t in memory.texts), dtype=np.intp, count=len(memory.texts))
    scores = vectors[rows].astype(np.float64) @ query.astype(np.float64)
    order = np.argsort(-scores, kind="stable")[:TOP]
    return {
        "category": memory.category,
        "size": memory.size,
        "query_id": memory.query_id,
        "haystack_id": memory.haystack_id,
        "items": len(memory.texts),
        **{column: float(scores[i]) for column, i in zip(SCORE_COLUMNS, order, strict=True)},
        "top_is_evidence": memory.texts[int(order[0])] in evidence,
    }


def _embed(
    corpus: Corpus, dev: Sequence[str], spec: EncoderSpec, cache: Path, device: str
) -> tuple[FloatArray, dict[str, int], dict[str, FloatArray], Row]:
    items = sorted({text for texts in corpus.sessions.values() for text in texts})
    queries = dedup(spec.query_prefix + corpus.questions[q].text for q in dev)
    directory = cache / spec.cache_name
    fresh = missing_count(items, spec, directory) + missing_count(queries, spec, directory)
    encode = sentence_transformer_encoder(spec, device)
    start = time.perf_counter()
    item_vectors = embed_cached(items, spec, encode, directory)
    query_vectors = embed_cached(queries, spec, encode, directory)
    seconds = time.perf_counter() - start
    by_query = dict(zip(queries, query_vectors, strict=True))
    vectors = {q: by_query[spec.query_prefix + corpus.questions[q].text] for q in dev}
    timing = {
        "items": len(items),
        "queries": len(queries),
        "encoded_now": fresh,
        "seconds": round(seconds, 1),
        "device": device,
    }
    return item_vectors, {t: i for i, t in enumerate(items)}, vectors, timing


def score_all(
    corpus: Corpus, dev: Sequence[str], spec: EncoderSpec, cache: Path, device: str
) -> tuple[list[Row], Row]:
    vectors, row_of, queries, timing = _embed(corpus, dev, spec, cache, device)
    rows = []
    for count, memory in enumerate(iter_memories(corpus, dev), start=1):
        evidence = corpus.questions[memory.query_id].evidence_texts
        rows.append(score_memory(memory, vectors, row_of, queries[memory.query_id], evidence))
        if count % 500 == 0:
            LOG.info("scored %d memories", count)
    return rows, timing


def table_from_rows(rows: Sequence[Mapping[str, str]]) -> PilotTable:
    def column(name: str) -> NDArray[np.str_]:
        return np.array([row[name] for row in rows])

    top = np.array([[float(row[c]) for c in SCORE_COLUMNS] for row in rows], dtype=np.float64)
    evidence = np.array([row["top_is_evidence"] == "True" for row in rows], dtype=np.bool_)
    return PilotTable(column("category"), column("size"), column("query_id"), top, evidence)


def _versions() -> dict[str, str]:
    import sentence_transformers
    import torch
    import transformers

    return {
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "sentence_transformers": sentence_transformers.__version__,
    }


def run(out: Path, cache: Path, device: str) -> None:
    corpus, dev, identity = load_development()
    out.mkdir(parents=True, exist_ok=True)
    (out / "dev_question_ids.txt").write_text("\n".join(dev) + "\n")
    rows, timing = score_all(corpus, dev, BGE_SMALL, cache, device)
    write_csv_gz(out / "rows.csv.gz", rows)
    write_json(
        out / "manifest.json",
        {
            "purpose": "Step 2 pilot, development split only (PROPOSAL.md, Section 8.1)",
            "base_seed": BASE_SEED,
            "dataset": identity,
            "development_questions": len(dev),
            "encoder": asdict(BGE_SMALL),
            "embedding": timing,
            "memories": len(rows),
            "git": git_revision(),
            "environment": {**environment(), **_versions()},
        },
    )


def read(out: Path) -> None:
    """Apply the pre-registered readings to ``rows.csv.gz`` and write the report."""
    table = table_from_rows(read_csv_gz(out / "rows.csv.gz"))
    readings = analyse(table)
    write_csv_gz(out / "rates.csv.gz", readings["rates"])
    write_json(out / "readings.json", {k: v for k, v in readings.items() if k != "rates"})
    qq_plot(table, out / "qq_ia.png")
    manifest = json.loads((out / "manifest.json").read_text())
    (out / "SUMMARY.md").write_text(render_summary(readings, manifest))
    LOG.info("decisions: %s", readings["decisions"])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Step 2 pilot")
    parser.add_argument("--analyse-only", action="store_true", help="re-read rows.csv.gz")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    if not args.analyse_only:
        run(args.out, args.cache, default_device())
    read(args.out)


if __name__ == "__main__":
    main()
