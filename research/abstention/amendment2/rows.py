"""The committed reading of one scored memory (``docs/research/PROPOSAL.md``, Section 8.2.8).

- ``rows_<scorer>.csv.gz`` ("Committed results"): ``s01..s21`` float64, ``top_is_evidence``,
  ``n_top_ties``, ``evidence_best_score``, ``evidence_best_rank``, ``top_item_sha``.
- "Ties (all scorers)": the top item is evidence only if an evidence item attains
  :math:`s_{(1)}`, no non-evidence item ties it, and, for BM25, :math:`s_{(1)} > 0`. The
  pilot's base-first order is dropped; ``n_top_ties`` is recorded.
- ``calibration_pairs_<scorer>.csv.gz``: ``s01..s21``, ``items``, ``memory_sha``; since the
  gate review of 2026-12-06, ``s01`` to ``s{k}`` with the stored depth ``k`` of 8.2.3.

No text leaves this module: texts are reduced to SHA-256 digests.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence

import numpy as np
from numpy.typing import NDArray

from research.abstention.amendment2.memories import memory_sha

TOP = 21


def score_columns(depth: int) -> tuple[str, ...]:
    """``s01`` to ``s{depth}``: the columns of the top ``depth`` scores."""
    return tuple(f"s{i:02d}" for i in range(1, depth + 1))


SCORE_COLUMNS = score_columns(TOP)

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]


def _checked_scores(scores: FloatArray, size: int) -> FloatArray:
    """The scores of a memory of ``size`` items, as a float64 view; raises when unusable."""
    values = np.asarray(scores, dtype=np.float64)
    if values.ndim != 1:
        raise ValueError(f"scores must be one-dimensional, got shape {values.shape}")
    if values.size != size:
        raise ValueError(f"scores length {values.size} differs from {size} texts")
    if size < TOP:
        raise ValueError(f"memory of {size} items: fewer than {TOP}")
    if not np.isfinite(values).all():
        raise ValueError("scores must be finite")
    return values


def _checked_flags(is_evidence: BoolArray, size: int) -> BoolArray:
    flags = np.asarray(is_evidence, dtype=np.bool_)
    if flags.shape != (size,):
        raise ValueError(f"is_evidence shape {flags.shape} differs from length {size}")
    return flags


def _top_scores(scores: FloatArray, depth: int = TOP) -> dict[str, object]:
    """``s01..s{depth}``: the largest scores, decreasing (ties keep their multiplicity)."""
    cut = scores.size - depth
    top = np.sort(np.partition(scores, cut)[cut:])[::-1]
    columns = score_columns(depth)
    return {column: float(value) for column, value in zip(columns, top, strict=True)}


def _evidence_best(scores: FloatArray, flags: BoolArray) -> tuple[float | None, int | None]:
    """Best evidence score and its rank, 1 + the items strictly above it; None without."""
    evidence = scores[flags]
    if evidence.size == 0:
        return None, None
    best = float(evidence.max())
    return best, 1 + int(np.count_nonzero(scores > best))


def _reading(
    scores: FloatArray, flags: BoolArray, texts: Sequence[str], require_positive_top: bool
) -> dict[str, object]:
    """The reading of validated ``scores``; ``texts`` may extend past them (indexed only)."""
    s1 = scores.max()
    at_top = scores == s1
    positive = bool(s1 > 0.0) or not require_positive_top
    best, rank = _evidence_best(scores, flags)
    return {
        **_top_scores(scores),
        "top_is_evidence": bool(flags[at_top].all()) and positive,
        "n_top_ties": int(np.count_nonzero(at_top)) - 1,
        "evidence_best_score": best,
        "evidence_best_rank": rank,
        "top_item_sha": hashlib.sha256(texts[int(np.argmax(at_top))].encode()).hexdigest(),
    }


def top_reading(
    scores: FloatArray,
    is_evidence: BoolArray,
    texts: Sequence[str],
    *,
    require_positive_top: bool,
) -> dict[str, object]:
    """The committed reading of one memory, items in memory order (8.2.8).

    ``require_positive_top`` is the BM25 condition :math:`s_{(1)} > 0` of the tie rule.
    ``top_item_sha`` is the digest of the first item in memory order scoring :math:`s_{(1)}`.
    """
    values = _checked_scores(scores, len(texts))
    flags = _checked_flags(is_evidence, len(texts))
    return _reading(values, flags, texts, require_positive_top)


def nested_readings(
    scores: FloatArray,
    is_evidence: BoolArray,
    texts: Sequence[str],
    cuts: Mapping[str, int],
    *,
    require_positive_top: bool,
) -> dict[str, dict[str, object]]:
    """:func:`top_reading` of every nested size ``scores[:cut]`` (8.2.8 "Sizes and growth").

    The inputs are validated once and each prefix is read as a view: the cost is linear in
    the sum of the cuts.
    """
    values = _checked_scores(scores, len(texts))
    flags = _checked_flags(is_evidence, len(texts))
    for size, cut in cuts.items():
        if not TOP <= cut <= values.size:
            raise ValueError(f"cut {size}={cut} outside [{TOP}, {values.size}]")
    return {
        size: _reading(values[:cut], flags[:cut], texts, require_positive_top)
        for size, cut in cuts.items()
    }


def pair_reading(scores: FloatArray, texts: Sequence[str], depth: int = TOP) -> dict[str, object]:
    """One calibration or held-out pair: ``s01..s{depth}``, ``items``, ``memory_sha`` (8.2.8).

    ``depth`` is the stored depth of 8.2.3 (gate review of 2026-12-06), 21 by default.
    """
    values = _checked_scores(scores, len(texts))
    if not TOP <= depth <= values.size:
        raise ValueError(f"depth {depth} outside [{TOP}, {values.size}]")
    reading = _top_scores(values, depth)
    return {**reading, "items": len(texts), "memory_sha": memory_sha(texts)}
