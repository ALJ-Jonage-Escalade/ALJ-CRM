"""Bodies of the judge routes (API contract, plans/judges.md)."""

from __future__ import annotations

import datetime
from typing import Annotated, List, Literal, Optional, Union

from pydantic import AfterValidator, BaseModel, Field

from api.request_body import RequestBody
from domain.judges.qualifications import Discipline, Level
from domain.validators import validate_email


class JudgeQualification(BaseModel):
    """The highest level held in a discipline."""
    discipline: Discipline
    level: Level
    date: Optional[str] = Field(description="Obtained or last renewed; null for a member: the FFME file drops the expired diplomas")
    expires_on: Optional[str] = Field(description="Last day of validity; null for a member")
    expired: bool


class JudgedCompetition(BaseModel):
    """A competition the judge is assigned to."""
    id: int
    name: str
    date: str = Field(description="First day, YYYY-MM-DD; \"\" when not dated")
    discipline: str = Field(description="\"\" when not given")


class JudgedSeason(BaseModel):
    season: str = Field(description="AAAA-AAAA, September to August")
    competitions: List[JudgedCompetition] = Field(description="Most recent first")


class ChildrenCompetition(JudgedCompetition):
    """A competition at least one child of the judge is selected for."""
    children: List[str] = Field(description="First names of the children selected")
    judged: bool = Field(description="Whether this judge is assigned to it")


class ChildrenSeason(BaseModel):
    season: str = Field(description="AAAA-AAAA, September to August")
    competitions: List[ChildrenCompetition] = Field(description="Most recent first")


class JudgeChild(BaseModel):
    """A child linked to a judge."""
    user_id: int
    last_name: str
    first_name: str
    season: str = Field(description="Season of their record, for the link to it")
    is_reference: bool = Field(description="Gives the address of a parent judge; always false for a member judge")


class Judge(BaseModel):
    """A member judge: name, contact details, licence and diplomas are the member's current ones. A parent judge has their
    own, with the child's address. season: the one of the member's (or the child's) record, for the link to it."""
    id: int
    type: Literal["MEMBER", "PARENT"]
    user_id: int = Field(description="The judge, or the parent's child")
    child_name: str = Field(description="The parent's child, \"\" for a member")
    last_name: str
    first_name: str
    email: str
    phone: str
    licence: str
    address: str
    season: str
    qualifications: List[JudgeQualification]
    season_competition_count: int = Field(description="Competitions of the season of today, upcoming and undated ones included")
    last_competition_date: Optional[str] = Field(description="Latest competition, upcoming ones included; null without any dated one")
    competitions_by_season: List[JudgedSeason] = Field(description="Every competition, archived ones included; latest season first")
    children: List[JudgeChild] = Field(description="Children linked to the judge, by name")
    shares_children_with: List[str] = Field(description="Names of the judges linked to one of the same children")
    season_children_competition_count: int = Field(
        description="Competitions of the season of today with at least one child selected, upcoming and undated ones included")
    children_competitions_by_season: List[ChildrenSeason] = Field(
        description="Every competition with at least one child selected; latest season first")


class JudgeList(BaseModel):
    judges: List[Judge]


class MemberJudgeIn(RequestBody):
    """A member who becomes a judge."""
    type: Literal["MEMBER"]
    user_id: int


class QualificationIn(RequestBody):
    discipline: Discipline
    level: Level


def _one_per_discipline[Held: QualificationIn](held: List[Held]) -> List[Held]:
    if len({qualification.discipline for qualification in held}) < len(held):
        raise ValueError("une seule qualification par discipline")
    return held


class MemberDiplomasIn(RequestBody):
    """The judge diplomas of a member, typed while the FFME file does not have them: its next import replaces them."""
    qualifications: Annotated[List[QualificationIn], AfterValidator(_one_per_discipline)] = Field(
        description="The highest level of each discipline")


class ParentQualificationIn(QualificationIn):
    date: datetime.date = Field(description="Diploma obtained, or last renewed by continuing training")


class ParentFields(RequestBody):
    """What is typed for a parent judge."""
    last_name: str = Field(min_length=1)
    first_name: str = Field(min_length=1)
    email: Annotated[str, Field(min_length=1), AfterValidator(validate_email)]
    phone: str = Field(description="\"\" when not given")
    licence: str = Field(description="\"\" when not given")
    qualifications: Annotated[List[ParentQualificationIn], AfterValidator(_one_per_discipline)] = Field(
        description="The highest level of each discipline")


class ParentJudgeIn(ParentFields):
    """The parent of a member (user_id: the child), who has no record of their own."""
    type: Literal["PARENT"]
    user_id: int
    other_child_ids: List[int] = Field(default_factory=list, description="Their other children, linked with the judge")


JudgeIn = Annotated[Union[MemberJudgeIn, ParentJudgeIn], Field(discriminator="type")]


class ChildStatusIn(RequestBody):
    status: Literal["linked", "dismissed"] = Field(description="dismissed: not their child, or not linked any more")


class ReferenceChildIn(RequestBody):
    user_id: int


class ParentIdentityIn(RequestBody):
    """A parent being added, "" for what is not typed yet. In a body, never in the URL: personal details."""
    last_name: str
    first_name: str
    phone: str
    email: str


class SuggestedChild(BaseModel):
    """A member who may be a child of the judge."""
    user_id: int
    last_name: str
    first_name: str
    season: str = Field(description="Season of their record, for the link to it")
    match: Literal["phone", "email", "name"] = Field(
        description="What the judge has in common with an emergency contact or a payer of the member, the strongest one: "
                    "phone and email are strong matches, name a weak one")


class ParentSuggestions(BaseModel):
    children: List[SuggestedChild] = Field(description="Strongest match first, then by name")


class JudgeSuggestions(ParentSuggestions):
    judge_id: int


class ChildSuggestions(BaseModel):
    judges: List[JudgeSuggestions] = Field(description="Only the judges with at least one suggestion")


class JudgeDone(BaseModel):
    """A judge write with nothing else to return."""
    status: Literal["success"]
