"""Competition judges: the list, adding and removing one (plans/judges.md).

Knows nothing about HTTP: refusals are raised as domain.errors.
"""

from __future__ import annotations

from typing import List, TypedDict

from domain.errors import NotFound
from domain.judges.qualifications import Qualification, judge_qualifications
from domain.members.view import fmt_phone
from infrastructure.sqlite.judges import JudgeRepository, JudgeRow
from infrastructure.sqlite.members import MemberRepository
from services.members.seasons import SeasonService


class Judge(TypedDict):
    id: int
    user_id: int
    last_name: str
    first_name: str
    email: str
    phone: str
    licence: str
    address: str
    season: str  # season of the member's record, for the link to it
    qualifications: List[Qualification]


class JudgeSuggestion(TypedDict):
    user_id: int
    last_name: str
    first_name: str


class JudgeList(TypedDict):
    judges: List[Judge]
    suggestions: List[JudgeSuggestion]


def _judge(row: JudgeRow) -> Judge:
    town = f"{row['zip_code']} {row['city']}".strip()
    return Judge(id=row["id"], user_id=row["user_id"], last_name=row["last_name"], first_name=row["first_name"],
                 email=row["email"], phone=fmt_phone(row["phone"]), licence=row["licence_ffme"],
                 address=", ".join(part for part in (row["address"].strip(), town) if part), season=row["last_season"],
                 qualifications=judge_qualifications(row["raw_diplomas"]))


class JudgeService:

    @staticmethod
    def list_judges() -> JudgeList:
        """The judges, and the members of the active season with a judge diploma who are not in the list."""
        members = MemberRepository.members_of_season(SeasonService.list_seasons()["active"])
        suggestions = [JudgeSuggestion(user_id=m["user_id"], last_name=m["last_name"], first_name=m["first_name"])
                       for m in JudgeRepository.members_with_diplomas()
                       if m["user_id"] in members and judge_qualifications(m["raw_diplomas"])]
        return JudgeList(judges=[_judge(row) for row in JudgeRepository.list_judges()], suggestions=suggestions)

    @staticmethod
    def add_member(user_id: int) -> None:
        if user_id not in MemberRepository.get_users_by_ids([user_id]):
            raise NotFound("Adhérent introuvable.")
        JudgeRepository.add_member(user_id)

    @staticmethod
    def remove(judge_id: int) -> None:
        if not JudgeRepository.delete(judge_id):
            raise NotFound("Juge introuvable.")
