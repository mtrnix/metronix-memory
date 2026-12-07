"""Check that the numbers of ``docs/research/PAPER.md`` trace to committed result files.

Written after the held-out outputs of Amendment 2 existed; not part of the frozen code.
The checks, each a list of problems:

- every table embedded in the paper equals the table that ``paper_tables`` generates from
  the result files, and ``docs/research/paper/tables.md`` is a fresh generation;
- every number in the prose occurs in a generated table or in
  ``docs/research/paper/sources.json``, which gives a file and either a JSON path or a
  quoted line for each remaining number;
- every source file is tracked by git;
- the rate of Section 5.1 of the proposal is never called by another name;
- every figure's data file is a fresh generation from the result files, its SVG names
  the SHA-256 of that data file, and the paper embeds it;
- a code of the proposal (``names.CODES``) appears outside the glossary appendix at most
  once, in parentheses; the introduction uses no code and no section reference; the
  glossary lists every code.

What the prose check covers: decimals, and integers from 100 up. It does not cover smaller
integers, numbers inside code, headings, references to sections and tables (a section sign,
or the words "Section" and "Table") or the sections listed in ``UNCHECKED_SECTIONS``, whose
numbers come from cited sources. It shows that a number occurs in the result files, not
that the sentence attributes it correctly.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from research.abstention.experiments.common import REPO_ROOT
from research.posthoc import paper_figures, paper_tables
from research.posthoc.names import CODES

LOGGER = logging.getLogger("paper-check")
PAPER = REPO_ROOT / "docs/research/PAPER.md"
SOURCES = REPO_ROOT / "docs/research/paper/sources.json"
UNCHECKED_SECTIONS = ("Related work", "References", "Reproduction")
SMALLEST_CHECKED_INTEGER = 100
WRONG_TERMS = ("false-refusal", "false refusal")
INTRODUCTION = "Introduction"
GLOSSARY = "Appendix A"
CODE_EXEMPT_SECTIONS = (GLOSSARY, "References")  # the glossary; authors' initials
RESULT_FILES = (
    "research/abstention/results/posthoc_tradeoff/readings.json",
    "research/abstention/results/posthoc_tradeoff/curves.csv",
)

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

IMAGE = re.compile(r"!\[[^\]]*\]\((?P<target>[^)\s]+)\)")
PARENTHESISED = re.compile(r"\([^()]*\)")
SECTION_REFERENCE = re.compile(r"§\d+(?:\.\d+)*|Section \d+(?:\.\d+)*")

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


def _sections(text: str) -> list[tuple[str, str]]:
    """The second-level sections as ``(title, text)``; the text before the first is ``""``."""
    starts = [(found.start(), found["title"]) for found in HEADING.finditer(text)]
    if not starts:
        return [("", text)]
    ends = [start for start, _ in starts[1:]] + [len(text)]
    head = [("", text[: starts[0][0]])]
    return head + [
        (title, text[start:end]) for (start, title), end in zip(starts, ends, strict=True)
    ]


def _without(text: str, titles: tuple[str, ...]) -> str:
    """The text without the sections whose title starts with one of ``titles``."""
    return "".join(body for title, body in _sections(text) if not title.startswith(titles))


def _section(text: str, title: str) -> str:
    """The sections whose title starts with ``title``, or ``""``."""
    return "".join(body for found, body in _sections(text) if found.startswith(title))


def _checked_sections(text: str) -> str:
    """The text without the sections whose numbers come from cited sources."""
    return _without(text, UNCHECKED_SECTIONS)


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


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _figure_problem(name: str, fresh: str, folder: Path) -> str | None:
    data, drawing = folder / f"{name}.csv", folder / f"{name}.svg"
    if not data.is_file() or data.read_text() != fresh:
        return f"figure {name}: {name}.csv is not a fresh generation"
    if not drawing.is_file() or f"data sha256 {sha256(fresh)}" not in drawing.read_text():
        return f"figure {name}: {name}.svg was not drawn from {name}.csv"
    return None


def figure_problems(text: str, fresh: Mapping[str, str], folder: Path) -> list[str]:
    """Figures whose data or drawing is stale, that are not embedded, or are unknown.

    ``fresh`` gives, per figure, the data file as generated now from the result files.
    """
    embedded = [found["target"] for found in IMAGE.finditer(text)]
    known = {f"paper/figures/{name}.svg": name for name in fresh}
    found = [
        f"image {target} is not a generated figure" for target in embedded if target not in known
    ]
    for target, name in known.items():
        problem = _figure_problem(name, fresh[name], folder)
        if problem is None and target not in embedded:
            problem = f"figure {name} is not embedded in the paper"
        if problem is not None:
            found.append(problem)
    return found


def _code(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![\w-]){pattern}(?![\w-])")


def code_problems(text: str, codes: Mapping[str, str] = CODES) -> list[str]:
    """Codes of the proposal used outside the glossary other than once in parentheses."""
    prose = INLINE.sub("", FENCED.sub("", _without(text, CODE_EXEMPT_SECTIONS)))
    inside = [found.span() for found in PARENTHESISED.finditer(prose)]
    problems = []
    for code, name in codes.items():
        uses = [found.start() for found in _code(code).finditer(prose)]
        bare = [use for use in uses if not any(a <= use < b for a, b in inside)]
        if bare:
            problems.append(
                f"code {code!r} appears outside parentheses; the paper's name is {name!r}"
            )
        elif len(uses) > 1:
            problems.append(
                f"code {code!r} appears {len(uses)} times outside the glossary; once, in "
                "parentheses, is allowed"
            )
    return problems


def introduction_problems(text: str, codes: Mapping[str, str] = CODES) -> list[str]:
    """Codes and section references in the introduction, which must have neither."""
    prose = INLINE.sub("", _section(text, INTRODUCTION))
    used = [
        f"the introduction uses the code {code!r}" for code in codes if _code(code).search(prose)
    ]
    referred = [
        f"the introduction refers to a section: {found.group()!r}"
        for found in SECTION_REFERENCE.finditer(prose)
    ]
    return used + referred


def glossary_problems(text: str, codes: Mapping[str, str] = CODES) -> list[str]:
    """Codes that the glossary appendix does not list."""
    glossary = _section(text, GLOSSARY)
    return [
        f"the glossary does not list the code {code!r}"
        for code in codes
        if not _code(code).search(glossary)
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
    figures = {name: paper_figures.to_csv(rows) for name, rows in paper_figures.data().items()}
    folder = paper_figures.FIGURES.relative_to(REPO_ROOT)
    drawn = [f"{folder}/{name}.{kind}" for name in figures for kind in ("csv", "svg")]
    files = [*(entry["file"] for entry in entries), *drawn, *RESULT_FILES]
    return [
        *(["docs/research/paper/tables.md is not a fresh generation"] if stale else []),
        *table_problems(text, generated),
        *number_problems(text, generated, (entry["number"] for entry in entries)),
        *source_problems(entries, REPO_ROOT),
        *untracked(files, REPO_ROOT),
        *term_problems(text),
        *figure_problems(text, figures, paper_figures.FIGURES),
        *code_problems(text),
        *introduction_problems(text),
        *glossary_problems(text),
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
