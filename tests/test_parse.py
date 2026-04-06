from pathlib import Path

import pytest

from abitur_mathe.parse_tasks import iter_task_parts, parse_exam_text


def test_sample_extract_yields_parts():
    root = Path(__file__).resolve().parent.parent
    sample = root / "data" / "sample_extract.txt"
    if not sample.exists():
        pytest.skip("sample_extract.txt fehlt")
    text = sample.read_text(encoding="utf-8")
    parts = list(iter_task_parts(text))
    assert len(parts) >= 5
    letters = {p.sub for p in parts if p.sub}
    assert "a" in letters and "b" in letters


def test_parse_exam_text_meta():
    root = Path(__file__).resolve().parent.parent
    sample = root / "data" / "sample_extract.txt"
    if not sample.exists():
        pytest.skip("sample_extract.txt fehlt")
    text = sample.read_text(encoding="utf-8")
    rows = parse_exam_text(text, year=2025, exam_part="A", variant="classic", source_file="x.pdf")
    assert rows
    assert rows[0]["year"] == 2025
    assert "topic_group" in rows[0]


def test_parse_filename_meta():
    from abitur_mathe.scraper import parse_filename_meta

    assert parse_filename_meta("2025_classic_A") == (2025, "A", "classic")
    assert parse_filename_meta("2024_cas_B") == (2024, "B", "cas")
