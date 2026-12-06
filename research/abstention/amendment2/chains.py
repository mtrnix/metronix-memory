"""The first step of the held-out run (``docs/research/PROPOSAL.md`` 8.2.10, "Running it").

"First, before any text is embedded or scored: build every held-out memory's session chain
from ids alone ... If a memory cannot reach :math:`100N_0`, the run stops here, before any
score exists." and "A memory that cannot be built stops the run."

Every memory's chain is grown separately (``memories.grow``), so every memory that cannot be
built is named, including the I-a memories of a question with fewer than 5 eligible foreign
haystacks. Texts are read and compared (deduplication, eligibility, forbidden sessions);
nothing is embedded or scored, and no grown memory is kept.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from research.abstention.amendment2.memories import (
    I_A,
    GrownMemory,
    MemoryTooSmall,
    _own_memories,
    calibration_pairs,
    grow,
)
from research.abstention.data.longmemeval import Corpus, Question
from research.abstention.data.memories import CorpusIndex, foreign_haystacks, haystack

LARGEST_SIZE = "100x"


@dataclass(frozen=True)
class ChainReport:
    """What the first step records in the manifest (8.2.10).

    ``unbuildable``: every memory that cannot reach 100x, and every question with fewer than
    5 eligible foreign haystacks (its I-a memories). ``counts``: built memories per
    ``"<category> <size>"``, the dev manifest's key. ``min_headroom``: the smallest ratio of
    pool sessions to sessions added at 100x over grown memories (``inf`` if none).
    ``pairs``: eligible held-out pairs at ``N0``.
    """

    unbuildable: tuple[str, ...]
    counts: Mapping[str, int]
    min_headroom: float
    pairs: int


@dataclass(frozen=True)
class _Built:
    """A built memory reduced to what the report needs."""

    category: str
    sizes: tuple[str, ...]
    headroom: float | None


@dataclass(frozen=True)
class _Outcome:
    built: tuple[_Built, ...]
    unbuildable: tuple[str, ...]


def _summary(memory: GrownMemory) -> _Built:
    added = memory.sessions_added.get(LARGEST_SIZE, 0)
    headroom = memory.pool_sessions / added if added else None
    return _Built(memory.category, tuple(memory.cuts), headroom)


def _foreign(index: CorpusIndex, query_id: str, ids: Sequence[str]) -> _Outcome:
    """The question's I-a memories, each grown in its own ``try``."""
    try:
        targets = foreign_haystacks(index, query_id, ids)
    except ValueError as error:  # fewer than 5 eligible foreign haystacks
        return _Outcome((), (f"{I_A} {error}",))
    built: list[_Built] = []
    failed: list[str] = []
    for target in targets:
        try:
            base = haystack(index.corpus, target)
            built.append(_summary(grow(index, base, query_id, target, I_A)))
        except MemoryTooSmall as error:
            failed.append(str(error))
    return _Outcome(tuple(built), tuple(failed))


def _own(index: CorpusIndex, question: Question) -> _Outcome:
    """I-b and III, or II-a; the memories built before a failure stay counted."""
    built: list[_Built] = []
    try:
        for memory in _own_memories(index, question):
            built.append(_summary(memory))
    except MemoryTooSmall as error:
        return _Outcome(tuple(built), (str(error),))
    return _Outcome(tuple(built), ())


def _checked_ids(corpus: Corpus, ids: Sequence[str]) -> tuple[str, ...]:
    question_ids = tuple(ids)
    if len(set(question_ids)) != len(question_ids):
        raise ValueError("ids holds duplicate question ids")
    unknown = sorted(set(question_ids) - set(corpus.questions))
    if unknown:
        raise ValueError(f"question ids not in the corpus: {unknown[:5]}")
    return question_ids


def chain_report(corpus: Corpus, ids: Sequence[str]) -> ChainReport:
    """Grow every memory of the split from ids alone and list every one that cannot be built.

    Per id, in order: its I-a memories (``foreign_haystacks``, then ``grow`` per target),
    then ``_own_memories`` (I-b and III, or II-a). Spec, 8.2.10: "build every held-out
    memory's session chain from ids alone" and "If a memory cannot reach :math:`100N_0`, the
    run stops here, before any score exists. A dated amendment may then change the sizes or
    the pool". The stop itself is the runner's.
    """
    question_ids = _checked_ids(corpus, ids)
    index = CorpusIndex.build(corpus)
    outcomes = [
        part
        for qid in question_ids
        for part in (_foreign(index, qid, question_ids), _own(index, corpus.questions[qid]))
    ]
    built = [b for outcome in outcomes for b in outcome.built]
    counts = Counter(f"{b.category} {size}" for b in built for size in b.sizes)
    headrooms = [b.headroom for b in built if b.headroom is not None]
    return ChainReport(
        unbuildable=tuple(message for outcome in outcomes for message in outcome.unbuildable),
        counts=MappingProxyType(dict(counts)),
        min_headroom=min(headrooms, default=math.inf),
        pairs=sum(1 for _ in calibration_pairs(corpus, question_ids)),
    )
