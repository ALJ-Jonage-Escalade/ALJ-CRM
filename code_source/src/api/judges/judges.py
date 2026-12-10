"""Competition judges (Adhérents › Juges): coaches read, admins write (api_auth.required_role)."""

from __future__ import annotations

from typing import Dict

from fastapi import APIRouter

from api.judges.schemas import JudgeDone, JudgeList, MemberJudgeIn
from api.responses import SUCCESS, error_responses
from services.judges import judges
from services.judges.judges import JudgeService

router = APIRouter()


@router.get("/api/judges", response_model=JudgeList)
def list_judges() -> judges.JudgeList:
    return JudgeService.list_judges()


@router.post("/api/judges", status_code=201, response_model=JudgeDone, responses=error_responses(404, 409))
def add_judge(body: MemberJudgeIn) -> Dict[str, str]:
    JudgeService.add_member(body.user_id)
    return SUCCESS


@router.delete("/api/judges/{judge_id}", response_model=JudgeDone, responses=error_responses(404))
def remove_judge(judge_id: int) -> Dict[str, str]:
    JudgeService.remove(judge_id)
    return SUCCESS
