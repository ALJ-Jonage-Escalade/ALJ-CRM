"""Competition judges: the list, adding and removing one (plans/judges.md). Members with a first judge diploma are added by
the FFME import (services/members/ffme.py).

Knows nothing about HTTP: refusals are raised as domain.errors.
"""

from __future__ import annotations

import datetime
import json
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, TypedDict

from domain.errors import Conflict, InvalidRequest, NotFound
from domain.judges.qualifications import ParentQualification, Qualification, expiry_date, judge_qualifications
from domain.members.view import fmt_city, fmt_first_name, fmt_last_name, fmt_phone
from domain.utils import normalize_string
from infrastructure.sqlite.judges import ChildRow, ChildStatus, JudgeRepository, JudgeRow, JudgeType, ParentDetails
from infrastructure.sqlite.members import MemberRepository
from services.judges.statistics import JudgeStatistics, statistics_by_judge


class JudgeQualification(Qualification):
    """A parent's has a date; a member's has none: the FFME file drops the expired diplomas."""
    date: Optional[str]
    expires_on: Optional[str]
    expired: bool


class Judge(TypedDict):
    id: int
    type: JudgeType
    user_id: int  # the judge, or the parent's child
    child_name: str  # "" for a member
    last_name: str
    first_name: str
    email: str
    phone: str
    licence: str
    address: str
    season: str  # season of the member's (or the child's) record, for the link to it
    qualifications: List[JudgeQualification]


class JudgeChild(TypedDict):
    user_id: int
    last_name: str
    first_name: str
    season: str  # season of their record, for the link to it
    is_reference: bool  # gives the address of a parent judge


class JudgeWithStatistics(Judge, JudgeStatistics):
    """A judge as the Juges page lists them."""
    children: List[JudgeChild]
    shares_children_with: List[str]  # names of the judges linked to one of the same children


def _member_qualification(held: Qualification) -> JudgeQualification:
    return JudgeQualification(discipline=held["discipline"], level=held["level"], date=None, expires_on=None, expired=False)


def _parent_qualification(held: ParentQualification, today: datetime.date) -> JudgeQualification:
    expires_on = expiry_date(held["level"], datetime.date.fromisoformat(held["date"]))
    return JudgeQualification(discipline=held["discipline"], level=held["level"], date=held["date"],
                              expires_on=expires_on.isoformat(), expired=expires_on < today)


def _judge(row: JudgeRow, today: datetime.date) -> Judge:
    town = f"{row['zip_code']} {fmt_city(row['city'])}".strip()
    qualifications = ([_parent_qualification(held, today) for held in json.loads(row["qualifications"])] if row["type"] == "PARENT"
                      else [_member_qualification(held) for held in judge_qualifications(row["raw_diplomas"])])
    return Judge(id=row["id"], type=row["type"], user_id=row["user_id"],
                 child_name=f"{fmt_last_name(row['child_last_name'])} {fmt_first_name(row['child_first_name'])}".strip(),
                 last_name=fmt_last_name(row["last_name"]), first_name=fmt_first_name(row["first_name"]),
                 email=row["email"], phone=fmt_phone(row["phone"]), licence=row["licence_ffme"],
                 address=", ".join(part for part in (row["address"].strip(), town) if part), season=row["last_season"],
                 qualifications=qualifications)


def _child(row: ChildRow) -> JudgeChild:
    return JudgeChild(user_id=row["user_id"], last_name=fmt_last_name(row["last_name"]), first_name=fmt_first_name(row["first_name"]),
                      season=row["last_season"], is_reference=row["is_reference"])


def _sharing_children(judge: Judge, judges: List[Judge], children: Dict[int, List[JudgeChild]]) -> List[str]:
    child_ids = {child["user_id"] for child in children[judge["id"]]}
    return [f"{other['last_name']} {other['first_name']}" for other in judges
            if other["id"] != judge["id"] and any(child["user_id"] in child_ids for child in children[other["id"]])]


def _check_members(*user_ids: int) -> None:
    if set(user_ids) - set(MemberRepository.get_users_by_ids(list(user_ids))):
        raise NotFound("Adhérent introuvable.")


class JudgeService:

    @staticmethod
    def list_judges() -> List[Judge]:
        """Every judge, by name."""
        today = datetime.date.today()
        judges = [_judge(row, today) for row in JudgeRepository.list_judges()]
        return sorted(judges, key=lambda judge: (normalize_string(judge["last_name"]), normalize_string(judge["first_name"])))

    @staticmethod
    def list_with_statistics() -> List[JudgeWithStatistics]:
        """Every judge, by name, with their children, the competitions they are assigned to and those of their children."""
        judges = JudgeService.list_judges()
        children: Dict[int, List[JudgeChild]] = defaultdict(list)
        for row in JudgeRepository.list_children():
            children[row["judge_id"]].append(_child(row))
        statistics = statistics_by_judge({judge["id"]: {child["user_id"]: child["first_name"] for child in children[judge["id"]]}
                                          for judge in judges})
        return [JudgeWithStatistics(**judge, **statistics[judge["id"]], children=children[judge["id"]],
                                    shares_children_with=_sharing_children(judge, judges, children)) for judge in judges]

    @staticmethod
    def add_member(user_id: int) -> None:
        _check_members(user_id)
        JudgeRepository.add_member(user_id)

    @staticmethod
    def add_parent(child_id: int, details: ParentDetails, other_child_ids: Iterable[int]) -> None:
        """A parent and their children: `child_id` gives the address. Nothing is created when a child is unknown."""
        siblings = set(other_child_ids) - {child_id}
        _check_members(child_id, *siblings)
        JudgeRepository.add_parent(child_id, details, siblings)

    @staticmethod
    def edit_parent(judge_id: int, details: ParentDetails) -> None:
        if not JudgeRepository.update_parent(judge_id, details):
            raise NotFound("Parent juge introuvable.")

    @staticmethod
    def set_member_diplomas(judge_id: int, held: List[Qualification]) -> None:
        """Diplomas the FFME file does not have yet: its next import replaces them."""
        if not JudgeRepository.set_member_diplomas(judge_id, held):
            raise NotFound("Adhérent juge introuvable.")

    @staticmethod
    def set_child(judge_id: int, user_id: int, status: ChildStatus) -> None:
        """Links a member as a child of the judge, or dismisses them (unlinked when they were)."""
        judge = JudgeRepository.get_link(judge_id)
        if judge is None:
            raise NotFound("Juge introuvable.")
        _check_members(user_id)
        if user_id == judge["user_id"]:
            if judge["type"] == "MEMBER":
                raise InvalidRequest("Un juge ne peut pas être son propre enfant.")
            if status == "dismissed":
                raise Conflict("Cet enfant donne l'adresse du juge : choisissez d'abord un autre enfant pour l'adresse.", "reference_child")
        JudgeRepository.set_child(judge_id, user_id, status)

    @staticmethod
    def set_reference_child(judge_id: int, user_id: int) -> None:
        """The linked child who gives a parent judge their address."""
        judge = JudgeRepository.get_link(judge_id)
        if judge is None or judge["type"] != "PARENT":
            raise NotFound("Parent juge introuvable.")
        if not any((child["judge_id"], child["user_id"]) == (judge_id, user_id) for child in JudgeRepository.list_children()):
            raise Conflict("Cet enfant n'est pas lié au juge : liez-le d'abord.", "child_not_linked")
        JudgeRepository.set_reference_child(judge_id, judge["user_id"], user_id)

    @staticmethod
    def remove(judge_id: int) -> None:
        if not JudgeRepository.delete(judge_id):
            raise NotFound("Juge introuvable.")
