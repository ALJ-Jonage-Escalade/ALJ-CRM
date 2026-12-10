"""Judge diplomas read from the « Diplômes » text of the FFME licensee export."""

from __future__ import annotations

import pytest

from domain.judges.qualifications import judge_qualifications


@pytest.mark.parametrize(("diplomas", "expected"), [
    ("", []),
    ("Initiateur SAE, Ouvreur de club", []),
    ("Juge de difficulté 1", [("difficulte", "N1")]),
    ("Initiateur SAE, Juge de difficulté local, Juge de bloc local", [("bloc", "local"), ("difficulte", "local")]),
    ("Juge de bloc 2, Juge de bloc local, Juge de bloc 1", [("bloc", "N2")]),
])
def test_judge_qualifications(diplomas: str, expected: list[tuple[str, str]]) -> None:
    assert [(q["discipline"], q["level"]) for q in judge_qualifications(diplomas)] == expected
