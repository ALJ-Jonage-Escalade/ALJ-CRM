"""Bodies of the competition routes (api.competitions.competitions)."""

from __future__ import annotations

import re
from typing import Annotated, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from api.request_body import RequestBody
from domain.competitions.models import STATUTS_COMPETITION, CompetitionStatus
from domain.members.ffme_category import Category

CategoryPrices = Dict[Category, Annotated[float, Field(ge=0)]]

_ISO_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})?$")


def _check_statut(value: Optional[str]) -> Optional[str]:
    if value is not None and value not in STATUTS_COMPETITION:
        raise ValueError(f"statut must be one of {', '.join(STATUTS_COMPETITION)}")
    return value


def _distinct(value: Optional[List[int]]) -> Optional[List[int]]:
    """Coach ids in the order given, duplicates dropped (no length limit, plan C2)."""
    return None if value is None else list(dict.fromkeys(value))


def _check_date(value: Optional[str]) -> Optional[str]:
    if value is not None and not _ISO_DATE.match(value):
        raise ValueError("date must be YYYY-MM-DD or empty")
    return value


class CompetitionCreate(RequestBody):
    nom: str = Field(min_length=1)
    id_ffme: str = ""
    date_competition: str = ""
    date_fin: str = ""
    deadline: str = ""
    prix: float = Field(0.0, ge=0)
    prix_categories: CategoryPrices = Field(default_factory=dict)
    statut: str = CompetitionStatus.EN_PREPARATION
    coach_ids: List[int] = Field(default_factory=list)
    url_resultats: str = ""  # MyCompet results page, also found by the fetch-results route
    whatsapp_link: str = ""
    # Pass-through fields of the bureau page, stored without validation (plan appendix B)
    lieu: Optional[str] = None
    type: Optional[str] = None

    _statut = field_validator("statut")(_check_statut)
    _dates = field_validator("date_competition", "date_fin", "deadline")(_check_date)
    _coaches = field_validator("coach_ids")(_distinct)


class CompetitionUpdate(RequestBody):
    """Partial update: only the fields sent are changed."""
    nom: Optional[str] = Field(None, min_length=1)
    id_ffme: Optional[str] = None
    date_competition: Optional[str] = None
    date_fin: Optional[str] = None
    deadline: Optional[str] = None
    prix: Optional[float] = Field(None, ge=0)
    prix_categories: Optional[CategoryPrices] = Field(None, description="Replaces all the category prices; {} removes them")
    statut: Optional[str] = None
    coach_ids: Optional[List[int]] = None
    url_resultats: Optional[str] = None
    whatsapp_link: Optional[str] = None
    lieu: Optional[str] = None
    type: Optional[str] = None

    _statut = field_validator("statut")(_check_statut)
    _dates = field_validator("date_competition", "date_fin", "deadline")(_check_date)
    _coaches = field_validator("coach_ids")(_distinct)


class CompetitionFfmeLookup(BaseModel):
    """Informations de la compétition extraites de MyCompet FFME par son numéro."""
    id_ffme: str
    nom: str
    date_competition: Optional[str] = None
    date_fin: Optional[str] = None
    lieu: Optional[str] = None
    type: Optional[str] = None

