"""Procedure resample draws of Amendment 2 (``docs/research/PROPOSAL.md`` 8.2.7).

The two-sample procedure interval and F5's bootstrap (8.2.10) share these draws. From
``cell_rng("amend2-procedure", scorer)``: first the development indices, then the held-out
indices (gate review of 2026-12-06). The development side therefore depends on development
data alone, and sets the stored depth of 8.2.3 before any held-out read.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from research.abstention.experiments.common import cell_rng
from research.abstention.experiments.step2_analysis import bootstrap_draws

PROCEDURE_RESAMPLES = 2000

IndexArray = NDArray[np.intp]


def _stream(scorer: str) -> np.random.Generator:
    return cell_rng("amend2-procedure", scorer)


def procedure_draws(
    scorer: str, development: int, heldout: int, resamples: int = PROCEDURE_RESAMPLES
) -> tuple[IndexArray, IndexArray]:
    """``(resamples, development)`` then ``(resamples, heldout)`` cluster indices.

    Indices point into the sorted development ids and the sorted held-out ids.
    """
    rng = _stream(scorer)
    return bootstrap_draws(development, resamples, rng), bootstrap_draws(heldout, resamples, rng)


def development_draws(
    scorer: str, development: int, resamples: int = PROCEDURE_RESAMPLES
) -> IndexArray:
    """The development side of :func:`procedure_draws`, drawn without the held-out count."""
    return bootstrap_draws(development, resamples, _stream(scorer))
