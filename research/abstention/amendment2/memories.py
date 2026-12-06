"""The memories of the Amendment 2 line (``docs/research/PROPOSAL.md``, 8.2.8).

- Sizes ``N0, 3x, 10x, 30x, 100x``, nested: one permutation per memory,
  ``cell_rng("step2-tenfold", category, query_id, haystack_id)``, whole pool sessions added
  in that order with text dedup; size ``m`` is the state when the deduplicated count first
  reaches ``m * N0``. The development ``10x`` memories are the pilot's (8.1).
- Growth pool: every session of the split's haystacks, sorted by id, less the query's
  haystack, the target haystack, the query's answer sessions and every session holding one
  of its evidence texts (and, for II-a, one of the II-a evidence texts).
- I-a: 5 foreign haystacks per question (8.1). I-b: own haystack less evidence, ``N0`` only.
  III: answerable questions, own haystack. II-a: abstention questions, own haystack, evidence
  every turn of their answer sessions.
- Calibration pairs: every eligible (question, foreign haystack) pair at ``N0`` (8.2.3).
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from research.abstention.data.longmemeval import Corpus, Question
from research.abstention.data.memories import (
    CorpusIndex,
    _is_foreign,
    foreign_haystacks,
    haystack,
)
from research.abstention.experiments.common import cell_rng

SIZES: tuple[str, ...] = ("N0", "3x", "10x", "30x", "100x")
FACTOR: Mapping[str, int] = MappingProxyType({"N0": 1, "3x": 3, "10x": 10, "30x": 30, "100x": 100})
I_A, I_B, III, II_A = "I-a", "I-b", "III", "II-a"
NO_TEXTS: frozenset[str] = frozenset()

CalibrationPair = tuple[str, str, tuple[str, ...]]


class MemoryTooSmall(ValueError):  # noqa: N818 - the name fixed by the module spec
    """The growth pool cannot bring a memory to its largest size (8.2.8: stop, no verdict)."""


@dataclass(frozen=True)
class GrownMemory:
    """One memory at every size: the memory at size ``s`` is ``items[:cuts[s]]``."""

    category: str
    query_id: str
    haystack_id: str
    items: tuple[str, ...]
    cuts: Mapping[str, int]
    sessions_added: Mapping[str, int]
    pool_sessions: int
    evidence: frozenset[str]


def memory_sha(items: Sequence[str]) -> str:
    """SHA-256 of the newline-joined items: every scorer sees the same memory (8.2.8)."""
    return hashlib.sha256("\n".join(items).encode("utf-8")).hexdigest()


def ii_a_evidence(corpus: Corpus, question: Question) -> frozenset[str]:
    """Every turn text of the question's answer sessions (8.2.8, II-a)."""
    return frozenset(
        text for session_id in question.answer_session_ids for text in corpus.sessions[session_id]
    )


def _sessions_holding(index: CorpusIndex, texts: Iterable[str]) -> frozenset[str]:
    return NO_TEXTS.union(*(index.sessions_with_text.get(text, NO_TEXTS) for text in texts))


def _growth_pool(
    index: CorpusIndex, query_id: str, target_id: str, evidence: frozenset[str]
) -> tuple[str, ...]:
    """Sorted split sessions less the forbidden sessions of 8.1 (and of ``evidence``)."""
    query = index.corpus.questions[query_id]
    forbidden = (
        index.haystack_sessions[query_id]
        | index.haystack_sessions[target_id]
        | query.answer_session_ids
        | index.evidence_sessions(query)
        | _sessions_holding(index, evidence)
    )
    return tuple(sid for sid in index.session_ids if sid not in forbidden)


def _targets(sizes: Sequence[str], n0: int) -> dict[str, int]:
    unknown = [size for size in sizes if size not in FACTOR]
    if not sizes or unknown:
        raise ValueError(f"sizes must be a non-empty subset of {SIZES}, got {tuple(sizes)}")
    return {size: FACTOR[size] * n0 for size in sizes}


def _grow_states(
    base: tuple[str, ...], sessions: Iterator[tuple[str, ...]], targets: Mapping[str, int]
) -> tuple[tuple[str, ...], dict[str, int], dict[str, int]]:
    """Items, then per size the item count and sessions added when its target is first met."""
    grown = dict.fromkeys(base)
    cuts: dict[str, int] = {}
    added: dict[str, int] = {}
    count = 0
    for size, target in sorted(targets.items(), key=lambda item: item[1]):
        while len(grown) < target:
            session = next(sessions, None)
            if session is None:
                raise MemoryTooSmall(f"pool too small for {target} items ({size})")
            grown.update(dict.fromkeys(session))
            count += 1
        cuts[size] = len(grown)
        added[size] = count
    return tuple(grown), cuts, added


