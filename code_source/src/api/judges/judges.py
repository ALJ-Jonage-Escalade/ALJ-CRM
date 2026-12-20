"""Competition judges (Adhérents › Juges): coaches read, admins write (api_auth.required_role)."""

from __future__ import annotations

from typing import Dict, List

from fastapi import APIRouter

from api.judges.schemas import (
    ChildStatusIn, ChildSuggestions, JudgeDone, JudgeIn, JudgeList, MemberDiplomasIn, MemberJudgeIn, ParentFields,
    ParentIdentityIn, ParentSuggestions, ReferenceChildIn,
)
from api.responses import STORAGE_ERRORS, SUCCESS, error_responses
from domain.judges.qualifications import ParentQualification, Qualification
from infrastructure.sqlite.judges import ParentDetails
from services.judges import child_suggestions
from services.judges.child_suggestions import JudgeSuggestions, SuggestedChild
from services.judges.judges import JudgeService, JudgeWithStatistics

router = APIRouter()


def _parent_details(body: ParentFields) -> ParentDetails:
    return ParentDetails(last_name=body.last_name.upper(), first_name=body.first_name, email=body.email, phone=body.phone,
                         licence_ffme=body.licence,
                         qualifications=[ParentQualification(discipline=held.discipline, level=held.level, date=held.date.isoformat())
                                         for held in body.qualifications])


@router.get("/api/judges", response_model=JudgeList, responses=error_responses(*STORAGE_ERRORS))
def list_judges() -> Dict[str, List[JudgeWithStatistics]]:
    """Every judge, with the competitions they are assigned to. 503 when the competitions cannot be read."""
    return {"judges": JudgeService.list_with_statistics()}


@router.get("/api/judges/child-suggestions", response_model=ChildSuggestions)
def list_child_suggestions() -> Dict[str, List[JudgeSuggestions]]:
    """Members who may be a child of a judge and are neither linked nor dismissed. Admins only, unlike the list of judges."""
    return {"judges": child_suggestions.for_every_judge()}


@router.post("/api/judges/child-suggestions", response_model=ParentSuggestions)
def suggest_parent_children(body: ParentIdentityIn) -> Dict[str, List[SuggestedChild]]:
    """Members who may be a child of a parent being added. Reads only: POST keeps the personal details out of the URL."""
    return {"children": child_suggestions.for_parent(f"{body.last_name} {body.first_name}", body.phone, body.email)}


@router.post("/api/judges", status_code=201, response_model=JudgeDone, responses=error_responses(404, 409))
def add_judge(body: JudgeIn) -> Dict[str, str]:
    if isinstance(body, MemberJudgeIn):
        JudgeService.add_member(body.user_id)
    else:
        JudgeService.add_parent(body.user_id, _parent_details(body), body.other_child_ids)
    return SUCCESS


@router.patch("/api/judges/{judge_id}", response_model=JudgeDone, responses=error_responses(404))
def edit_parent_judge(judge_id: int, body: ParentFields) -> Dict[str, str]:
    """Replaces every detail of a parent judge. 404 for a member judge: only their diplomas are edited here."""
    JudgeService.edit_parent(judge_id, _parent_details(body))
    return SUCCESS


@router.put("/api/judges/{judge_id}/diplomas", response_model=JudgeDone, responses=error_responses(404))
def set_member_diplomas(judge_id: int, body: MemberDiplomasIn) -> Dict[str, str]:
    """Replaces the judge diplomas of a member, until the next FFME import. 404 for a parent judge."""
    JudgeService.set_member_diplomas(judge_id, [Qualification(discipline=held.discipline, level=held.level)
                                                for held in body.qualifications])
    return SUCCESS


@router.put("/api/judges/{judge_id}/children/{user_id}", response_model=JudgeDone, responses=error_responses(400, 404, 409))
def set_judge_child(judge_id: int, user_id: int, body: ChildStatusIn) -> Dict[str, str]:
    """Links a member as a child of the judge, or dismisses them. 409 to dismiss the reference child of a parent judge."""
    JudgeService.set_child(judge_id, user_id, body.status)
    return SUCCESS


@router.put("/api/judges/{judge_id}/reference-child", response_model=JudgeDone, responses=error_responses(404, 409))
def set_reference_child(judge_id: int, body: ReferenceChildIn) -> Dict[str, str]:
    """Chooses which linked child gives a parent judge their address. 404 for a member judge, 409 for a child not linked."""
    JudgeService.set_reference_child(judge_id, body.user_id)
    return SUCCESS


@router.delete("/api/judges/{judge_id}", response_model=JudgeDone, responses=error_responses(404))
def remove_judge(judge_id: int) -> Dict[str, str]:
    JudgeService.remove(judge_id)
    return SUCCESS
