"""A small LongMemEval-shaped dataset for the Step 2 tests."""

from __future__ import annotations

from typing import Any

FILLER_SESSIONS = 60
HAYSTACK_FILLERS = 30
QUESTIONS = 7


def turn(role: str, content: str, *, has_answer: bool = False) -> dict[str, Any]:
    entry: dict[str, Any] = {"role": role, "content": content}
    return {**entry, "has_answer": True} if has_answer else entry


def entry(
    question_id: str,
    sessions: dict[str, list[dict[str, Any]]],
    answer: list[str],
    question_type: str = "single-session-user",
) -> dict[str, Any]:
    return {
        "question_id": question_id,
        "question_type": question_type,
        "question": f"What about {question_id}?",
        "answer": "x",
        "question_date": "2023/05/30 (Tue) 10:00",
        "haystack_dates": ["2023/05/01 (Mon) 10:00"] * len(sessions),
        "haystack_session_ids": list(sessions),
        "haystack_sessions": list(sessions.values()),
        "answer_session_ids": answer,
    }


def filler(index: int) -> list[dict[str, Any]]:
    return [turn("user", f"filler {index} a"), turn("assistant", f"filler {index} b")]


def answer_session(index: int) -> list[dict[str, Any]]:
    return [
        turn("user", f"evidence {index}", has_answer=True),
        turn("assistant", f"plain {index}"),
    ]


def toy_raw() -> list[dict[str, Any]]:
    """Seven questions ``q0..q6``; ``q1`` and ``q2`` are not valid foreign haystacks for ``q0``.

    ``q1``'s haystack contains ``q0``'s answer session; ``q2``'s haystack contains another
    session with ``q0``'s evidence text.
    """
    raw = []
    for n in range(QUESTIONS):
        sessions = {f"a{n}": answer_session(n)}
        fillers = [(3 * n + m) % HAYSTACK_FILLERS for m in range(3)]
        sessions.update({f"f{i}": filler(i) for i in fillers})
        if n == 1:
            sessions["a0"] = answer_session(0)
        if n == 2:
            sessions["copy0"] = [turn("user", "evidence  0 "), turn("assistant", "other")]
        raw.append(entry(f"q{n}", sessions, [f"a{n}"]))
    pool = {f"f{i}": filler(i) for i in range(FILLER_SESSIONS)}
    raw.append(entry("pool", pool, ["f0"], question_type="pool"))
    return raw
