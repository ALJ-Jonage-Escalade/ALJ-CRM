"""Participants of a competition (array embedded in the competition document)."""

from __future__ import annotations

from fastapi import APIRouter

from api.competitions.schemas.participants import (
    CANCEL_MODES,
    ManualPayment,
    ParticipantAdd,
    ParticipantCancel,
    ParticipantUpdate,
)
from api.competitions.schemas.views import Competition, GroupLoaded
from api.responses import STORAGE_ERRORS, document_responses
from infrastructure.firestore.competitions.documents import CompetitionDoc
from services.json_types import Doc
from services.competitions.participants import ParticipantService as Service

router = APIRouter(prefix="/api/competitions/{competition_id}")


@router.post("/participants", response_model=None, responses=document_responses(Competition, 404, *STORAGE_ERRORS))
def add_participant(competition_id: int, body: ParticipantAdd) -> CompetitionDoc:
    """409 `not_licensed`, with the reason, when the member has no confirmed FFME licence for the competition's season."""
    return Service.add_participant(competition_id, body.adherent_id, body.selectionne)


@router.patch("/participants/{adherent_id}", response_model=None, responses=document_responses(Competition, 404, 409, *STORAGE_ERRORS))
def update_participant(competition_id: int, adherent_id: int, body: ParticipantUpdate) -> CompetitionDoc:
    """409 `already_paid` when unselecting a participant who paid: the page then asks the
    coach whether the money is lost or carried over (cancel route). With `unchanged_since`
    (offline queue): 409 `changed` or `competition_closed`, see the service."""
    return Service.update_participant(competition_id, adherent_id, selectionne=body.selectionne,
                                      unchanged_since=body.unchanged_since)


@router.post("/participants/{adherent_id}/manual-payment", response_model=None, responses=document_responses(Competition, 404, *STORAGE_ERRORS))
def record_manual_payment(competition_id: int, adherent_id: int, body: ManualPayment) -> CompetitionDoc:
    return Service.record_manual_payment(competition_id, adherent_id, body.montant)


@router.post("/participants/{adherent_id}/cancel", response_model=None, responses=document_responses(Competition, 404, *STORAGE_ERRORS))
def cancel_participant(competition_id: int, adherent_id: int, body: ParticipantCancel) -> CompetitionDoc:
    return Service.cancel_participant(competition_id, adherent_id, CANCEL_MODES[body.mode], body.note)


@router.delete("/participants/{adherent_id}", response_model=None, responses=document_responses(Competition, 404, *STORAGE_ERRORS))
def remove_participant(competition_id: int, adherent_id: int) -> CompetitionDoc:
    return Service.remove_participant(competition_id, adherent_id)


@router.post("/load-group", response_model=None, responses=document_responses(GroupLoaded, 404, *STORAGE_ERRORS))
def load_competition_group(competition_id: int) -> Doc:
    """Only the members with a confirmed FFME licence for the competition's season."""
    added, competition = Service.load_competition_group(competition_id)
    return {"added": added, "competition": competition}
