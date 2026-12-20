"""Members who may be children of a judge (plans/parent-judge-statistics.md, phase 2): the judge is an emergency contact
or a payer of the member, in any season, and the member is a minor today. Only suggestions: an admin links or dismisses each one."""

from __future__ import annotations

import datetime
from typing import Dict, List, Tuple, TypedDict

from domain.judges.child_matching import MATCHES_BY_STRENGTH, Match, PersonKeys, person_keys, strongest_match
from domain.members.age_rules import ADULT_AGE, age_at, parse_birth_date
from domain.members.view import fmt_first_name, fmt_last_name
from infrastructure.sqlite.judges import JudgeRepository, RelativeRow
from services.judges.judges import JudgeService


class SuggestedChild(TypedDict):
    user_id: int
    last_name: str
    first_name: str
    season: str  # season of their record, for the link to it
    match: Match


class JudgeSuggestions(TypedDict):
    judge_id: int
    children: List[SuggestedChild]


# A member's contact or payer, with their keys computed once for all the judges
_Relative = Tuple[RelativeRow, PersonKeys]


def _is_minor(row: RelativeRow, today: datetime.date) -> bool:
    """Under 18 today; an unknown birth date is not a minor."""
    age = age_at(parse_birth_date(row["birth_date"]), today)
    return age is not None and age < ADULT_AGE


def _relatives() -> List[_Relative]:
    """The contacts and payers of the minor members: only a minor can be a judge's child."""
    today = datetime.date.today()
    return [(row, person_keys(row["relative_name"], row["relative_phone"], row["relative_email"]))
            for row in JudgeRepository.list_relatives() if _is_minor(row, today)]


def _strength(match: Match) -> int:
    """0 for the strongest."""
    return MATCHES_BY_STRENGTH.index(match)


def _children_of(person: PersonKeys, relatives: List[_Relative]) -> List[SuggestedChild]:
    """Each child once with their strongest match, strongest first, then in the order of `relatives` (by name)."""
    children: Dict[int, SuggestedChild] = {}
    for row, keys in relatives:
        match = strongest_match(person, keys)
        known = children.get(row["user_id"])
        if match and (known is None or _strength(match) < _strength(known["match"])):
            children[row["user_id"]] = SuggestedChild(
                user_id=row["user_id"], last_name=fmt_last_name(row["last_name"]), first_name=fmt_first_name(row["first_name"]),
                season=row["last_season"], match=match)
    return sorted(children.values(), key=lambda child: _strength(child["match"]))


def for_every_judge() -> List[JudgeSuggestions]:
    """The judges with at least one suggestion: never the judge themself, nor a child linked or dismissed."""
    relatives, settled = _relatives(), JudgeRepository.list_settled_pairs()
    suggestions: List[JudgeSuggestions] = []
    for judge in JudgeService.list_judges():
        person = person_keys(f"{judge['last_name']} {judge['first_name']}", judge["phone"], judge["email"])
        children = [child for child in _children_of(person, relatives) if (judge["id"], child["user_id"]) not in settled]
        if children:
            suggestions.append(JudgeSuggestions(judge_id=judge["id"], children=children))
    return suggestions


def for_parent(name: str, phone: str, email: str) -> List[SuggestedChild]:
    """The children of a parent who is not a judge yet."""
    return _children_of(person_keys(name, phone, email), _relatives())
