"""Tests for the LongMemEval loader, split and turn texts of the Step 2 pilot."""

from __future__ import annotations

import hashlib

import pytest

from research.abstention.data.longmemeval import (
    build_corpus,
    development_ids,
    evidence_texts,
    load_development,
    normalise,
    turn_text,
)
from tests.unit.research.abstention_toy_data import entry, toy_raw, turn


def test_normalise_strips_and_collapses_whitespace() -> None:
    assert normalise("  a \n\t b  c ") == "a b c"


def test_turn_text_prefixes_the_capitalised_role() -> None:
    assert turn_text(turn("assistant", " Sure,\n here ")) == "Assistant: Sure, here"


def test_turn_text_drops_empty_content() -> None:
    assert turn_text(turn("user", " \n\t")) is None


def test_evidence_texts_are_the_flagged_turns_of_answer_sessions() -> None:
    raw = toy_raw()[0]

    assert evidence_texts(raw) == frozenset({"User: evidence 0"})


def test_evidence_texts_fall_back_to_whole_answer_sessions_without_flags() -> None:
    sessions = {"s": [turn("user", "one"), turn("assistant", "two")], "t": [turn("user", "x")]}

    texts = evidence_texts(entry("q_abs", sessions, ["s"]))

    assert texts == frozenset({"User: one", "Assistant: two"})


def test_evidence_texts_reject_an_answer_session_outside_the_haystack() -> None:
    with pytest.raises(ValueError, match="not in the haystack"):
        evidence_texts(entry("q", {"s": [turn("user", "x")]}, ["missing"]))


def _ids(question_type: str, count: int, suffix: str = "") -> list[dict[str, object]]:
    return [entry(f"{question_type}{i}{suffix}", {}, [], question_type) for i in range(count)]


def test_development_split_takes_forty_percent_of_every_stratum_rounded_half_up() -> None:
    raw = _ids("a", 10) + _ids("a", 5, "_abs") + _ids("b", 3) + _ids("c", 1)

    dev = development_ids(raw)

    assert sum(qid.startswith("a") and not qid.endswith("_abs") for qid in dev) == 4
    assert sum(qid.endswith("_abs") for qid in dev) == 2
    assert sum(qid.startswith("b") for qid in dev) == 1
    assert sum(qid.startswith("c") for qid in dev) == 0


def test_development_split_orders_each_stratum_by_sha256() -> None:
    raw = _ids("a", 10)
    digest = sorted((hashlib.sha256(f"a{i}".encode()).hexdigest(), f"a{i}") for i in range(10))

    assert set(development_ids(raw)) == {qid for _, qid in digest[:4]}


def test_corpus_keeps_only_the_requested_questions_and_their_sessions() -> None:
    corpus = build_corpus(toy_raw(), frozenset({"q0", "q3"}))

    assert set(corpus.questions) == {"q0", "q3"}
    assert set(corpus.sessions) == {"a0", "f0", "f1", "f2", "a3", "f9", "f10", "f11"}
    assert corpus.sessions["a0"] == ("User: evidence 0", "Assistant: plain 0")
    assert corpus.questions["q0"].answer_session_ids == frozenset({"a0"})


def test_corpus_rejects_a_session_id_with_two_contents() -> None:
    first = entry("q0", {"s": [turn("user", "x")]}, ["s"])
    second = entry("q1", {"s": [turn("user", "y")]}, ["s"])

    with pytest.raises(ValueError, match="two different contents"):
        build_corpus([first, second], frozenset({"q0", "q1"}))


def test_corpus_reports_missing_questions() -> None:
    with pytest.raises(ValueError, match="not in the dataset"):
        build_corpus(toy_raw(), frozenset({"q0", "nope"}))


def test_abstention_flag_follows_the_id_suffix() -> None:
    raw = [entry("x_abs", {"s": [turn("user", "u")]}, ["s"])]

    question = build_corpus(raw, frozenset({"x_abs"})).questions["x_abs"]

    assert question.is_abstention


# Excluded since the freeze review of 2026-12-06 (PROPOSAL.md 8.2.15): load_development
# parses the whole LongMemEval-S file, held-out entries included. Nothing held-out is
# scored, but the run of 8.2.10 is the only read of held-out LongMemEval (7.2), so the
# test stays out of every run until the held-out run is done.
@pytest.mark.skip(reason="parses held-out entries; excluded until the held-out run (8.2.15)")
def test_pinned_dataset_gives_the_committed_development_split() -> None:
    try:
        corpus, dev, identity = load_development()
    except FileNotFoundError:
        pytest.skip("LongMemEval-S is not downloaded")

    assert len(dev) == 199
    assert sum(corpus.questions[qid].is_abstention for qid in dev) == 11
    assert identity["variant"] == "s"
