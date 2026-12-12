"""Judge diplomas read from the « Diplômes » text of the FFME licensee export, and when a parent's one expires."""

from __future__ import annotations

import datetime

import pytest

from domain.judges.qualifications import Level, expiry_date, judge_qualifications


@pytest.mark.parametrize(("diplomas", "expected"), [
    ("", []),
    ("Initiateur SAE, Ouvreur de club", []),
    ("Juge de difficulté 1", [("difficulte", "N1")]),
    ("Initiateur SAE, Juge de difficulté local, Juge de bloc local", [("bloc", "local"), ("difficulte", "local")]),
    ("Juge de bloc 2, Juge de bloc local, Juge de bloc 1", [("bloc", "N2")]),
])
def test_judge_qualifications(diplomas: str, expected: list[tuple[str, str]]) -> None:
    assert [(q["discipline"], q["level"]) for q in judge_qualifications(diplomas)] == expected


@pytest.mark.parametrize(("level", "obtained", "expires"), [
    ("N1", "2024-03-16", "2028-03-16"),
    ("N3", "2024-02-29", "2028-02-29"),
    ("N2", "2096-02-29", "2100-02-28"),  # 2100 is not a leap year
    ("local", "2026-10-04", "2027-08-31"),
    ("local", "2026-09-01", "2027-08-31"),
    ("local", "2026-08-31", "2026-08-31"),
])
def test_expiry_date(level: Level, obtained: str, expires: str) -> None:
    assert expiry_date(level, datetime.date.fromisoformat(obtained)).isoformat() == expires
