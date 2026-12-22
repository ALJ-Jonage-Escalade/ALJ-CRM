"""Who can be added to a competition: a member with a confirmed FFME licence for the competition's season."""

from __future__ import annotations

import datetime
from typing import NamedTuple, Optional

from domain.members.age_rules import season_of
from domain.utils import normalize_string

# FFME licence confirmed. The web page offers the same members: COMPETITOR_STATUSES,
# frontend/src/pages/competitions/competitions.ts
COMPETITOR_STATUS = "Terminé"


class SeasonMembership(NamedTuple):
    """A member's membership of one season."""
    status: str  # normalized (domain.members.view.normalize_status)
    tarif: str
    licence: str  # trimmed, empty without a number


def competition_season(date_competition: object) -> str:
    """The season a competition belongs to, from its stored date; the season of today when it has none."""
    try:
        day = datetime.date.fromisoformat(str(date_competition or "").strip()[:10])
    except ValueError:
        day = datetime.date.today()
    return season_of(day)


def licence_problem(membership: Optional[SeasonMembership], season: str) -> Optional[str]:
    """Why the member cannot be added to a competition of `season` (for the coach), None when they can.
    `membership`: theirs for that season, None without one."""
    if membership is None:
        return f"Pas de licence FFME pour la saison {season} : aucune adhésion cette saison-là."
    if membership.status != COMPETITOR_STATUS:
        return f"Inscription non terminée pour la saison {season} : licence FFME non confirmée."
    if not membership.licence:
        return "Numéro de licence FFME manquant sur la fiche de l'adhérent."
    return None


def in_competition_group(membership: SeasonMembership) -> bool:
    """Registered for the season at a « Compétition » tariff."""
    return "competition" in normalize_string(membership.tarif)
