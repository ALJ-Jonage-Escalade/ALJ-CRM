"""Competition judges: the list, adding and removing one (plans/judges.md). Members with a first judge diploma are added by
the FFME import (services/members/ffme.py).

Knows nothing about HTTP: refusals are raised as domain.errors.
"""

from __future__ import annotations

from typing import List, TypedDict

from domain.errors import NotFound
from domain.judges.qualifications import Qualification, judge_qualifications
from domain.members.view import fmt_phone
from infrastructure.sqlite.judges import JudgeRepository, JudgeRow
from infrastructure.sqlite.members import MemberRepository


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


def _judge(row: JudgeRow) -> Judge:
    town = f"{row['zip_code']} {row['city']}".strip()
    return Judge(id=row["id"], user_id=row["user_id"], last_name=row["last_name"], first_name=row["first_name"],
                 email=row["email"], phone=fmt_phone(row["phone"]), licence=row["licence_ffme"],
                 address=", ".join(part for part in (row["address"].strip(), town) if part), season=row["last_season"],
                 qualifications=judge_qualifications(row["raw_diplomas"]))


class JudgeService:

    @staticmethod
    def list_judges() -> List[Judge]:
        return [_judge(row) for row in JudgeRepository.list_judges()]

    @staticmethod
    def add_member(user_id: int) -> None:
        if user_id not in MemberRepository.get_users_by_ids([user_id]):
            raise NotFound("Adhérent introuvable.")
        JudgeRepository.add_member(user_id)

    @staticmethod
    def remove(judge_id: int) -> None:
        if not JudgeRepository.delete(judge_id):
            raise NotFound("Juge introuvable.")
