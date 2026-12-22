"""Judges of a competition. Not a Firestore-only router (server.FIRESTORE_ONLY_PATHS): the judges are read from the
SQLite cache, the copies written to the competition document."""

from __future__ import annotations

from fastapi import APIRouter

from api.competitions.schemas.judges import CompetitionJudgesIn
from api.competitions.schemas.views import Competition
from api.responses import STORAGE_ERRORS, document_responses
from infrastructure.firestore.competitions.documents import CompetitionDoc
from services.competitions.judges import CompetitionJudgeService

router = APIRouter(prefix="/api/competitions")


@router.put("/{competition_id}/judges", response_model=None, responses=document_responses(Competition, 404, *STORAGE_ERRORS))
def set_competition_judges(competition_id: int, body: CompetitionJudgesIn) -> CompetitionDoc:
    """Replaces the judges of the competition (a copy of each is kept, plans/competition-judges.md)."""
    return CompetitionJudgeService.set_judges(competition_id, body.judge_ids)
