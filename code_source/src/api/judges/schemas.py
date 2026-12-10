"""Bodies of the judge routes (API contract, plans/judges.md)."""

from __future__ import annotations

from typing import List, Literal

from pydantic import BaseModel

from api.request_body import RequestBody
from domain.judges.qualifications import Discipline, Level


class JudgeQualification(BaseModel):
    """The highest level held in a discipline."""
    discipline: Discipline
    level: Level


class Judge(BaseModel):
    """A member judge: name, contact details, licence and diplomas are the member's current ones.
    season: the one of the member's record, for the link to it."""
    id: int
    user_id: int
    last_name: str
    first_name: str
    email: str
    phone: str
    licence: str
    address: str
    season: str
    qualifications: List[JudgeQualification]


class JudgeSuggestion(BaseModel):
    """A member of the active season with a judge diploma, not in the list of judges."""
    user_id: int
    last_name: str
    first_name: str


class JudgeList(BaseModel):
    judges: List[Judge]
    suggestions: List[JudgeSuggestion]


class MemberJudgeIn(RequestBody):
    """A member who becomes a judge."""
    type: Literal["MEMBER"]
    user_id: int


class JudgeDone(BaseModel):
    """A judge write with nothing else to return."""
    status: Literal["success"]
