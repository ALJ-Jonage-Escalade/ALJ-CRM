"""Judge qualifications: a discipline and a level, read from the FFME diplomas of a member or typed for a parent
(plans/judges.md)."""

from __future__ import annotations

import datetime
import re
from typing import Dict, Iterable, List, Literal, TypedDict

from domain.members.age_rules import SEASON_START_MONTH
from domain.utils import normalize_string

Discipline = Literal["bloc", "difficulte"]
Level = Literal["local", "N1", "N2", "N3"]

DISCIPLINES: tuple[Discipline, ...] = ("bloc", "difficulte")
LEVELS: tuple[Level, ...] = ("local", "N1", "N2", "N3")  # lowest first
_FFME_DISCIPLINE: Dict[Discipline, str] = {"bloc": "bloc", "difficulte": "difficulté"}
DIPLOMA_YEARS = 4  # N1 to N3: without the continuing training within this time, the diploma is lost

# « Juge de bloc local », « Juge de difficulté 1 »: wording of the FFME licensee export, once normalised
_JUDGE_DIPLOMA = re.compile(r"\bjuge de (bloc|difficulte) (local|[123])\b")


class Qualification(TypedDict):
    discipline: Discipline
    level: Level


class ParentQualification(Qualification):
    """Typed for a parent judge: no FFME file gives theirs."""
    date: str  # ISO: diploma obtained, or last renewed by continuing training


def judge_qualifications(diplomas: str) -> List[Qualification]:
    """The judge diplomas of a member's « Diplômes » text (comma separated): the highest level of each discipline."""
    highest: Dict[str, int] = {}
    for discipline, level in _JUDGE_DIPLOMA.findall(normalize_string(diplomas)):
        rank = 0 if level == "local" else int(level)
        highest[discipline] = max(rank, highest.get(discipline, 0))
    return [Qualification(discipline=discipline, level=LEVELS[highest[discipline]])
            for discipline in DISCIPLINES if discipline in highest]


def with_judge_diplomas(diplomas: str, held: Iterable[Qualification]) -> str:
    """A member's « Diplômes » text with these judge diplomas instead of its own, in the FFME wording; the others are kept."""
    others = [diploma.strip() for diploma in diplomas.split(",")
              if diploma.strip() and not _JUDGE_DIPLOMA.search(normalize_string(diploma))]
    return ", ".join([*others, *(f"Juge de {_FFME_DISCIPLINE[one['discipline']]} {one['level'].removeprefix('N')}" for one in held)])


def expiry_date(level: Level, obtained: datetime.date) -> datetime.date:
    """Last day of validity: the end of the sporting season (31 August) for `local`, 4 years later for N1 to N3."""
    if level == "local":
        return datetime.date(obtained.year + (obtained.month >= SEASON_START_MONTH), SEASON_START_MONTH, 1) - datetime.timedelta(days=1)
    try:
        return obtained.replace(year=obtained.year + DIPLOMA_YEARS)
    except ValueError:  # 29 February, 4 years later not a leap year
        return obtained.replace(year=obtained.year + DIPLOMA_YEARS, day=28)
