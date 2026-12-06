"""Tests for the Amendment 2 memories (``docs/research/PROPOSAL.md``, 8.2.8).

Nested sizes grown as in the pilot, the II-a memories, and the calibration pairs.
Toy data only.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from typing import Any

import pytest

from research.abstention.amendment2.memories import (
    FACTOR,
    SIZES,
    GrownMemory,
    MemoryTooSmall,
    calibration_pairs,
    grow,
    ii_a_evidence,
    memory_sha,
    split_memories,
)
from research.abstention.data import memories as pilot
from research.abstention.data.longmemeval import Corpus, build_corpus
from research.abstention.data.memories import CorpusIndex, dedup, foreign_haystacks, haystack
from research.abstention.experiments.common import cell_rng
from tests.unit.research.abstention_toy_data import answer_session, entry, filler, toy_raw, turn

SMALL_IDS = tuple(f"q{n}" for n in range(7))
ABSTENTION_ID = "q7_abs"
BIG_IDS = (*SMALL_IDS, ABSTENTION_ID)
EXTRA_FILLERS = range(60, 600)
NESTED = ("N0", "3x", "10x")
NO_TEXTS: frozenset[str] = frozenset()


def _small_corpus() -> Corpus:
    return build_corpus(toy_raw(), frozenset((*SMALL_IDS, "pool")))


def _abstention_entry() -> dict[str, Any]:
    """One flagged turn, so the II-a evidence is wider than ``evidence_texts``."""
    sessions = {
        "a7": [turn("user", "abs 7 a", has_answer=True), turn("assistant", "abs 7 b")],
        **{f"f{i}": filler(i) for i in (21, 22, 23)},
    }
    return entry(ABSTENTION_ID, sessions, ["a7"])


def _big_raw() -> list[dict[str, Any]]:
    """The toy corpus, an abstention question and a pool large enough for 100x."""
    pool = {f"f{i}": filler(i) for i in EXTRA_FILLERS}
    pool["copy7"] = [turn("user", "copy 7 marker"), turn("assistant", "abs 7 b")]
    return [*toy_raw(), _abstention_entry(), entry("pool2", pool, ["f60"], question_type="pool")]


UNFLAGGED_ID = "q8_abs"
HOLDS_UNFLAGGED_TURN, HOLDS_FLAGGED_TURN = "q9", "q10"
MIXED_IDS = (*BIG_IDS, UNFLAGGED_ID, HOLDS_UNFLAGGED_TURN, HOLDS_FLAGGED_TURN)


def _mixed_raw() -> list[dict[str, Any]]:
    """``_big_raw`` plus an abstention question with no flagged turn (as 9 of the 11 on
    development) and two answerable questions whose haystacks hold one turn of ``q7_abs``'s
    answer session: ``q9`` its unflagged turn, ``q10`` its flagged turn.
    """
    a8 = [turn("user", "abs 8 a"), turn("assistant", "abs 8 b")]
    unflagged = entry(UNFLAGGED_ID, {"a8": a8, **{f"f{i}": filler(i) for i in (24, 25)}}, ["a8"])
    holds_b = [turn("user", "other 9"), turn("assistant", "abs 7 b")]
    holds_a = [turn("user", "abs 7 a"), turn("assistant", "other 10")]
    q9 = entry(HOLDS_UNFLAGGED_TURN, {"a9": answer_session(9), "holds7b": holds_b}, ["a9"])
    q10 = entry(HOLDS_FLAGGED_TURN, {"a10": answer_session(10), "holds7a": holds_a}, ["a10"])
    copy8 = [turn("user", "copy 8 marker"), turn("assistant", "abs 8 b")]
    pool3 = entry("pool3", {"copy8": copy8}, ["copy8"], question_type="pool")
    return [*_big_raw(), unflagged, q9, q10, pool3]


@pytest.fixture(scope="module")
def mixed_corpus() -> Corpus:
    return build_corpus(_mixed_raw(), frozenset((*MIXED_IDS, "pool", "pool2", "pool3")))


@pytest.fixture(scope="module")
def mixed_split(mixed_corpus: Corpus) -> tuple[GrownMemory, ...]:
    return tuple(split_memories(mixed_corpus, MIXED_IDS))


@pytest.fixture(scope="module")
def big_corpus() -> Corpus:
    return build_corpus(_big_raw(), frozenset((*BIG_IDS, "pool", "pool2")))


@pytest.fixture(scope="module")
def big_index(big_corpus: Corpus) -> CorpusIndex:
    return CorpusIndex.build(big_corpus)


@pytest.fixture(scope="module")
def big_split(big_corpus: Corpus) -> tuple[GrownMemory, ...]:
    return tuple(split_memories(big_corpus, BIG_IDS))


def _brute_force_pool(
    corpus: Corpus, query_id: str, target_id: str, evidence: frozenset[str]
) -> list[str]:
    query = corpus.questions[query_id]
    texts = query.evidence_texts | evidence
    forbidden = {
        *query.haystack_session_ids,
        *corpus.questions[target_id].haystack_session_ids,
        *query.answer_session_ids,
        *(sid for sid, session in corpus.sessions.items() if texts & set(session)),
    }
    return sorted(sid for sid in corpus.sessions if sid not in forbidden)


def _brute_force_state(
    corpus: Corpus, base: Sequence[str], pool: Sequence[str], key: tuple[str, ...], target: int
) -> tuple[tuple[str, ...], int]:
    """Items and sessions added when the deduplicated count first reaches ``target``."""
    order = cell_rng("step2-tenfold", *key).permutation(len(pool))
    items, added = dedup(base), 0
    while len(items) < target:
        items = dedup((*items, *corpus.sessions[pool[int(order[added])]]))
        added += 1
    return items, added


def _by_key(memories: Sequence[GrownMemory]) -> dict[tuple[str, str, str], GrownMemory]:
    return {(m.category, m.query_id, m.haystack_id): m for m in memories}


def test_sizes_and_factors_are_those_of_8_2_8() -> None:
    assert SIZES == ("N0", "3x", "10x", "30x", "100x")
    assert dict(FACTOR) == {"N0": 1, "3x": 3, "10x": 10, "30x": 30, "100x": 100}


def test_memory_sha_hashes_the_newline_joined_items() -> None:
    assert memory_sha(["User: a", "Assistant: b"]) == (
        "29cd8bc81fe1becd7a343abad3f5e897209d02685ae0c299c12ef143f90c7e92"
    )
    assert memory_sha(()) == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    assert memory_sha(["Assistant: b", "User: a"]) != memory_sha(["User: a", "Assistant: b"])


@pytest.mark.parametrize(
    ("category", "query_id", "target_id"),
    [("I-a", "q0", "q4"), ("I-a", "q5", "q2"), ("III", "q3", "q3"), ("III", "q1", "q1")],
)
def test_grow_ten_x_is_the_pilot_tenfold_for_i_a_and_iii(
    category: str, query_id: str, target_id: str
) -> None:
    index = CorpusIndex.build(_small_corpus())
    base = haystack(index.corpus, target_id)
    evidence = index.corpus.questions[query_id].evidence_texts if category == "III" else NO_TEXTS

    grown = grow(index, base, query_id, target_id, category, NESTED, evidence=evidence)

    expected = pilot.tenfold(index, base, query_id, target_id, category)
    assert grown.items[: grown.cuts["10x"]] == expected


@pytest.mark.parametrize(
    ("category", "query_id", "target_id"),
    [("I-a", "q0", "q5"), ("III", "q1", "q1"), ("II-a", ABSTENTION_ID, ABSTENTION_ID)],
)
def test_grow_matches_a_brute_force_reference_at_every_size(
    big_index: CorpusIndex, category: str, query_id: str, target_id: str
) -> None:
    corpus = big_index.corpus
    question = corpus.questions[query_id]
    evidence = {
        "I-a": NO_TEXTS,
        "III": question.evidence_texts,
        "II-a": ii_a_evidence(corpus, question),
    }[category]
    base = haystack(corpus, target_id)
    pool = _brute_force_pool(corpus, query_id, target_id, evidence)

    grown = grow(big_index, base, query_id, target_id, category, evidence=evidence)

    assert grown.pool_sessions == len(pool)
    assert grown.evidence == evidence
    for size in SIZES:
        key = (category, query_id, target_id)
        items, added = _brute_force_state(corpus, base, pool, key, FACTOR[size] * len(base))
        assert grown.items[: grown.cuts[size]] == items
        assert grown.sessions_added[size] == added


def test_grow_is_nested_deduplicated_and_starts_with_the_base(big_index: CorpusIndex) -> None:
    base = haystack(big_index.corpus, "q4")

    grown = grow(big_index, base, "q0", "q4", "I-a")

    assert (grown.category, grown.query_id, grown.haystack_id) == ("I-a", "q0", "q4")
    assert grown.items[: grown.cuts["N0"]] == base
    assert grown.sessions_added["N0"] == 0
    cuts = [grown.cuts[size] for size in SIZES]
    assert cuts == sorted(cuts)
    assert all(grown.cuts[s] >= FACTOR[s] * len(base) for s in SIZES)
    assert len(grown.items) == grown.cuts["100x"]
    assert len(set(grown.items)) == len(grown.items)


def test_grow_raises_memory_too_small_when_100x_is_unreachable() -> None:
    index = CorpusIndex.build(_small_corpus())
    base = haystack(index.corpus, "q4")

    with pytest.raises(MemoryTooSmall, match="pool"):
        grow(index, base, "q0", "q4", "I-a")
    assert issubclass(MemoryTooSmall, ValueError)


def test_grow_rejects_unknown_or_missing_sizes() -> None:
    index = CorpusIndex.build(_small_corpus())
    base = haystack(index.corpus, "q4")

    with pytest.raises(ValueError, match="size"):
        grow(index, base, "q0", "q4", "I-a", ("N0", "7x"))
    with pytest.raises(ValueError, match="size"):
        grow(index, base, "q0", "q4", "I-a", ())


def test_grown_memory_is_immutable() -> None:
    index = CorpusIndex.build(_small_corpus())
    grown = grow(index, haystack(index.corpus, "q4"), "q0", "q4", "I-a", NESTED)

    with pytest.raises(dataclasses.FrozenInstanceError):
        grown.items = ()  # type: ignore[misc]
    with pytest.raises(TypeError):
        grown.cuts["N0"] = 0  # type: ignore[index]
    with pytest.raises(TypeError):
        grown.sessions_added["N0"] = 1  # type: ignore[index]


def test_ii_a_evidence_is_every_turn_of_the_answer_sessions(big_corpus: Corpus) -> None:
    question = big_corpus.questions[ABSTENTION_ID]

    evidence = ii_a_evidence(big_corpus, question)

    assert evidence == {"User: abs 7 a", "Assistant: abs 7 b"}
    assert question.evidence_texts == {"User: abs 7 a"}


def test_ii_a_growth_forbids_every_session_holding_its_evidence(
    big_corpus: Corpus, big_split: tuple[GrownMemory, ...]
) -> None:
    ii_a = next(m for m in big_split if m.category == "II-a")
    pilot_rule_pool = _brute_force_pool(big_corpus, ABSTENTION_ID, ABSTENTION_ID, NO_TEXTS)

    assert ii_a.pool_sessions == len(pilot_rule_pool) - 1
    assert "copy7" in pilot_rule_pool
    assert "User: copy 7 marker" not in ii_a.items


def test_unflagged_abstention_ii_a_exclusion_adds_nothing_to_the_pilot_rule(
    mixed_corpus: Corpus, mixed_split: tuple[GrownMemory, ...]
) -> None:
    question = mixed_corpus.questions[UNFLAGGED_ID]
    ii_a = _by_key(mixed_split)[("II-a", UNFLAGGED_ID, UNFLAGGED_ID)]
    pilot_rule_pool = _brute_force_pool(mixed_corpus, UNFLAGGED_ID, UNFLAGGED_ID, NO_TEXTS)

    assert ii_a_evidence(mixed_corpus, question) == question.evidence_texts
    assert ii_a.pool_sessions == len(pilot_rule_pool)
    assert "copy8" not in pilot_rule_pool


def test_flagged_abstention_i_a_growth_keeps_the_flagged_only_evidence(
    mixed_corpus: Corpus, mixed_split: tuple[GrownMemory, ...]
) -> None:
    i_a = [m for m in mixed_split if (m.category, m.query_id) == ("I-a", ABSTENTION_ID)]

    assert len(i_a) == pilot.FOREIGN_PAIRINGS
    for memory in i_a:
        pool = _brute_force_pool(mixed_corpus, ABSTENTION_ID, memory.haystack_id, NO_TEXTS)
        assert "copy7" in pool
        assert memory.pool_sessions == len(pool)


def test_flagged_abstention_eligibility_keeps_the_flagged_only_evidence(
    mixed_corpus: Corpus,
) -> None:
    pairs = list(calibration_pairs(mixed_corpus, MIXED_IDS))

    targets = {target for query, target, _ in pairs if query == ABSTENTION_ID}
    assert HOLDS_UNFLAGGED_TURN in targets
    assert HOLDS_FLAGGED_TURN not in targets


def test_split_memories_follow_the_question_order_and_categories(
    big_index: CorpusIndex, big_split: tuple[GrownMemory, ...]
) -> None:
    expected: list[tuple[str, str, str]] = []
    for qid in BIG_IDS:
        targets = foreign_haystacks(big_index, qid, BIG_IDS)
        expected += [("I-a", qid, target) for target in targets]
        own = ["II-a"] if qid == ABSTENTION_ID else ["I-b", "III"]
        expected += [(category, qid, qid) for category in own]

    assert [(m.category, m.query_id, m.haystack_id) for m in big_split] == expected


def test_split_memories_reproduce_every_pilot_memory(
    big_corpus: Corpus, big_split: tuple[GrownMemory, ...]
) -> None:
    ours = _by_key(big_split)
    specs = list(pilot.iter_memories(big_corpus, BIG_IDS))

    assert {(s.category, s.size) for s in specs} == {
        ("I-a", "N0"),
        ("I-a", "10x"),
        ("I-b", "N0"),
        ("III", "N0"),
        ("III", "10x"),
    }
    for spec in specs:
        memory = ours[(spec.category, spec.query_id, spec.haystack_id)]
        assert memory.items[: memory.cuts[spec.size]] == spec.texts


def test_split_memories_set_the_fields_of_each_category(
    big_corpus: Corpus, big_split: tuple[GrownMemory, ...]
) -> None:
    ours = _by_key(big_split)
    question = big_corpus.questions["q3"]
    ib, iii = ours[("I-b", "q3", "q3")], ours[("III", "q3", "q3")]
    ii_a = ours[("II-a", ABSTENTION_ID, ABSTENTION_ID)]
    ia = next(m for m in big_split if m.category == "I-a")

    assert dict(ib.cuts) == {"N0": len(ib.items)}
    assert (dict(ib.sessions_added), ib.pool_sessions, ib.evidence) == ({"N0": 0}, 0, NO_TEXTS)
    assert ib.items == haystack(
        big_corpus, "q3", question.answer_session_ids, question.evidence_texts
    )
    assert iii.evidence == question.evidence_texts
    assert ia.evidence == NO_TEXTS
    assert tuple(ia.cuts) == tuple(iii.cuts) == tuple(ii_a.cuts) == SIZES
    assert ii_a.items[: ii_a.cuts["N0"]] == haystack(big_corpus, ABSTENTION_ID)
    assert ii_a.evidence == ii_a_evidence(big_corpus, big_corpus.questions[ABSTENTION_ID])


def test_calibration_pairs_enumerate_eligible_foreign_pairs_in_order() -> None:
    corpus = _small_corpus()

    pairs = list(calibration_pairs(corpus, tuple(reversed(SMALL_IDS))))

    keys = [(query, target) for query, target, _ in pairs]
    expected = [
        (q, h)
        for q in SMALL_IDS
        for h in SMALL_IDS
        if q != h and (q, h) not in {("q0", "q1"), ("q0", "q2")}
    ]
    assert keys == expected
    assert all(items == haystack(corpus, target) for _, target, items in pairs)


def test_calibration_pairs_include_abstention_queries_and_haystacks(big_corpus: Corpus) -> None:
    pairs = list(calibration_pairs(big_corpus, BIG_IDS))

    as_query = [target for query, target, _ in pairs if query == ABSTENTION_ID]
    as_target = [query for query, target, _ in pairs if target == ABSTENTION_ID]
    assert as_query == list(SMALL_IDS)
    assert as_target == list(SMALL_IDS)


def test_duplicate_question_ids_are_rejected_before_any_memory_is_built() -> None:
    corpus = _small_corpus()
    ids = ("q3", "q4", "q3")

    with pytest.raises(ValueError, match="duplicate"):
        split_memories(corpus, ids)
    with pytest.raises(ValueError, match="duplicate"):
        calibration_pairs(corpus, ids)
