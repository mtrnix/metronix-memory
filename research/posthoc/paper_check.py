"""Check that the numbers of ``docs/research/PAPER.md`` trace to committed result files.

Written after the held-out outputs of Amendment 2 existed; not part of the frozen code.
Four checks, each a list of problems:

- every table embedded in the paper equals the table that ``paper_tables`` generates from
  the result files, and ``docs/research/paper/tables.md`` is a fresh generation;
- every number in the prose occurs in a generated table or in
  ``docs/research/paper/sources.json``, which gives a file and either a JSON path or a
  quoted line for each remaining number;
- every source file is tracked by git;
- the rate of Section 5.1 of the proposal is never called by another name.

What the prose check covers: decimals, and integers from 100 up. It does not cover smaller
integers, numbers inside code, headings, references to sections and tables (a section sign,
or the words "Section" and "Table") or the sections listed in ``UNCHECKED_SECTIONS``, whose
numbers come from cited sources. It shows that a number occurs in the result files, not
that the sentence attributes it correctly.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from research.abstention.experiments.common import REPO_ROOT
from research.posthoc import paper_tables

LOGGER = logging.getLogger("paper-check")
PAPER = REPO_ROOT / "docs/research/PAPER.md"
SOURCES = REPO_ROOT / "docs/research/paper/sources.json"
UNCHECKED_SECTIONS = ("Related work", "References", "Reproduction")
SMALLEST_CHECKED_INTEGER = 100
WRONG_TERMS = ("false-refusal", "false refusal")

BLOCK = re.compile(
    r"<!-- table:(?P<name>[\w-]+) -->\n(?P<body>.*?)\n<!-- /table:(?P=name) -->", re.S
)
FENCED = re.compile(r"^```.*?^```", re.S | re.M)
INLINE = re.compile(r"`[^`\n]*`")
HEADING = re.compile(r"^## (?:\d+\. )?(?P<title>.*)$", re.M)
TITLE = re.compile(r"^#{1,6} .*$", re.M)
NUMBER = re.compile(
    r"(?<![\w.§])(?<!\w-)(?<!Section )(?<!Table )"
    r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?!\w|[.,]\d|-\d)"
)

Source = Mapping[str, Any]


def embedded_tables(text: str) -> dict[str, str]:
    """The tables embedded in the paper, by the name in their markers."""
    return {found["name"]: found["body"] for found in BLOCK.finditer(text)}


def table_problems(text: str, generated: Mapping[str, str]) -> list[str]:
    """Embedded tables that differ from, or are missing among, the generated ones."""
    found = []
    for name, body in embedded_tables(text).items():
        if name not in generated:
            found.append(f"table {name} is not a generated table")
        elif body != generated[name]:
            found.append(f"table {name} differs from the generated table")
    return found


def _checked_sections(text: str) -> str:
    """The text without the sections whose numbers come from cited sources."""
    starts = [(found.start(), found["title"]) for found in HEADING.finditer(text)]
    if not starts:
        return text
    ends = [start for start, _ in starts[1:]] + [len(text)]
    kept = [text[: starts[0][0]]]
    for (start, title), end in zip(starts, ends, strict=True):
        if not title.startswith(UNCHECKED_SECTIONS):
            kept.append(text[start:end])
    return "".join(kept)


def _numbers(text: str) -> list[str]:
    return [found.group().replace(",", "") for found in NUMBER.finditer(text)]


def prose_numbers(text: str) -> list[str]:
    """The checked numbers of the prose, in order, without thousands separators."""
    prose = BLOCK.sub("", FENCED.sub("", _checked_sections(text)))
    prose = INLINE.sub("", TITLE.sub("", prose))
    return [
        number
        for number in _numbers(prose)
        if "." in number or int(number) >= SMALLEST_CHECKED_INTEGER
    ]


def number_problems(text: str, generated: Mapping[str, str], listed: Iterable[str]) -> list[str]:
    """Prose numbers that occur in no generated table and are not listed with a source."""
    known = {number for body in generated.values() for number in _numbers(body)} | set(listed)
    missing = dict.fromkeys(number for number in prose_numbers(text) if number not in known)
    return [f"{number} is in no generated table and no listed source" for number in missing]


def _at(document: Any, path: Sequence[Any]) -> Any:
    for key in path:
        document = document[key]
    return document


def _source_problem(entry: Source, root: Path) -> str | None:
    number, name = entry["number"], entry["file"]
    file = root / name
    if not file.is_file():
        return f"{number}: {name} does not exist"
    if "text" in entry:
        quoted = entry["text"]
        if number not in _numbers(quoted):
            return f"{number}: the quoted text {quoted!r} does not contain the number"
        return (
            None if quoted in file.read_text() else f"{number}: {name} does not contain {quoted!r}"
        )
    held = format(_at(json.loads(file.read_text()), entry["path"]), f".{entry['digits']}f")
    where = ".".join(str(key) for key in entry["path"])
    return None if held == number else f"{number}: {name} holds {held} at {where}"


def source_problems(entries: Sequence[Source], root: Path) -> list[str]:
    """Listed sources whose file, JSON value or quoted line does not give the number."""
    found = (_source_problem(entry, root) for entry in entries)
    return [problem for problem in found if problem is not None]


def term_problems(text: str) -> list[str]:
    """Lines that call the false-retrieval rate by another name."""
    return [
        f"line {index}: {term!r} (the proposal's term is false-retrieval rate)"
        for index, line in enumerate(text.splitlines(), start=1)
        for term in WRONG_TERMS
        if term in line.lower()
    ]


def untracked(files: Iterable[str], root: Path) -> list[str]:
    """Source files that git does not track."""
    names = sorted(set(files))
    listed = subprocess.run(  # noqa: S603
        ["git", "ls-files", "--", *names],  # noqa: S607
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return [f"{name} is not tracked by git" for name in names if name not in listed]


def problems() -> list[str]:
    """Every problem of the committed paper, its tables and its listed sources."""
    text = PAPER.read_text()
    generated = paper_tables.tables()
    entries = json.loads(SOURCES.read_text())
    stale = paper_tables.OUT.read_text() != paper_tables.render(generated)
    files = [entry["file"] for entry in entries]
    return [
        *(["docs/research/paper/tables.md is not a fresh generation"] if stale else []),
        *table_problems(text, generated),
        *number_problems(text, generated, (entry["number"] for entry in entries)),
        *source_problems(entries, REPO_ROOT),
        *untracked(files, REPO_ROOT),
        *term_problems(text),
    ]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(name)s %(message)s")
    found = problems()
    for problem in found:
        LOGGER.error(problem)
    LOGGER.info("%d problems", len(found))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
