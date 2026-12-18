"""Competitions: list, create, partial update, delete, archive.

Over infrastructure.firestore.competitions (shared with the HelloAsso webhook and the MyCompet
results, so they all write with the same rules). Knows nothing about HTTP: failures are
raised as domain.errors.
"""

from __future__ import annotations

import datetime
from typing import Any, Dict, List

from domain.competitions.models import Competition, CompetitionStatus
from exports.competitors_excel import export_competitors_excel
from exports.competitors_pdf import export_competitors_pdf
from infrastructure.firestore.competitions import competitions
from infrastructure.firestore.competitions.documents import CompetitionDoc
from infrastructure.mycompet.scraper import scrape_competition_info_by_id
from services.competitions.store import cached_competitions, competition_not_found, require_competition, storage, write

# Fields stored as given, outside the domain model (plan appendix B)
PASS_THROUGH_FIELDS = ("lieu", "type")
COMPETITION_FIELDS = ("nom", "id_ffme", "date_competition", "date_fin", "deadline", "prix", "prix_categories", "statut",
                      "url_resultats", "whatsapp_link")


def _extra(fields: Dict[str, Any]) -> Dict[str, Any]:
    return {k: fields[k] for k in PASS_THROUGH_FIELDS if k in fields}


def _model_value(field: str, value: Any) -> Any:  # Any: a value of the validated body
    """The value of a body field as the Competition model holds it: `statut` as its enum (the schema checked it)."""
    return CompetitionStatus(value) if field == "statut" else value


class CompetitionService:

    @staticmethod
    @storage
    def list_competitions() -> List[CompetitionDoc]:
        return cached_competitions(competitions.list_competition_docs)

    @staticmethod
    @write
    def create_competition(fields: Dict[str, Any]) -> CompetitionDoc:
        """`fields`: validated body (api.competitions.schemas.competitions.CompetitionCreate)."""
        comp = Competition(**{k: _model_value(k, fields[k]) for k in COMPETITION_FIELDS if k in fields})
        comp.coach_ids = list(fields.get("coach_ids") or [])
        new_id = competitions.save_competition(comp, _extra(fields))
        return require_competition(new_id)

    @staticmethod
    @write
    def update_competition(competition_id: int, fields: Dict[str, Any]) -> CompetitionDoc:
        """Partial update: only the fields given are changed (participants untouched), on the
        version of the document read (a concurrent write to other fields is kept)."""
        def change(comp: Competition) -> None:
            for field in COMPETITION_FIELDS:
                if fields.get(field) is not None:
                    setattr(comp, field, _model_value(field, fields[field]))
            if "coach_ids" in fields:
                comp.coach_ids = list(fields["coach_ids"] or [])
        if not competitions.update_competition(competition_id, change, _extra(fields)):
            raise competition_not_found()
        return require_competition(competition_id)

    @staticmethod
    @write
    def delete_competition(competition_id: int) -> None:
        if not competitions.delete_competition(competition_id):
            raise competition_not_found()

    @staticmethod
    @write
    def archive_past_competitions() -> List[int]:
        """Closes the competitions that are over; returns their ids."""
        return competitions.archive_past_competitions(datetime.date.today().isoformat())

    @staticmethod
    def lookup_ffme(id_ffme: str) -> Dict[str, Any]:
        """Scrape MyCompet for competition metadata by its FFME ID."""
        return scrape_competition_info_by_id(id_ffme)

    @staticmethod
    @storage
    def export_excel(competition_id: int) -> bytes:
        comp = require_competition(competition_id)
        return export_competitors_excel(comp)

    @staticmethod
    @storage
    def export_pdf(competition_id: int) -> bytes:
        comp = require_competition(competition_id)
        return export_competitors_pdf(comp)

