"""Competition judges (Adhérents › Juges): coaches read, admins write (api_auth.required_role)."""

from __future__ import annotations

from typing import Dict, List

from fastapi import APIRouter

from api.judges.schemas import JudgeDone, JudgeIn, JudgeList, MemberJudgeIn, ParentFields
from api.responses import SUCCESS, error_responses
from domain.judges.qualifications import ParentQualification
from infrastructure.sqlite.judges import ParentDetails
from services.judges.judges import Judge, JudgeService

router = APIRouter()


def _parent_details(body: ParentFields) -> ParentDetails:
    return ParentDetails(last_name=body.last_name.upper(), first_name=body.first_name, email=body.email, phone=body.phone,
                         licence_ffme=body.licence,
                         qualifications=[ParentQualification(discipline=held.discipline, level=held.level, date=held.date.isoformat())
                                         for held in body.qualifications])


@router.get("/api/judges", response_model=JudgeList)
def list_judges() -> Dict[str, List[Judge]]:
    return {"judges": JudgeService.list_judges()}


@router.post("/api/judges", status_code=201, response_model=JudgeDone, responses=error_responses(404, 409))
def add_judge(body: JudgeIn) -> Dict[str, str]:
    if isinstance(body, MemberJudgeIn):
        JudgeService.add_member(body.user_id)
    else:
        JudgeService.add_parent(body.user_id, _parent_details(body))
    return SUCCESS


@router.patch("/api/judges/{judge_id}", response_model=JudgeDone, responses=error_responses(404))
def edit_parent_judge(judge_id: int, body: ParentFields) -> Dict[str, str]:
    """Replaces every detail of a parent judge. 404 for a member judge: edited on their member record."""
    JudgeService.edit_parent(judge_id, _parent_details(body))
    return SUCCESS


@router.delete("/api/judges/{judge_id}", response_model=JudgeDone, responses=error_responses(404))
def remove_judge(judge_id: int) -> Dict[str, str]:
    JudgeService.remove(judge_id)
    return SUCCESS
