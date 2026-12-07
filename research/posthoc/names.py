"""Plain names for the codes of ``docs/research/PROPOSAL.md``, used by the paper.

The tables, the figures and the text of ``docs/research/PAPER.md`` use these names; the
glossary appendix of the paper maps each one back to its code and its section of the
proposal. ``research/posthoc/paper_check.py`` fails if a code of ``CODES`` appears in the
paper outside that glossary, except once in parentheses.
"""

from __future__ import annotations

from types import MappingProxyType

SIZE_NAMES = MappingProxyType(
    {"N0": "native", "3x": "3x", "10x": "10x", "30x": "30x", "100x": "100x"}
)
SCORER_NAMES = MappingProxyType(
    {"bge-small": "bge-small", "minilm": "MiniLM", "e5-base": "e5-base", "bm25": "BM25"}
)
RULE_NAMES = MappingProxyType(
    {
        "U": "fixed threshold",
        "C": "size-corrected threshold",
        "O-dev": "threshold recalibrated at each size",
        "O-ho": "in-sample oracle",
        "margin_deployed": "fixed margin",
        "margin_matched": "matched margin",
        "gap_deployed": "gap test",
        "gap_matched": "matched gap statistic",
    }
)
STATISTIC_NAMES = MappingProxyType(
    {"top_score": "top score", "margin": "margin", "gap": "gap statistic"}
)

# Code of the proposal (a regular expression) -> the plain name the paper uses for it.
CODES = MappingProxyType(
    {
        r"U": RULE_NAMES["U"],
        r"C": RULE_NAMES["C"],
        r"O-dev": RULE_NAMES["O-dev"],
        r"O-ho": RULE_NAMES["O-ho"],
        r"N0": "native size",
        r"Category I": "null case",
        r"Category II": "related-unanswerable case",
        r"Category III": "answerable case",
        r"I-a": "null case built from another question's memory",
        r"I-b": "null case built by removing the evidence",
        r"II-a": "related-unanswerable case of the dataset",
        r"Claim A": "rate claim",
        r"Claim B": "advantage claim",
        r"F2": "conservativeness check",
        r"F3": "weakness check",
        r"F4": "validity check",
        r"F5": "growth-prediction check",
        r"F6": "baseline check",
        r"Step 1": "synthetic study",
        r"Step 2": "pilot",
        r"Step 5": "comparison of the answer-rate law with real answer rates",
        r"Step 8": "replication on a second dataset",
        r"Amendment 2": "amended plan",
    }
)
