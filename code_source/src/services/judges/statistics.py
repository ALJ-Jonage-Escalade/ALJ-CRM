"""Competitions of each judge (plans/competition-judges.md, phase 2), from the copies kept by the competitions: assigned
= attended, upcoming and archived competitions included. And those their children entered (plans/parent-judge-statistics.md):
selected = entered, with the same rules."""

from __future__ import annotations

import datetime
from collections import defaultdict
from typing import Dict, List, Mapping, Optional, TypedDict

from domain.members.age_rules import season_of
from infrastructure.firestore.competitions.documents import CompetitionDoc
from services.competitions.competitions import CompetitionService


class JudgedCompetition(TypedDict):
    id: int
    name: str
    date: str  # first day, YYYY-MM-DD; "" when not dated
    discipline: str  # "" when not given


class JudgedSeason(TypedDict):
    season: str
    competitions: List[JudgedCompetition]


class ChildrenCompetition(JudgedCompetition):
    """A competition at least one child of the judge is selected for."""
    children: List[str]  # first names
    judged: bool  # by this judge


class ChildrenSeason(TypedDict):
    season: str
    competitions: List[ChildrenCompetition]


class JudgeStatistics(TypedDict):
    season_competition_count: int  # the season of today
    last_competition_date: Optional[str]
    competitions_by_season: List[JudgedSeason]
    season_children_competition_count: int  # distinct competitions of the season of today, whatever the number of children
    children_competitions_by_season: List[ChildrenSeason]


def _iso_date(text: str) -> str:
    """YYYY-MM-DD, "" for a missing or unreadable date."""
    try:
        return datetime.date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        return ""


def _judged(doc: CompetitionDoc) -> JudgedCompetition:
    return JudgedCompetition(id=doc["id"], name=doc.get("nom") or "", date=_iso_date(doc.get("date_competition") or ""),
                             discipline=doc.get("type") or "")


def _by_season[Listed: JudgedCompetition](competitions: List[Listed], current_season: str) -> Dict[str, List[Listed]]:
    """The competitions of each season, latest season first, their order kept in each one. An undated competition counts
    in the season of today, as in Compétitions › Bilan."""
    seasons: Dict[str, List[Listed]] = defaultdict(list)
    for competition in competitions:
        date = competition["date"]
        seasons[season_of(datetime.date.fromisoformat(date)) if date else current_season].append(competition)
    return {season: seasons[season] for season in sorted(seasons, reverse=True)}


def _statistics(judged: List[JudgedCompetition], entered: List[ChildrenCompetition], current_season: str) -> JudgeStatistics:
    judged_seasons = _by_season(judged, current_season)
    entered_seasons = _by_season(entered, current_season)
    return JudgeStatistics(
        season_competition_count=len(judged_seasons.get(current_season, [])),
        last_competition_date=max((competition["date"] for competition in judged), default="") or None,
        competitions_by_season=[JudgedSeason(season=season, competitions=competitions)
                                for season, competitions in judged_seasons.items()],
        season_children_competition_count=len(entered_seasons.get(current_season, [])),
        children_competitions_by_season=[ChildrenSeason(season=season, competitions=competitions)
                                         for season, competitions in entered_seasons.items()])


def statistics_by_judge(children_by_judge: Mapping[int, Mapping[int, str]]) -> Dict[int, JudgeStatistics]:
    """`children_by_judge`: for each judge, the first name of their children by user id. StorageUnavailable when the
    competitions cannot be read: never zeros instead."""
    current_season = season_of(datetime.date.today())
    judged: Dict[int, List[JudgedCompetition]] = {judge_id: [] for judge_id in children_by_judge}
    entered: Dict[int, List[ChildrenCompetition]] = {judge_id: [] for judge_id in children_by_judge}
    for doc in CompetitionService.list_competitions():  # most recent first
        competition = _judged(doc)
        judge_ids = {judge["judge_id"] for judge in doc.get("judges") or []}
        selected_ids = {row.get("adherent_id") for row in doc.get("participants") or [] if row.get("selectionne")}
        for judge_id, children in children_by_judge.items():
            if judge_id in judge_ids:
                judged[judge_id].append(competition)
            names = [first_name for user_id, first_name in children.items() if user_id in selected_ids]
            if names:
                entered[judge_id].append(ChildrenCompetition(**competition, children=names, judged=judge_id in judge_ids))
    return {judge_id: _statistics(judged[judge_id], entered[judge_id], current_season) for judge_id in children_by_judge}
