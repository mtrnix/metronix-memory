"""The paper's tables and the checker that traces its numbers to committed result files."""

from __future__ import annotations

import json
from pathlib import Path

from research.posthoc import paper_check, paper_tables

BLOCK = "<!-- table:{name} -->\n{body}\n<!-- /table:{name} -->"
TABLE = "| a | b |\n|---|---|\n| 0.123 | 1,505 |"


def test_table_formats_a_header_a_rule_and_one_line_per_row() -> None:
    # Act
    found = paper_tables.table(("a", "b"), [("1", "2"), ("3", "4")])

    # Assert
    assert found == "| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |"


def test_render_wraps_each_table_in_named_markers() -> None:
    # Act
    found = paper_tables.render({"one": TABLE})

    # Assert
    assert BLOCK.format(name="one", body=TABLE) in found


def test_refresh_replaces_the_body_of_each_embedded_block_and_keeps_the_prose() -> None:
    # Arrange
    text = "before\n\n<!-- table:one -->\nstale\n<!-- /table:one -->\n\nafter\n"

    # Act
    found = paper_tables.refresh(text, {"one": TABLE})

    # Assert
    assert found == "before\n\n" + BLOCK.format(name="one", body=TABLE) + "\n\nafter\n"


def test_committed_tables_file_equals_a_fresh_generation() -> None:
    # Arrange
    committed = paper_tables.OUT.read_text()

    # Act
    fresh = paper_tables.render(paper_tables.tables())

    # Assert
    assert committed == fresh


def test_embedded_tables_returns_each_block_by_name() -> None:
    # Arrange
    text = "intro\n\n" + BLOCK.format(name="one", body=TABLE) + "\n\ntext\n"

    # Act
    found = paper_check.embedded_tables(text)

    # Assert
    assert found == {"one": TABLE}


def test_table_problems_reports_a_block_that_differs_from_the_generated_table() -> None:
    # Arrange
    text = BLOCK.format(name="one", body=TABLE.replace("0.123", "0.124"))

    # Act
    found = paper_check.table_problems(text, {"one": TABLE})

    # Assert
    assert found == ["table one differs from the generated table"]


def test_table_problems_reports_a_table_that_no_generator_produces() -> None:
    # Arrange
    text = BLOCK.format(name="two", body=TABLE)

    # Act
    found = paper_check.table_problems(text, {"one": TABLE})

    # Assert
    assert found == ["table two is not a generated table"]


def test_table_problems_is_empty_when_every_block_equals_its_generated_table() -> None:
    # Arrange
    text = BLOCK.format(name="one", body=TABLE)

    # Act
    found = paper_check.table_problems(text, {"one": TABLE})

    # Assert
    assert found == []


def test_prose_numbers_keeps_decimals_and_integers_from_one_hundred() -> None:
    # Arrange
    text = "The rate was 0.0405 on 1,505 rows, -0.014 below, with 301 questions and k = 20."

    # Act
    found = paper_check.prose_numbers(text)

    # Assert
    assert found == ["0.0405", "1505", "0.014", "301"]


def test_prose_numbers_skips_tables_code_section_references_labels_and_dates() -> None:
    # Arrange
    text = "\n".join(
        [
            "See §8.2.13 and §7.8, the top-21 scores at 100x on 2026-12-06 (commit `0d817d0`).",
            "### 2.1 A heading with 0.5",
            "As Section 3.2 and Table 110 show.",
            BLOCK.format(name="one", body=TABLE),
            "```",
            "make research-step1  # 880 cells",
            "```",
        ]
    )

    # Act
    found = paper_check.prose_numbers(text)

    # Assert
    assert found == []


def test_prose_numbers_skips_the_sections_whose_numbers_come_from_cited_sources() -> None:
    # Arrange
    text = "\n\n".join(
        [
            "## 1. Results",
            "Rate 0.123.",
            "## 9. Related work",
            "446 questions.",
            "## 10. End",
            "0.5",
        ]
    )

    # Act
    found = paper_check.prose_numbers(text)

    # Assert
    assert found == ["0.123", "0.5"]


def test_number_problems_reports_a_number_found_in_no_table_and_no_source() -> None:
    # Arrange
    text = "Rates 0.123 and 0.999 on 1,505 rows; 0.286 from the pilot."

    # Act
    found = paper_check.number_problems(text, {"one": TABLE}, ["0.286"])

    # Assert
    assert found == ["0.999 is in no generated table and no listed source"]


def test_source_problems_accepts_a_json_path_and_a_quoted_text(tmp_path: Path) -> None:
    # Arrange
    (tmp_path / "readings.json").write_text(json.dumps({"rho": {"point": 0.2857142}, "n": 301}))
    (tmp_path / "SUMMARY.md").write_text("largest |z| = 3.74 at N = 10,000\n")
    entries = [
        {"number": "0.286", "file": "readings.json", "path": ["rho", "point"], "digits": 3},
        {"number": "301", "file": "readings.json", "path": ["n"], "digits": 0},
        {"number": "3.74", "file": "SUMMARY.md", "text": "largest |z| = 3.74"},
    ]

    # Act
    found = paper_check.source_problems(entries, tmp_path)

    # Assert
    assert found == []


def test_source_problems_reports_a_value_a_text_and_a_file_that_do_not_match(
    tmp_path: Path,
) -> None:
    # Arrange
    (tmp_path / "readings.json").write_text(json.dumps({"rho": 0.2857142}))
    entries = [
        {"number": "0.290", "file": "readings.json", "path": ["rho"], "digits": 3},
        {"number": "3.74", "file": "readings.json", "text": "z = 3.74"},
        {"number": "3.74", "file": "readings.json", "text": "rho"},
        {"number": "1", "file": "missing.json", "path": ["a"], "digits": 0},
    ]

    # Act
    found = paper_check.source_problems(entries, tmp_path)

    # Assert
    assert found == [
        "0.290: readings.json holds 0.286 at rho",
        "3.74: readings.json does not contain 'z = 3.74'",
        "3.74: the quoted text 'rho' does not contain the number",
        "1: missing.json does not exist",
    ]


def test_term_problems_reports_the_wrong_name_of_the_rate() -> None:
    # Arrange
    text = "The false-refusal rate fell.\nThe false-retrieval rate rose."

    # Act
    found = paper_check.term_problems(text)

    # Assert
    assert found == ["line 1: 'false-refusal' (the proposal's term is false-retrieval rate)"]


def test_the_committed_paper_passes_every_check() -> None:
    # Act
    found = paper_check.problems()

    # Assert
    assert found == []
