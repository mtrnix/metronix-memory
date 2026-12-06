"""Tests for the first step of the held-out run (``docs/research/PROPOSAL.md`` 8.2.10).

Toy corpora only; nothing is embedded or scored.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

import pytest

from research.abstention.amendment2.chains import ChainReport, chain_report
from research.abstention.amendment2.memories import calibration_pairs, split_memories
from research.abstention.data.longmemeval import Corpus, build_corpus
from tests.unit.research.abstention_toy_data import answer_session, entry, filler, turn

FILLERS_PER_HAYSTACK = 12  # 26 items per small haystack
BIG_FILLERS = 30  # 76 items in a big haystack: 7,600 at 100x, more than the pool holds
POOL_SESSIONS = range(1000, 2500)  # 3,000 pool items: enough for 100x of 26
BUILDABLE_IDS = (*(f"q{n}" for n in range(7)), "q7_abs")
Sessions = dict[str, list[dict[str, Any]]]


def _small(n: int, first: Sessions) -> Sessions:
    start = FILLERS_PER_HAYSTACK * n
    return {**first, **{f"f{i}": filler(i) for i in range(start, start + FILLERS_PER_HAYSTACK)}}


def _abstention_session(n: int) -> list[dict[str, Any]]:
    return [turn("user", f"abs {n} a"), turn("assistant", f"abs {n} b")]


def _pool() -> dict[str, Any]:
    return entry("pool", {f"f{i}": filler(i) for i in POOL_SESSIONS}, ["f1000"], "pool")


def _buildable() -> Corpus:
    raw = [entry(f"q{n}", _small(n, {f"a{n}": answer_session(n)}), [f"a{n}"]) for n in range(7)]
    raw.append(entry("q7_abs", _small(7, {"a7": _abstention_session(7)}), ["a7"]))
    return build_corpus([*raw, _pool()], frozenset((*BUILDABLE_IDS, "pool")))


def _with_unbuildable() -> Corpus:
    """``q0`` has 4 eligible foreign haystacks; ``q6``'s III and ``q7_abs``'s II-a are too big.

    ``q1`` holds ``q0``'s answer session. ``q6`` and ``q7_abs`` hold every answer session, so
    they are nobody's foreign haystack, and their own haystacks need 7,600 items at 100x.
    """
    answers = {f"a{n}": answer_session(n) for n in range(7)} | {"a7": _abstention_session(7)}
    raw = [entry(f"q{n}", _small(n, {f"a{n}": answers[f"a{n}"]}), [f"a{n}"]) for n in range(6)]
    raw[1] = entry("q1", _small(1, {"a1": answers["a1"], "a0": answers["a0"]}), ["a1"])
    for name, start in (("q6", 5000), ("q7_abs", 6000)):
        own = "a6" if name == "q6" else "a7"
        big = {**answers, **{f"f{i}": filler(i) for i in range(start, start + BIG_FILLERS)}}
        raw.append(entry(name, big, [own]))
    return build_corpus([*raw, _pool()], frozenset((*BUILDABLE_IDS, "pool")))


def test_first_step_lists_every_unbuildable_memory_and_stops_before_any_score() -> None:
    corpus = _with_unbuildable()

    report = chain_report(corpus, BUILDABLE_IDS)

    assert len(report.unbuildable) == 3
    too_few, iii, ii_a = report.unbuildable
    assert too_few.startswith("I-a q0:") and "only 4 eligible foreign haystacks" in too_few
    assert iii.startswith("III q6/q6:") and "7600 items (100x)" in iii
    assert ii_a.startswith("II-a q7_abs/q7_abs:") and "7600 items (100x)" in ii_a


def test_unbuildable_memories_leave_the_other_memories_of_their_question_counted() -> None:
    corpus = _with_unbuildable()

    report = chain_report(corpus, BUILDABLE_IDS)

    # I-a: q1..q5, q6 and q7_abs, 5 each (q0 has too few foreign haystacks).
    assert {report.counts[f"I-a {s}"] for s in ("N0", "3x", "10x", "30x", "100x")} == {35}
    assert report.counts["I-b N0"] == 7  # q0..q6; q6's I-b needs no growth
    assert report.counts["III 100x"] == 6  # q0..q5
    assert "II-a N0" not in report.counts


def test_chain_report_counts_and_headroom_equal_the_grown_memories() -> None:
    corpus = _buildable()
    grown = list(split_memories(corpus, BUILDABLE_IDS))

    report = chain_report(corpus, BUILDABLE_IDS)

    assert report.unbuildable == ()
    assert dict(report.counts) == Counter(f"{m.category} {s}" for m in grown for s in m.cuts)
    expected = min(
        m.pool_sessions / m.sessions_added["100x"] for m in grown if m.category != "I-b"
    )
    assert report.min_headroom == expected
    assert report.pairs == len(list(calibration_pairs(corpus, BUILDABLE_IDS)))


def test_chain_report_is_frozen_and_refuses_duplicate_ids() -> None:
    corpus = _buildable()

    report = chain_report(corpus, BUILDABLE_IDS)

    assert isinstance(report, ChainReport)
    with pytest.raises(AttributeError):
        report.pairs = 0  # type: ignore[misc]
    with pytest.raises(ValueError, match="duplicate"):
        chain_report(corpus, (*BUILDABLE_IDS, "q0"))
