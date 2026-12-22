"""Participants of a competition (array embedded in the competition document).

Every write goes through the repository's optimistic lock (re-read and retried on a
concurrent change). Knows nothing about HTTP: failures are raised as domain.errors.
"""

from __future__ import annotations

from typing import Optional, Tuple

from domain.competitions.models import CancelledStatus, CompetitionStatus
from domain.errors import Conflict, NotFound
from infrastructure.firestore.competitions import competitions, participants
from infrastructure.firestore.competitions.documents import CompetitionDoc
from services.competitions.eligibility import adding_problem, licensed_group
from services.competitions.store import require_competition, write


def _written(competition_id: int, doc: Optional[dict]) -> CompetitionDoc:
    """The competition as the write left it. `doc` None (nothing written): the competition is
    read, which also raises NotFound when it does not exist."""
    return competitions.competition_api_doc(doc) if doc is not None else require_competition(competition_id)


def _require_open(competition_id: int) -> None:
    """Changes queued offline are refused on an archived competition (Conflict
    `competition_closed`); online changes keep working there."""
    if require_competition(competition_id).get("statut") == CompetitionStatus.CLOSE:
        raise Conflict("Compétition archivée : modification refusée.", "competition_closed")


def _participant_not_found(competition_id: int) -> NotFound:
    require_competition(competition_id)  # unknown competition: its own message
    return NotFound("Compétiteur absent de cette compétition.")


class ParticipantService:
    """Each write answers with the document it wrote: one read of the competition (inside
    the write) instead of an existence check before and a read after. Adding members reads it
    once more, before: its date gives the season their licence is checked for."""

    @staticmethod
    @write
    def add_participant(competition_id: int, adherent_id: int, selectionne: bool) -> CompetitionDoc:
        """Refused (Conflict `not_licensed`) without a confirmed FFME licence for the competition's season; a member
        already listed is only (re)selected."""
        problem = adding_problem(competition_id, adherent_id)
        if problem:
            raise Conflict(problem, "not_licensed")
        return _written(competition_id, participants.add_participant_doc(competition_id, adherent_id, selectionne))

    @staticmethod
    @write
    def update_participant(competition_id: int, adherent_id: int,
                           selectionne: bool,
                           unchanged_since: Optional[str] = None) -> CompetitionDoc:
        """Unselecting a participant who paid is refused (Conflict `already_paid`): the
        coach must then choose whether the money is lost or carried over (cancel_participant).

        `unchanged_since`: the participant's `updated_at` the client saw, sent with a change
        queued on a phone while offline. The change is refused when the participant changed
        meanwhile (Conflict `changed`) or on an archived competition (`competition_closed`); a
        selection already at the new value is accepted without a write.

        A member not listed is NotFound: only add_participant adds one."""
        if unchanged_since is not None:
            _require_open(competition_id)
        try:
            doc = participants.set_selection_doc(competition_id, adherent_id, selectionne, refuse_unselect_paid=True,
                                                 unchanged_since=unchanged_since)
        except participants.ParticipantAlreadyPaid as e:
            raise Conflict("Ce compétiteur a déjà payé : choisissez le sort de son paiement.",
                           "already_paid") from e
        except participants.ParticipantChanged as e:
            raise Conflict("Modifié entre-temps sur un autre appareil : modification refusée.", "changed") from e
        written = _written(competition_id, doc)
        if not any(p.get("adherent_id") == adherent_id for p in written.get("participants") or []):
            raise _participant_not_found(competition_id)
        return written

    @staticmethod
    @write
    def record_manual_payment(competition_id: int, adherent_id: int, montant: float) -> CompetitionDoc:
        """Cheque or cash: the participant becomes selected and paid."""
        doc = participants.record_manual_payment_doc(competition_id, adherent_id, montant)
        if doc is None:
            raise NotFound("Compétition ou compétiteur introuvable.")
        return competitions.competition_api_doc(doc)

    @staticmethod
    @write
    def cancel_participant(competition_id: int, adherent_id: int, payment_status: CancelledStatus,
                           note: str) -> CompetitionDoc:
        """`payment_status`: PaymentStatus.ANNULE_PERDU (money kept) or ANNULE_REPORTE (credit)."""
        doc = participants.mark_cancelled_doc(competition_id, adherent_id, payment_status, note)
        if doc is None:
            raise NotFound("Compétition ou compétiteur introuvable.")
        return competitions.competition_api_doc(doc)

    @staticmethod
    @write
    def remove_participant(competition_id: int, adherent_id: int) -> CompetitionDoc:
        doc = participants.remove_participant_doc(competition_id, adherent_id)
        if doc is None:
            raise NotFound("Compétition ou compétiteur introuvable.")
        return competitions.competition_api_doc(doc)

    @staticmethod
    @write
    def load_competition_group(competition_id: int) -> Tuple[int, CompetitionDoc]:
        """Adds the members of the « Compétition » tariff not already listed (not invited), only those with a confirmed
        FFME licence for the competition's season. Returns (number added, competition)."""
        added, doc = participants.load_competition_group_doc(competition_id, licensed_group(competition_id))
        return added, _written(competition_id, doc)
