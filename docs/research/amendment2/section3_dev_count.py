"""Development only: which questions have no flagged ``has_answer`` turn in their answer sessions?

Reads flags of the 199 development questions only (held-out entries are dropped before any
flag is read); nothing is embedded or scored. Mirrors ``evidence_texts`` in
research/abstention/data/longmemeval.py: a turn counts as flagged if it has ``has_answer``
and non-empty text. Run from the repository root:
  .venv/bin/python -I -c "import sys; sys.path.insert(0, '.'); exec(open('docs/research/amendment2/section3_dev_count.py').read())"
"""
from benchmarks.longmemeval.scripts import dataset
from research.abstention.data.longmemeval import (
    VARIANT,
    _answer_sessions,
    development_ids,
    is_abstention,
    turn_text,
)

raw = dataset.load_dataset(VARIANT)
dev = set(development_ids(raw))
entries = [entry for entry in raw if entry["question_id"] in dev]
assert len(entries) == 199, len(entries)
unflagged = sorted(
    str(entry["question_id"])
    for entry in entries
    if not any(
        turn.get("has_answer") and turn_text(turn) is not None
        for session in _answer_sessions(entry)
        for turn in session
    )
)
abstention = [qid for qid in dev if is_abstention(qid)]
print("development questions:", len(entries))
print("development abstention questions:", len(abstention))
print("development questions with no flagged turn:", len(unflagged))
print("of which abstention (_abs):", sum(is_abstention(q) for q in unflagged))
print("answerable development questions with no flagged turn:",
      sum(not is_abstention(q) for q in unflagged))
