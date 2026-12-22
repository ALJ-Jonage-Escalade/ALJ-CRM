"""scripts/migrate_legacy_compat.py over an in-memory Firestore (crm_* through a fake RestStore). Deleted with the
script once it has run in production (issue #171)."""

from __future__ import annotations

import importlib.util
import os
import sys
from typing import Any, Dict, List

from support.fake_firestore import FirestoreRepoTestCase

from infrastructure.firestore.competitions import competitions, documents, member_directory

_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "scripts",
                       "migrate_legacy_compat.py")
_spec = importlib.util.spec_from_file_location("migrate_legacy_compat", _SCRIPT)
assert _spec and _spec.loader
migration = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = migration  # its dataclasses look their module up
_spec.loader.exec_module(migration)


class FakeStore:
    """The RestStore calls of the script: documents as RestStore parses them, commits applied with their mask
    (a masked field absent from the fields is deleted, as on Firestore)."""
    project_id = "demo-alj"

    def __init__(self, collections: Dict[str, List[Dict[str, Any]]]):
        self.docs = {name: {str(i): {"id": str(i), "fields": dict(fields), "deleted": False, "update_time": "t0"}
                            for i, fields in enumerate(rows)} for name, rows in collections.items()}
        self.commits: List[List[Dict[str, Any]]] = []

    def list_all(self, collection: str) -> List[Dict[str, Any]]:
        return [dict(d, fields=dict(d["fields"])) for d in self.docs.get(collection, {}).values()]

    def commit(self, writes: List[Dict[str, Any]]) -> None:
        self.commits.append(writes)
        for w in writes:
            fields = self.docs[w["collection"]][w["doc_id"]]["fields"]
            for name in w["mask"]:
                if name in w["fields"]:
                    fields[name] = w["fields"][name]
                else:
                    fields.pop(name, None)


def users_store() -> FakeStore:
    """GRANGER with only `gender`; WEASLEY with both (`sex` wins); LOVEGOOD with a value not understood; POTTER
    already migrated. Contacts of GRANGER (id 1) in crm_emergency_contacts, second one first in the collection."""
    return FakeStore({
        "crm_users": [
            {"id": 1, "last_name": "GRANGER", "gender": "Femme"},
            {"id": 2, "last_name": "WEASLEY", "gender": "Homme", "sex": "F"},
            {"id": 3, "last_name": "LOVEGOOD", "gender": "X"},
            {"id": 4, "last_name": "POTTER", "sex": "H"},
        ],
        "crm_emergency_contacts": [
            {"id": 11, "user_id": 1, "name": "Père", "phone": "0622222222", "position": 1},
            {"id": 10, "user_id": 1, "name": "Mère", "phone": "0611111111", "position": 0},
        ],
    })


class TestMigrateCompetitions(FirestoreRepoTestCase):

    def run_competitions(self, apply: bool):
        report = migration.Report()
        migration.migrate_competitions(apply, report)
        return report

    def seed(self, doc_id: str, **fields) -> None:
        self.fake.upsert_document(documents.COLLECTION_COMPETITIONS, doc_id, fields)

    def test_dry_run_reports_without_writing(self):
        self.seed("randomKey", id=42, nom="Épreuve web", updated_at="2026-01-02")
        before = {k: dict(v) for k, v in self.fake.store["competitions"].items()}
        report = self.run_competitions(apply=False)
        self.assertEqual(report.moved, ["randomKey -> 42"])
        self.assertEqual(self.fake.store["competitions"], before)

    def test_random_id_moved_to_the_canonical_id(self):
        self.seed("randomKey", id=42, nom="Épreuve web", coach_ids=[], participants=[], updated_at="2026-01-02")
        self.run_competitions(apply=True)
        self.assertEqual(list(self.fake.store["competitions"]), ["42"])
        self.assertEqual(competitions.get_competition(42).nom, "Épreuve web")

    def test_duplicates_keep_the_most_recent(self):
        self.seed("7", id=7, nom="Ancienne", updated_at="2026-01-01")
        self.seed("legacy7", id=7, nom="Récente", updated_at="2026-01-05")
        self.seed("older7", id=7, nom="Plus ancienne", updated_at="2025-12-01")
        report = self.run_competitions(apply=True)
        self.assertEqual(self.fake.store["competitions"], {"7": {"id": 7, "nom": "Récente", "updated_at": "2026-01-05"}})
        self.assertEqual((report.moved, report.duplicates_deleted), (["legacy7 -> 7"], ["older7"]))

    def test_coach_slots_become_coach_ids(self):
        self.seed("5", id=5, coach1_id=2, coach2_id=None, coach3_id="1")
        self.seed("6", id=6, coach_ids=[], coach1_id=3)  # coaches removed since: the stale slot stays out
        report = self.run_competitions(apply=True)
        self.assertEqual(self.fake.store["competitions"]["5"], {"id": 5, "coach_ids": [2, 1]})
        self.assertEqual(self.fake.store["competitions"]["6"], {"id": 6, "coach_ids": []})
        self.assertEqual(sorted(report.coach_slots), [5, 6])

    def test_participant_gender_dropped(self):
        self.seed("8", id=8, participants=[{"adherent_id": 1, "gender": "Homme", "updated_at": "t"}, {"adherent_id": 2}])
        report = self.run_competitions(apply=True)
        self.assertEqual(self.fake.store["competitions"]["8"]["participants"], [{"adherent_id": 1, "updated_at": "t"}, {"adherent_id": 2}])
        self.assertEqual(report.participant_gender, 1)

    def test_document_without_id_left_alone_and_rerun_changes_nothing(self):
        self.seed("noId", nom="Sans identifiant")
        self.seed("9", id=9, coach1_id=1)
        self.run_competitions(apply=True)
        report = self.run_competitions(apply=True)
        self.assertEqual(report.without_id, ["noId"])
        self.assertEqual((report.moved, report.duplicates_deleted, report.coach_slots), ([], [], []))
        self.assertIn("noId", self.fake.store["competitions"])


