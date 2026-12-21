"""Memberships of any season, read from the `crm_*` collections (the source of truth of the members).

The `adherents` directory only knows the active season, while a competition can belong to another one. Read straight
from Firestore: the competition routes and the webhook do not wait for the SQLite cache."""
from __future__ import annotations

from typing import Any

from domain.competitions.eligibility import COMPETITOR_STATUS, SeasonMembership
from domain.members.view import normalize_status
from infrastructure.firestore.client import FirestoreClient
from infrastructure.firestore.cloud_sync.common import DEL_FIELD, collection_for

# Any: Firestore values of mixed types
CrmDoc = dict[str, Any]


def _existing(docs: list[CrmDoc]) -> list[CrmDoc]:
    """Without the deleted rows, kept in Firestore as tombstones."""
    return [doc for doc in docs if not doc.get(DEL_FIELD)]


def season_memberships(season: str, adherent_id: int | None = None) -> dict[int, SeasonMembership]:
    """{member id -> membership of `season`}, of one member when `adherent_id` is given. A member with several
    registrations gets the confirmed one."""
    season_ids = [doc["id"] for doc in _existing(FirestoreClient.list_equal(collection_for("seasons"), "name", season))]
    order_ids = {doc["id"] for season_id in season_ids
                 for doc in _existing(FirestoreClient.list_equal(collection_for("orders"), "season_id", season_id))}
    if not order_ids:
        return {}
    if adherent_id is None:
        purchases = FirestoreClient.list_documents(collection_for("purchases"))
        users = FirestoreClient.list_documents(collection_for("users"))
    else:
        purchases = FirestoreClient.list_equal(collection_for("purchases"), "user_id", adherent_id)
        user = FirestoreClient.get_document(collection_for("users"), str(adherent_id))
        users = [user] if user else []
    licences = {doc["id"]: str(doc.get("licence_ffme") or "").strip() for doc in _existing(users)}

    memberships: dict[int, SeasonMembership] = {}
    for purchase in _existing(purchases):
        user_id = purchase.get("user_id")
        if user_id is None or user_id not in licences or purchase.get("order_id") not in order_ids:
            continue
        membership = SeasonMembership(status=normalize_status(purchase.get("status")),
                                      tarif=str(purchase.get("tarif_name") or ""), licence=licences[user_id])
        if user_id not in memberships or membership.status == COMPETITOR_STATUS:
            memberships[user_id] = membership
    return memberships