def grow(
    index: CorpusIndex,
    base: tuple[str, ...],
    query_id: str,
    target_id: str,
    category: str,
    sizes: Sequence[str] = SIZES,
    *,
    evidence: frozenset[str] = NO_TEXTS,
) -> GrownMemory:
    """``base`` grown with whole pool sessions through every size, as ``tenfold`` (8.1).

    ``evidence`` is the memory's evidence; sessions holding one of its texts are also left
    out of the pool (needed for II-a, a no-op for III). Raises ``MemoryTooSmall`` when the
    largest size cannot be reached.
    """
    targets = _targets(sizes, len(base))
    pool = _growth_pool(index, query_id, target_id, evidence)
    order = cell_rng("step2-tenfold", category, query_id, target_id).permutation(len(pool))
    sessions = (index.corpus.sessions[pool[int(position)]] for position in order)
    try:
        items, cuts, added = _grow_states(base, sessions, targets)
    except MemoryTooSmall as error:
        raise MemoryTooSmall(f"{category} {query_id}/{target_id}: {error}") from error
    return GrownMemory(
        category=category,
        query_id=query_id,
        haystack_id=target_id,
        items=items,
        cuts=MappingProxyType({size: cuts[size] for size in sizes}),
        sessions_added=MappingProxyType({size: added[size] for size in sizes}),
        pool_sessions=len(pool),
        evidence=evidence,
    )


def _without_evidence(corpus: Corpus, question: Question) -> GrownMemory:
    """I-b: own haystack less answer sessions and evidence texts, ``N0`` only (8.1)."""
    qid = question.question_id
    items = haystack(corpus, qid, question.answer_session_ids, question.evidence_texts)
    return GrownMemory(
        category=I_B,
        query_id=qid,
        haystack_id=qid,
        items=items,
        cuts=MappingProxyType({"N0": len(items)}),
        sessions_added=MappingProxyType({"N0": 0}),
        pool_sessions=0,
        evidence=NO_TEXTS,
    )


def _own_memories(index: CorpusIndex, question: Question) -> Iterator[GrownMemory]:
    corpus, qid = index.corpus, question.question_id
    own = haystack(corpus, qid)
    if question.is_abstention:
        yield grow(index, own, qid, qid, II_A, evidence=ii_a_evidence(corpus, question))
        return
    yield _without_evidence(corpus, question)
    yield grow(index, own, qid, qid, III, evidence=question.evidence_texts)


def _split_memories(index: CorpusIndex, question_ids: Sequence[str]) -> Iterator[GrownMemory]:
    for qid in question_ids:
        for target_id in foreign_haystacks(index, qid, question_ids):
            yield grow(index, haystack(index.corpus, target_id), qid, target_id, I_A)
        yield from _own_memories(index, index.corpus.questions[qid])


def _check_unique(question_ids: Sequence[str]) -> None:
    if len(set(question_ids)) != len(question_ids):
        raise ValueError("question_ids holds duplicate ids")


def split_memories(corpus: Corpus, question_ids: Sequence[str]) -> Iterator[GrownMemory]:
    """Every memory of a split, question by question in the given order (8.2.8).

    Per question: its 5 I-a memories (in the pilot's order), then I-b and III for an
    answerable question, or II-a for an abstention question.
    """
    _check_unique(question_ids)
    return _split_memories(CorpusIndex.build(corpus), tuple(question_ids))


def _pairs(corpus: Corpus, question_ids: Sequence[str]) -> Iterator[CalibrationPair]:
    index = CorpusIndex.build(corpus)
    ordered = sorted(question_ids)
    bases = {qid: haystack(corpus, qid) for qid in ordered}
    for query_id in ordered:
        query = corpus.questions[query_id]
        for target_id in ordered:
            if target_id != query_id and _is_foreign(index, query, target_id):
                yield query_id, target_id, bases[target_id]


def calibration_pairs(corpus: Corpus, question_ids: Sequence[str]) -> Iterator[CalibrationPair]:
    """Every eligible (query, foreign haystack, items) at ``N0``, by query then haystack id.

    Eligibility as in 8.1; abstention queries included (8.2.3).
    """
    _check_unique(question_ids)
    return _pairs(corpus, tuple(question_ids))
