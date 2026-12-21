"""Licence rule of the competitions (domain.competitions.eligibility) applied to the stored data, shared by every path
that lists a member: the page, the « Compétition » group, the HelloAsso links and the webhook.

A member already listed is never refused: the rule only decides who can be added."""

from __future__ import annotations

from typing import Dict, Iterable, Optional, Set, Tuple

from domain.competitions.eligibility import SeasonMembership, competition_season, in_competition_group, licence_problem
from infrastructure.firestore.competitions import documents
from infrastructure.firestore.competitions.season_memberships import season_memberships
from services.competitions.store import competition_not_found
from services.json_types import Doc

# (competition id, member id)
Entry = Tuple[int, int]


def _is_listed(competition: Doc, adherent_id: int) -> bool:
    return any(row.get("adherent_id") == adherent_id for row in competition.get("participants") or [])


def _load_competition(competition_id: int) -> Doc:
    competition = documents.load_comp_doc(competition_id)
    if competition is None:
        raise competition_not_found()
    return competition


def adding_problem(competition_id: int, adherent_id: int) -> Optional[str]:
    """Why the member cannot be added to the competition, None when they can or are listed already."""
    competition = _load_competition(competition_id)
    if _is_listed(competition, adherent_id):
        return None
    season = competition_season(competition.get("date_competition"))
    return licence_problem(season_memberships(season, adherent_id).get(adherent_id), season)


def adding_problems(entries: Iterable[Entry]) -> Dict[Entry, str]:
    """adding_problem of many entries at once (each season read once): only those with a problem. Entries of a
    competition deleted since are left out."""
    competitions = {doc.get("id"): doc for doc in documents.list_comp_docs()}
    memberships: Dict[str, Dict[int, SeasonMembership]] = {}
    problems: Dict[Entry, str] = {}
    for competition_id, adherent_id in entries:
        competition = competitions.get(competition_id)
        if competition is None or _is_listed(competition, adherent_id):
            continue
        season = competition_season(competition.get("date_competition"))
        if season not in memberships:
            memberships[season] = season_memberships(season)
        problem = licence_problem(memberships[season].get(adherent_id), season)
        if problem:
            problems[competition_id, adherent_id] = problem
    return problems


def licensed_group(competition_id: int) -> Set[int]:
    """Ids of the « Compétition » group of the competition's season, only the members who can be added."""
    season = competition_season(_load_competition(competition_id).get("date_competition"))
    return {adherent_id for adherent_id, membership in season_memberships(season).items()
            if in_competition_group(membership) and licence_problem(membership, season) is None}
