"""Tests for the Step 2 memories: I-a pairing, I-b removal and the 10x draw."""

from __future__ import annotations

import pytest

from research.abstention.data.longmemeval import Corpus, build_corpus
from research.abstention.data.memories import (
    CorpusIndex,
    dedup,
    foreign_haystacks,
    haystack,
    iter_memories,
    tenfold,
)
from tests.unit.research.abstention_toy_data import toy_raw

QUESTION_IDS = tuple(f"q{n}" for n in range(7))


def _corpus() -> Corpus:
    return build_corpus(toy_raw(), frozenset((*QUESTION_IDS, "pool")))


def test_dedup_keeps_the_first_occurrence_in_order() -> None:
    assert dedup(["b", "a", "b", "c", "a"]) == ("b", "a", "c")


def test_haystack_concatenates_sessions_and_drops_what_is_asked() -> None:
    corpus = _corpus()

    full = haystack(corpus, "q0")
    removed = haystack(corpus, "q1", drop_sessions=frozenset({"a1"}))

    assert full[:2] == ("User: evidence 0", "Assistant: plain 0")
    assert len(full) == 8
    assert "User: evidence 1" not in removed
    assert "User: evidence 0" in removed


def test_haystack_drops_turns_equal_to_evidence_text() -> None:
    corpus = _corpus()

    kept = haystack(corpus, "q1", drop_texts=frozenset({"User: evidence 0"}))

    assert "User: evidence 0" not in kept
    assert "Assistant: plain 0" in kept


def test_foreign_haystacks_exclude_answer_sessions_and_evidence_copies() -> None:
    index = CorpusIndex.build(_corpus())

    chosen = foreign_haystacks(index, "q0", QUESTION_IDS, count=4)

    assert set(chosen) == {"q3", "q4", "q5", "q6"}


def test_foreign_haystacks_are_seeded_by_the_query() -> None:
    index = CorpusIndex.build(_corpus())

    first = foreign_haystacks(index, "q3", QUESTION_IDS, count=3)
    second = foreign_haystacks(index, "q3", QUESTION_IDS, count=3)

    assert first == second
    assert "q3" not in first
    assert len(set(first)) == 3


def test_foreign_haystacks_fail_when_too_few_are_eligible() -> None:
    index = CorpusIndex.build(_corpus())

    with pytest.raises(ValueError, match="eligible"):
        foreign_haystacks(index, "q0", QUESTION_IDS, count=5)


def test_tenfold_reaches_ten_times_the_base_and_keeps_it() -> None:
    index = CorpusIndex.build(_corpus())
    base = haystack(index.corpus, "q4")

    grown = tenfold(index, base, query_id="q0", target_id="q4", category="I-a")

    assert grown[: len(base)] == base
    assert len(grown) >= 10 * len(base)
    assert len(set(grown)) == len(grown)


def test_tenfold_excludes_the_query_and_target_sessions_and_evidence() -> None:
    index = CorpusIndex.build(_corpus())
    corpus = index.corpus
    base = haystack(corpus, "q4")

    grown = set(tenfold(index, base, query_id="q0", target_id="q4", category="I-a"))
    added = grown - set(base)
    forbidden = {"a0", "copy0", *corpus.questions["q0"].haystack_session_ids}

    for session_id in forbidden:
        assert not added & set(corpus.sessions[session_id])


def test_tenfold_fails_when_the_pool_is_too_small() -> None:
    index = CorpusIndex.build(_corpus())
    base = tuple(f"x{i}" for i in range(20))

    with pytest.raises(ValueError, match="pool"):
        tenfold(index, base, query_id="q0", target_id="q4", category="I-a")


def test_iter_memories_builds_every_category_and_size() -> None:
    corpus = _corpus()

    memories = list(iter_memories(corpus, ("q3", "q4"), count=1))

    kinds = sorted({(m.category, m.size) for m in memories})
    assert kinds == [("I-a", "10x"), ("I-a", "N0"), ("I-b", "N0"), ("III", "10x"), ("III", "N0")]
    assert sum(m.category == "I-a" for m in memories) == 2 * 1 * 2
    ib = next(m for m in memories if m.category == "I-b" and m.query_id == "q3")
    assert "User: evidence 3" not in ib.texts
