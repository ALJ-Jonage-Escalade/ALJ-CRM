"""scripts/migrate_judges.py over an in-memory Firestore. Deleted with the script once it has run in production
(plans/judges.md F8)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "migrate_judges.py"
_spec = importlib.util.spec_from_file_location("migrate_judges", _SCRIPT)
assert _spec and _spec.loader
migration = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(migration)

JUDGE = "Initiateur SAE, Juge de bloc local"


def fake_store(**tables: list[dict[str, Any]]) -> MagicMock:
    store = MagicMock(project_id="demo-alj")
    store.list_all.side_effect = lambda collection: [
        {"fields": fields, "deleted": fields.get("deleted", False)} for fields in tables.get(collection.removeprefix("crm_"), [])]
    store.max_int_id.return_value = 7
    return store


def members_store() -> MagicMock:
    """Only 1 is to add: 2 is a judge already, 3 has no judge diploma, 4 cancelled, 5 was there last season only."""
    return fake_store(
        seasons=[{"id": 1, "is_active": 0}, {"id": 2, "is_active": 1}],
        orders=[{"id": 10, "season_id": 1}, {"id": 20, "season_id": 2}],
        purchases=[{"user_id": user_id, "order_id": 20, "status": "Terminé"} for user_id in (1, 2, 3)]
        + [{"user_id": 4, "order_id": 20, "status": "Annulé"}, {"user_id": 5, "order_id": 10, "status": "Terminé"}],
        users=[{"id": 1, "raw_diplomas": JUDGE}, {"id": 2, "raw_diplomas": JUDGE}, {"id": 3, "raw_diplomas": "Initiateur SAE"},
               {"id": 4, "raw_diplomas": JUDGE}, {"id": 5, "raw_diplomas": JUDGE}],
        judges=[{"id": 6, "type": "MEMBER", "user_id": 2}, {"id": 7, "type": "MEMBER", "user_id": 1, "deleted": True}])


def test_dry_run_writes_nothing() -> None:
    store = members_store()
    assert migration.missing_judges(store) == [1]
    assert migration._run(store, apply=False, production=False) == 0
    store.commit.assert_not_called()


def test_apply_adds_the_missing_judges_after_the_last_id() -> None:
    store = members_store()
    migration._run(store, apply=True, production=False)
    [write] = store.commit.call_args.args[0]
    assert (write["collection"], write["doc_id"], write["precondition"]) == ("crm_judges", "8", {"exists": False})
    assert (write["fields"]["id"], write["fields"]["type"], write["fields"]["user_id"]) == (8, "MEMBER", 1)