class TestMigrateUsers(FirestoreRepoTestCase):

    def test_gender_deleted_and_read_as_sex_when_missing(self):
        store = users_store()
        report = migration.Report()
        migration.migrate_users(store, False, report)
        self.assertEqual((store.commits, report.users_gender), ([], 3))
        migration.migrate_users(store, True, report)
        users = {d["fields"]["id"]: d["fields"] for d in store.list_all("crm_users")}
        self.assertEqual({user_id: (fields.get("sex"), "gender" in fields) for user_id, fields in users.items()},
                         {1: ("F", False), 2: ("F", False), 3: (None, False), 4: ("H", False)})
        self.assertEqual(report.users_sex_not_understood, [3, 3])  # by id (dry run, then the run), never by name
        self.assertEqual(store.commits[0][0]["precondition"], {"updateTime": "t0"})  # never over a concurrent write
        rerun = migration.Report()
        migration.migrate_users(store, True, rerun)
        self.assertEqual(rerun.users_gender, 0)


class TestMigrateDirectory(FirestoreRepoTestCase):

    def test_french_shape_rewritten_in_member_vocabulary(self):
        legacy = {"id": 1, "nom": "GRANGER", "prenom": "Hermione", "licence_ffme": "", "num_licence": "123456",
                  "email": "h@test.fr", "email_secondaire": "", "tarif": "Compétition U18", "statut": "Terminé",
                  "saison": "2026-2027", "creneau_groupe": "Compét", "gender": "Femme",
                  "emergency_name": "Ancien", "emergency_phone": "0600000000", "badge_rouge": "Non"}
        self.fake.upsert_document(documents.COLLECTION_ADHERENTS, "1", legacy)
        self.fake.upsert_document(documents.COLLECTION_ADHERENTS, "2", {
            "id": 2, "nom": "WEASLEY", "emergency_name": "Molly", "emergency_phone": "0633333333", "sex": "H"})
        store = users_store()
        report = migration.Report()
        migration.migrate_directory(store, True, report)
        self.assertEqual(report.directory, 2)
        self.assertEqual(self.fake.store["adherents"]["1"], {
            "id": 1, "last_name": "GRANGER", "first_name": "Hermione", "licence_ffme": "123456", "email_primary": "h@test.fr",
            "email_secondary": "", "tarif_name": "Compétition U18", "status": "Terminé", "season_name": "2026-2027",
            "creneau_groupe": "Compét", "sex": "F", "badge_rouge": "Non",
            "emergency_contacts": [{"name": "Mère", "phone": "0611111111"}, {"name": "Père", "phone": "0622222222"}],
        })
        # No contact in crm_emergency_contacts: the single legacy one is kept
        self.assertEqual(self.fake.store["adherents"]["2"]["emergency_contacts"], [{"name": "Molly", "phone": "0633333333"}])
        member_directory.invalidate_cache()
        self.assertEqual([m["last_name"] for m in member_directory.list_members(statuses=["Terminé"])], ["GRANGER"])

        rerun = migration.Report()
        migration.migrate_directory(store, True, rerun)
        self.assertEqual(rerun.directory, 0)
