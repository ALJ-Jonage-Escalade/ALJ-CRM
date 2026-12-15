"""Competitions of each judge (plans/competition-judges.md, phase 2), from the copies kept by the competitions: assigned
= attended, upcoming and archived competitions included."""

from __future__ import annotations

import datetime
from collections import defaultdict
from typing import Dict, List, Optional, TypedDict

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


class JudgeStatistics(TypedDict):
    season_competition_count: int  # the season of today
    last_competition_date: Optional[str]
    competitions_by_season: List[JudgedSeason]


def _iso_date(text: str) -> str:
    """YYYY-MM-DD, "" for a missing or unreadable date."""
    try:
        return datetime.date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        return ""


def _judged(doc: CompetitionDoc) -> JudgedCompetition:
    return JudgedCompetition(id=doc["id"], name=doc.get("nom") or "", date=_iso_date(doc.get("date_competition") or ""),
                             discipline=doc.get("type") or "")


def _statistics(judged: List[JudgedCompetition], today: datetime.date) -> JudgeStatistics:
    """`judged`: most recent first, an order kept in each season. An undated competition counts in the season of today,
    as in Compétitions › Bilan."""
    current_season = season_of(today)
    seasons: Dict[str, List[JudgedCompetition]] = defaultdict(list)
    for competition in judged:
        date = competition["date"]
        seasons[season_of(datetime.date.fromisoformat(date)) if date else current_season].append(competition)
    return JudgeStatistics(season_competition_count=len(seasons.get(current_season, [])),
                           last_competition_date=max((competition["date"] for competition in judged), default="") or None,
                           competitions_by_season=[JudgedSeason(season=season, competitions=seasons[season])
                                                   for season in sorted(seasons, reverse=True)])


def statistics_by_judge(judge_ids: List[int]) -> Dict[int, JudgeStatistics]:
    """StorageUnavailable when the competitions cannot be read: never zeros instead."""
    today = datetime.date.today()
    judged: Dict[int, List[JudgedCompetition]] = {judge_id: [] for judge_id in judge_ids}
    for doc in CompetitionService.list_competitions():  # most recent first
        for judge in doc.get("judges") or []:
            if judge["judge_id"] in judged:
                judged[judge["judge_id"]].append(_judged(doc))
    return {judge_id: _statistics(competitions, today) for judge_id, competitions in judged.items()}
