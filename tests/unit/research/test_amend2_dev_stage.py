"""Tests for the Amendment 2 development-stage runner (``docs/research/PROPOSAL.md``, 8.2.9).

Toy corpus, a fake dense encoder and BM25; nothing real is loaded or embedded.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from research.abstention.amendment2.estimator import depth_floor
from research.abstention.amendment2.memories import calibration_pairs, split_memories
from research.abstention.amendment2.resamples import development_draws
from research.abstention.amendment2.rows import nested_readings, pair_reading, score_columns
from research.abstention.data.longmemeval import Corpus, build_corpus
from research.abstention.embed import EncoderSpec
from research.abstention.experiments import amend2_dev as dev
from research.abstention.experiments.amend2_dev_report import render_summary
from tests.unit.research.abstention_toy_data import answer_session, entry, filler, turn

IDS = (*(f"q{n}" for n in range(7)), "q7_abs")
FAKE = EncoderSpec("fake/model", "0" * 40, query_prefix="q: ", item_prefix="p: ")
FILLERS_PER_HAYSTACK = 12  # 26 items per haystack: every memory reaches the 21 stored scores
POOL_SESSIONS = range(100, 1600)  # 3,000 pool items: enough for 100x of 26


def _haystack(n: int, first: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
    start = FILLERS_PER_HAYSTACK * n
    return {**first, **{f"f{i}": filler(i) for i in range(start, start + FILLERS_PER_HAYSTACK)}}


def _raw() -> list[dict[str, Any]]:
    """Seven answerable questions, one abstention question and a pool large enough for 100x."""
    raw = [entry(f"q{n}", _haystack(n, {f"a{n}": answer_session(n)}), [f"a{n}"]) for n in range(7)]
    abstention = {"a7": [turn("user", "abs 7 a"), turn("assistant", "abs 7 b")]}
    raw.append(entry("q7_abs", _haystack(7, abstention), ["a7"]))
    pool = {f"f{i}": filler(i) for i in POOL_SESSIONS}
    return [*raw, entry("pool", pool, ["f100"], question_type="pool")]


@pytest.fixture(scope="module")
def corpus() -> Corpus:
    return build_corpus(_raw(), frozenset((*IDS, "pool")))


def _fake_encode(texts: Sequence[str]) -> np.ndarray:
    digests = [hashlib.sha256(t.encode()).digest() for t in texts]
    vectors = np.array([[b - 127.5 for b in d] for d in digests], dtype=np.float32)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def _fake_scores(table: dev.ItemTable) -> dev.QueryScores:
    values = np.array([int(hashlib.sha256(t.encode()).hexdigest()[:8], 16) for t in table.texts])
    return lambda query_id: (values % 1000).astype(np.float64) / 1000.0 + len(query_id) * 1e-3


def test_item_table_holds_every_split_text_once_sorted(corpus: Corpus) -> None:
    table = dev.ItemTable.build(corpus)

    expected = sorted({text for texts in corpus.sessions.values() for text in texts})
    assert list(table.texts) == expected
    assert all(table.row[text] == i for i, text in enumerate(table.texts))


def test_indexed_split_maps_back_to_the_grown_memories(corpus: Corpus) -> None:
    table = dev.ItemTable.build(corpus)

    split = dev.index_split(corpus, IDS, table)

    grown = list(split_memories(corpus, IDS))
    assert [m.category for m in split.memories] == [m.category for m in grown]
    for indexed, memory in zip(split.memories, grown, strict=True):
        assert tuple(table.texts[i] for i in indexed.rows) == memory.items
        assert dict(indexed.cuts) == dict(memory.cuts)
        assert indexed.evidence.tolist() == [t in memory.evidence for t in memory.items]
    pairs = list(calibration_pairs(corpus, IDS))
    assert [(p.query_id, p.haystack_id) for p in split.pairs] == [(q, h) for q, h, _ in pairs]
    assert split.unbuilt == ()


def test_scored_rows_equal_the_row_readings_of_the_memory_texts(corpus: Corpus) -> None:
    table = dev.ItemTable.build(corpus)
    split = dev.index_split(corpus, IDS, table)
    score_of = _fake_scores(table)

    rows, pair_rows = dev.score_split(split, table, score_of, require_positive_top=False)

    memory = next(iter(split_memories(corpus, IDS)))
    scores = score_of(memory.query_id)[[table.row[t] for t in memory.items]]
    flags = np.array([t in memory.evidence for t in memory.items])
    expected = nested_readings(
        scores, flags, memory.items, memory.cuts, require_positive_top=False
    )
    first = [r for r in rows if (r["query_id"], r["haystack_id"]) == (memory.query_id,
             memory.haystack_id) and r["category"] == memory.category]  # fmt: skip
    assert [r["size"] for r in first] == list(memory.cuts)
    for row in first:
        assert {k: row[k] for k in expected[row["size"]]} == expected[row["size"]]
    q, h, items = next(iter(calibration_pairs(corpus, IDS)))
    pair_scores = score_of(q)[[table.row[t] for t in items]]
    assert {k: pair_rows[0][k] for k in pair_reading(pair_scores, items)} == pair_reading(
        pair_scores, items
    )


def test_dense_scores_are_float64_dots_of_prefixed_embeddings(
    corpus: Corpus, tmp_path: Path
) -> None:
    table = dev.ItemTable.build(corpus)

    score_of, timing = dev.dense_scores(FAKE, corpus, IDS, table, tmp_path, _fake_encode)

    items = _fake_encode([FAKE.item_prefix + t for t in table.texts]).astype(np.float64)
    query = _fake_encode([FAKE.query_prefix + corpus.questions["q3"].text])[0].astype(np.float64)
    np.testing.assert_allclose(score_of("q3"), items @ query, rtol=0, atol=1e-12)
    assert timing["items"] == len(table.texts) and timing["queries"] == len(IDS)
    assert timing["cache_keys_before"] == 0 and timing["cache_keys_after"] == len(table.texts) + 8


def test_deepened_pairs_store_every_score_above_the_lowest_used_threshold(
    corpus: Corpus,
) -> None:
    table = dev.ItemTable.build(corpus)
    split = dev.index_split(corpus, IDS, table)
    score_of = _fake_scores(table)
    _, pairs = dev.score_split(split, table, score_of, require_positive_top=False)

    deep, depth = dev.deepen_pairs(split, table, score_of, pairs, "fake", IDS)

    floor = depth_floor(dev._calibration(pairs), development_draws("fake", len(IDS)))
    above = [int(np.count_nonzero(score_of(p.query_id)[p.rows] > floor)) for p in split.pairs]
    k = max(21, max(above) + 1)
    assert depth == {
        "t_low": floor, "alpha": 0.10, "resamples": 2000, "k": k,
        "pairs_needing_more_than_21": sum(a >= 21 for a in above),
        "largest_count_above_t_low": max(above),
    }  # fmt: skip
    for pair, shallow, row in zip(split.pairs, pairs, deep, strict=True):
        assert row == {"query_id": pair.query_id, "haystack_id": pair.haystack_id,
                       **pair_reading(score_of(pair.query_id)[pair.rows],
                                      [table.texts[i] for i in pair.rows], depth=k)}  # fmt: skip
        assert all(row[c] == shallow[c] for c in score_columns(21))
        assert row[f"s{k:02d}"] <= floor


def test_deepened_pairs_need_every_development_question_in_the_calibration(
    corpus: Corpus,
) -> None:
    table = dev.ItemTable.build(corpus)
    split = dev.index_split(corpus, IDS, table)
    score_of = _fake_scores(table)
    _, pairs = dev.score_split(split, table, score_of, require_positive_top=False)

    with pytest.raises(ValueError, match="development"):
        dev.deepen_pairs(split, table, score_of, pairs, "fake", (*IDS, "q99"))


def _pilot_and_new() -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    pilot = [
        {"category": "I-a", "size": "N0", "query_id": "q", "haystack_id": "h", "items": "30",
         **{f"s{i:02d}": str(1.0 - i / 100) for i in range(1, 22)}, "top_is_evidence": "False"},
        {"category": "III", "size": "10x", "query_id": "q", "haystack_id": "q", "items": "300",
         **{f"s{i:02d}": str(1.0 - i / 100) for i in range(1, 22)}, "top_is_evidence": "True"},
    ]  # fmt: skip
    new = [
        {**{k: v for k, v in row.items() if k != "items"},
         **{f"s{i:02d}": float(row[f"s{i:02d}"]) for i in range(1, 22)},
         "top_is_evidence": row["top_is_evidence"] == "True"}
        for row in pilot
    ]  # fmt: skip
    return pilot, new


ITEMS = {("I-a", "N0", "q", "h"): 30, ("III", "10x", "q", "q"): 300}


def test_regression_check_reports_score_differences_and_evidence_changes() -> None:
    pilot, new = _pilot_and_new()
    new[1] = {**new[1], "top_is_evidence": False, "s05": new[1]["s05"] + 1e-9}

    report = dev.regression_check(new, pilot, ITEMS)

    assert report["pilot_rows"] == 2 and report["matched_rows"] == 2
    assert report["max_abs_score_difference"] == pytest.approx(1e-9)
    assert report["item_count_mismatches"] == 0
    assert report["within_tolerance"] is False
    assert report["top_is_evidence_changes"] == [
        {"category": "III", "size": "10x", "query_id": "q", "haystack_id": "q",
         "pilot": True, "new": False}
    ]  # fmt: skip


def test_regression_check_fails_on_an_item_count_change_alone() -> None:
    pilot, new = _pilot_and_new()

    report = dev.regression_check(new, pilot, {**ITEMS, ("III", "10x", "q", "q"): 301})

    assert report["max_abs_score_difference"] == 0.0
    assert report["item_count_mismatches"] == 1
    assert report["within_tolerance"] is False


def test_regression_check_passes_identical_rows() -> None:
    pilot, new = _pilot_and_new()

    assert dev.regression_check(new, pilot, ITEMS)["within_tolerance"] is True


def test_the_run_refuses_to_start_with_uncommitted_code() -> None:
    calls: list[tuple[str, ...]] = []

    def dirty(*args: str) -> str:
        calls.append(args)
        return "?? research/abstention/amendment2/"

    with pytest.raises(RuntimeError, match="commit the amendment 2 code"):
        dev.ensure_code_committed(dirty)
    assert calls[0][:2] == ("status", "--porcelain")
    assert dev.ensure_code_committed(lambda *args: "") is None


def test_section3_check_counts_unflagged_questions_and_their_suffix() -> None:
    raw = _raw()

    report = dev.section3_check(raw, IDS)

    assert report["questions"] == len(IDS)
    assert report["unflagged"] == ["q7_abs"]
    assert report["all_unflagged_are_abstention"] is True


def test_run_writes_every_output_and_a_gate_verdict(corpus: Corpus, tmp_path: Path) -> None:
    scorers = {"fake": FAKE, "bm25": None}

    summary = dev.run_development(
        corpus, IDS, _raw(), out=tmp_path / "out", cache=tmp_path / "cache",
        scorers=scorers, encode_for=lambda spec: _fake_encode, pilot_rows=None, device="cpu",
    )  # fmt: skip

    out = tmp_path / "out"
    for name in ("memories.csv.gz", "rows_fake.csv.gz", "rows_bm25.csv.gz",
                 "calibration_pairs_fake.csv.gz", "calibration_pairs_bm25.csv.gz",
                 "manifest.json", "readings.json", "SUMMARY.md"):  # fmt: skip
        assert (out / name).exists(), name
    readings = json.loads((out / "readings.json").read_text())
    assert set(readings["scorers"]) == {"fake", "bm25"}
    gate = readings["scorers"]["fake"]["gate"]
    assert set(gate) >= {"pooled", "frr_in_band", "guards_ok"}
    k = readings["scorers"]["fake"]["stored_depth"]["k"]
    pairs = dev.read_csv_gz(out / "calibration_pairs_fake.csv.gz")
    assert [c for c in pairs[0] if c.startswith("s")] == list(score_columns(k))
    assert gate["full_fit"]["guards"]["stored_depth"] == k
    assert summary["gate_passed"] == all(r["gate"]["passed"] for r in readings["scorers"].values())
    assert readings["all_memories_built"] is True
    assert json.loads((out / "manifest.json").read_text())["device"] == "cpu"


def test_run_stores_and_reads_more_than_21_scores_when_t_low_needs_them(
    corpus: Corpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    table = dev.ItemTable.build(corpus)
    split = dev.index_split(corpus, IDS, table)
    score_of, _ = dev.dense_scores(FAKE, corpus, IDS, table, tmp_path / "probe", _fake_encode)
    ranked = [np.sort(score_of(p.query_id)[p.rows])[::-1] for p in split.pairs]
    floor = max(float(r[21]) for r in ranked)  # one pair has exactly 21 scores above it
    seen: list[np.ndarray] = []

    def spy(cal: object, draws: np.ndarray) -> float:
        seen.append(draws)
        return floor

    monkeypatch.setattr(dev, "depth_floor", spy)

    dev.run_development(
        corpus, IDS, _raw(), out=tmp_path / "out", cache=tmp_path / "cache",
        scorers={"fake": FAKE}, encode_for=lambda spec: _fake_encode, pilot_rows=None,
        device="cpu",
    )  # fmt: skip

    fake = json.loads((tmp_path / "out" / "readings.json").read_text())["scorers"]["fake"]
    above = [int(np.count_nonzero(r > floor)) for r in ranked]
    assert fake["stored_depth"]["k"] == 22
    assert fake["stored_depth"]["pairs_needing_more_than_21"] == sum(a == 21 for a in above) > 0
    np.testing.assert_array_equal(seen[0], development_draws("fake", len(IDS)))
    assert fake["gate"]["full_fit"]["guards"]["stored_depth"] == 22
    rows = dev.read_csv_gz(tmp_path / "out" / "calibration_pairs_fake.csv.gz")
    assert [c for c in rows[0] if c.startswith("s")] == list(score_columns(22))
    deepest = {(r["query_id"], r["haystack_id"]): float(r["s22"]) for r in rows}
    for pair, scores in zip(split.pairs, ranked, strict=True):
        assert deepest[(pair.query_id, pair.haystack_id)] == float(scores[21])


def test_summary_lists_the_regression_check_and_each_evidence_change(
    corpus: Corpus, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    dev.run_development(
        corpus, IDS, _raw(), out=out, cache=tmp_path / "cache", scorers={"bm25": None},
        encode_for=lambda spec: _fake_encode, pilot_rows=None, device="cpu",
    )  # fmt: skip
    readings = json.loads((out / "readings.json").read_text())
    manifest = json.loads((out / "manifest.json").read_text())
    pilot, new = _pilot_and_new()
    new[1] = {**new[1], "top_is_evidence": False}
    regression = dev.regression_check(new, pilot, {**ITEMS, ("I-a", "N0", "q", "h"): 31})

    text = render_summary({**readings, "regression": regression}, manifest)

    assert "item-count mismatches 1: **no**" in text
    assert "  - III 10x q / q: pilot True, now False" in text
    assert "- Device: cpu" in text
    depth = readings["scorers"]["bm25"]["stored_depth"]
    assert f"Stored depth (8.2.3): t_low {depth['t_low']:.6f}, k {depth['k']}" in text
    top1 = readings["scorers"]["bm25"]["development"]["0.05"]["sizes"]["10x"]["top1_no_abstention"]
    assert f"| 10x | top-1, no abstention (III) | | {top1:.4f} |" in text
