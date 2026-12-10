"""Judge qualifications: a discipline and a level, read from the FFME diplomas of a member (plans/judges.md)."""

from __future__ import annotations

import re
from typing import Dict, List, Literal, TypedDict

from domain.utils import normalize_string

Discipline = Literal["bloc", "difficulte"]
Level = Literal["local", "N1", "N2", "N3"]

DISCIPLINES: tuple[Discipline, ...] = ("bloc", "difficulte")
LEVELS: tuple[Level, ...] = ("local", "N1", "N2", "N3")  # lowest first

# « Juge de bloc local », « Juge de difficulté 1 »: wording of the FFME licensee export, once normalised
_JUDGE_DIPLOMA = re.compile(r"\bjuge de (bloc|difficulte) (local|[123])\b")


class Qualification(TypedDict):
    discipline: Discipline
    level: Level


def judge_qualifications(diplomas: str) -> List[Qualification]:
    """The judge diplomas of a member's « Diplômes » text (comma separated): the highest level of each discipline."""
    highest: Dict[str, int] = {}
    for discipline, level in _JUDGE_DIPLOMA.findall(normalize_string(diplomas)):
        rank = 0 if level == "local" else int(level)
        highest[discipline] = max(rank, highest.get(discipline, 0))
    return [Qualification(discipline=discipline, level=LEVELS[highest[discipline]])
            for discipline in DISCIPLINES if discipline in highest]
