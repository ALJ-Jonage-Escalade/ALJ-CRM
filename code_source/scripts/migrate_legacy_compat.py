"""One-shot migration: the data older versions wrote, converted so the compatibility code can go (issue #171).

Runs against PRODUCTION BEFORE the deploy of the version without that code (it no longer reads the legacy shapes).
Take a Firestore export first. Run it when nobody is editing a competition: a competition document that needs a change
is rewritten as a whole. Delete this script and its test once it ran.

    uv run python scripts/migrate_legacy_compat.py                 # dry run: report only, nothing written
    uv run python scripts/migrate_legacy_compat.py --apply         # writes (asks to type the project id)
    uv run python scripts/migrate_legacy_compat.py --project <id>  # another project than the gcloud config's
    uv run python scripts/migrate_legacy_compat.py --emulator      # same against the emulator (dev/dev.env loaded)

Production access is your gcloud account (`gcloud auth login`, needs Firestore read/write on the project): the token
of `gcloud auth print-access-token`, the project of `gcloud config get-value project` unless `--project` is given.

- `competitions`: a document stored under a random Firestore id (old PWA) is moved to its canonical id `str(id)`; when
  several documents hold one business id, the most recently updated one is kept and the others deleted. The coaches of
  the legacy slots `coach1_id`..`coach3_id` go to `coach_ids` (unless the document already has `coach_ids`) and the
  slots are deleted. Participant rows lose the `gender` copied before plans/sex-enum.md. A document without `id` is
  reported, never changed.
- `crm_users`: a leftover `gender` is deleted; its value becomes `sex` when the document has none (a value not
  understood: reported by user id, `sex` left empty). Written like the cache sync (precondition on the version read,
  `_modified_at` bumped so instances pull it).
- `adherents` (directory): a document in the French shape (`nom`, `prenom`, `statut`, `saison`, one
  `emergency_name`/`emergency_phone`) is rewritten in the member vocabulary (member_directory.rebuild_member_directory),
  its contacts read from `crm_emergency_contacts` (the single legacy contact when the member has none there).

Re-runnable: a second run finds nothing to do. The report gives counts and ids, never names.
"""

from __future__ import annotations

import argparse
import os
import subprocess  # noqa: S404 (gcloud, fixed arguments)
import sys
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from unittest.mock import patch

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from domain.members.sex import parse_sex  # noqa: E402
from infrastructure import runtime_env  # noqa: E402
from infrastructure.firestore.client import FirestoreClient  # noqa: E402
from infrastructure.firestore.cloud_sync.common import COMMIT_CHUNK, collection_for  # noqa: E402
from infrastructure.firestore.cloud_sync.rest_store import RestStore  # noqa: E402
from infrastructure.firestore.competitions import documents  # noqa: E402

COACH_SLOTS = ("coach1_id", "coach2_id", "coach3_id")
# French directory key -> member vocabulary key (member_directory.rebuild_member_directory)
DIRECTORY_KEYS = {
    "nom": "last_name", "prenom": "first_name", "email": "email_primary", "email_secondaire": "email_secondary",
    "tarif": "tarif_name", "statut": "status", "saison": "season_name",
}
# Dropped from a directory document: the duplicate licence, the single contact and the old sex field
DIRECTORY_DROPPED = ("num_licence", "emergency_name", "emergency_phone", "gender")


@dataclass
class Report:
    moved: List[str] = field(default_factory=list)  # "doc id -> id"
    duplicates_deleted: List[str] = field(default_factory=list)  # doc ids
    without_id: List[str] = field(default_factory=list)  # doc ids
    coach_slots: List[Any] = field(default_factory=list)  # competition ids (Any: as stored)
    participant_gender: int = 0
    users_gender: int = 0
    users_sex_not_understood: List[Any] = field(default_factory=list)  # user ids
    directory: int = 0


def _coach_ids(doc: Dict[str, Any]) -> List[int]:
    """`coach_ids` when the document has it (even empty: stale slots are ignored), else the slots, in order, distinct."""
    raw = doc["coach_ids"] if doc.get("coach_ids") is not None else [doc.get(slot) for slot in COACH_SLOTS]
    ids: List[int] = []
    for value in raw:
        try:
            coach_id = int(value)
        except (TypeError, ValueError):
            continue
        if coach_id not in ids:
            ids.append(coach_id)
    return ids


def migrated_competition(doc: Dict[str, Any], report: Report) -> Optional[Dict[str, Any]]:
    """The competition document without its legacy fields, None when it has none."""
    clean = documents.clean_doc(doc)
    changed = False
    if any(slot in clean for slot in COACH_SLOTS):
        clean["coach_ids"] = _coach_ids(clean)
        for slot in COACH_SLOTS:
            clean.pop(slot, None)
        report.coach_slots.append(clean.get("id"))
        changed = True
    rows = clean.get("participants") or []
    if any("gender" in row for row in rows):
        report.participant_gender += sum(1 for row in rows if "gender" in row)
        clean["participants"] = [{k: v for k, v in row.items() if k != "gender"} for row in rows]
        changed = True
    return clean if changed else None


def migrate_competitions(apply: bool, report: Report) -> None:
    newest: Dict[str, Dict[str, Any]] = {}  # business id -> most recently updated document
    older: List[Dict[str, Any]] = []
    for doc in FirestoreClient.list_documents(documents.COLLECTION_COMPETITIONS):
        if doc.get("id") is None:
            report.without_id.append(str(doc["_doc_id"]))
            continue
        key = str(doc["id"])
        kept = newest.get(key)
        if kept is not None and str(doc.get("updated_at") or "") <= str(kept.get("updated_at") or ""):
            older.append(doc)
            continue
        if kept is not None:
            older.append(kept)
        newest[key] = doc
    stale: List[str] = []  # document ids to delete
    for key, doc in newest.items():
        migrated = migrated_competition(doc, report)
        moved = str(doc["_doc_id"]) != key
        if moved:
            report.moved.append(f"{doc['_doc_id']} -> {key}")
            stale.append(str(doc["_doc_id"]))
        if apply and (moved or migrated is not None):
            FirestoreClient.upsert_document(documents.COLLECTION_COMPETITIONS, key, migrated or documents.clean_doc(doc))
    for doc in older:
        if str(doc["_doc_id"]) != str(doc["id"]):  # the canonical one was overwritten above
            report.duplicates_deleted.append(str(doc["_doc_id"]))
            stale.append(str(doc["_doc_id"]))
    if apply:
        for doc_id in stale:
            FirestoreClient.delete_document(documents.COLLECTION_COMPETITIONS, doc_id)


def migrate_users(store: RestStore, apply: bool, report: Report) -> None:
    writes = []
    for doc in store.list_all(collection_for("users")):
        fields = doc["fields"]
        if doc.get("deleted") or "gender" not in fields:
            continue
        report.users_gender += 1
        mask = ["gender"]
        new_fields: Dict[str, Any] = {}
        if not fields.get("sex"):
            sex = parse_sex(fields["gender"])
            if sex is None and fields["gender"]:
                report.users_sex_not_understood.append(fields.get("id"))
            new_fields["sex"] = sex.value if sex else None
            mask.append("sex")
        writes.append({
            "collection": collection_for("users"), "doc_id": doc["id"], "by": "migration legacy compat",
            "fields": new_fields, "mask": mask,  # `gender` in the mask, not in the fields: deleted
            "precondition": {"updateTime": doc["update_time"]} if doc.get("update_time") else {"exists": True},
        })
    if apply:
        for start in range(0, len(writes), COMMIT_CHUNK):
            store.commit(writes[start:start + COMMIT_CHUNK])


def emergency_contacts(store: RestStore) -> Dict[Any, List[Dict[str, str]]]:
    """{user id -> [{name, phone}] by position} from crm_emergency_contacts."""
    rows = [doc["fields"] for doc in store.list_all(collection_for("emergency_contacts")) if not doc.get("deleted")]
    rows.sort(key=lambda row: (int(row.get("position") or 0), int(row.get("id") or 0)))
    contacts: Dict[Any, List[Dict[str, str]]] = {}
    for row in rows:
        contacts.setdefault(row.get("user_id"), []).append({"name": str(row.get("name") or ""), "phone": str(row.get("phone") or "")})
    return contacts


def migrated_member(doc: Dict[str, Any], contacts: Dict[Any, List[Dict[str, str]]]) -> Optional[Dict[str, Any]]:
    """The directory document in the member vocabulary, None when it already is."""
    clean = documents.clean_doc(doc)
    if not any(key in clean for key in (*DIRECTORY_KEYS, *DIRECTORY_DROPPED)):
        return None
    out = {DIRECTORY_KEYS.get(key, key): value for key, value in clean.items() if key not in DIRECTORY_DROPPED}
    out["licence_ffme"] = str(clean.get("licence_ffme") or clean.get("num_licence") or "")
    if "sex" not in clean:
        sex = parse_sex(clean.get("gender"))
        out["sex"] = sex.value if sex else None
    if "emergency_contacts" not in clean:
        legacy = {"name": str(clean.get("emergency_name") or ""), "phone": str(clean.get("emergency_phone") or "")}
        out["emergency_contacts"] = contacts.get(clean.get("id")) or ([legacy] if legacy["name"] or legacy["phone"] else [])
    return out


def migrate_directory(store: RestStore, apply: bool, report: Report) -> None:
    contacts = emergency_contacts(store)
    for doc in FirestoreClient.list_documents(documents.COLLECTION_ADHERENTS):
        migrated = migrated_member(doc, contacts)
        if migrated is None:
            continue
        report.directory += 1
        if apply:
            FirestoreClient.upsert_document(documents.COLLECTION_ADHERENTS, str(doc["_doc_id"]), migrated)


def _ids(values: List[Any]) -> str:
    return ", ".join(str(value) for value in values)


def print_report(report: Report, apply: bool) -> None:
    verb = "migrés" if apply else "à migrer"
    print(f"\ncompetitions : {len(report.moved)} document(s) à identifiant aléatoire {'déplacés' if apply else 'à déplacer'}"
          + (f" ({'; '.join(report.moved)})" if report.moved else ""))
    print(f"  doublons {'supprimés' if apply else 'à supprimer'} : {len(report.duplicates_deleted)}"
          + (f" ({_ids(report.duplicates_deleted)})" if report.duplicates_deleted else ""))
    print(f"  emplacements coach1_id..coach3_id {verb} : {len(report.coach_slots)}"
          + (f" (compétitions {_ids(report.coach_slots)})" if report.coach_slots else ""))
    print(f"  participants avec `gender` {verb} : {report.participant_gender}")
    if report.without_id:
        print(f"⚠️ {len(report.without_id)} document(s) sans `id`, laissés tels quels : {_ids(report.without_id)}")
    print(f"\ncrm_users avec `gender` {verb} : {report.users_gender}")
    if report.users_sex_not_understood:
        print(f"⚠️ sexe non reconnu (laissé vide) : users {_ids(report.users_sex_not_understood)}")
    print(f"\nadherents (annuaire) {verb} : {report.directory}")
    if not apply:
        print("\nSimulation : rien n'a été écrit. Relancez avec --apply pour écrire.")


def gcloud(*args: str) -> str:
    """The output of `gcloud <args>`; SystemExit when gcloud is missing or fails (not logged in)."""
    try:
        # Fixed arguments, no shell; gcloud resolved through PATH as typed in a terminal
        result = subprocess.run(["gcloud", *args], capture_output=True, text=True, check=True, timeout=60)  # noqa: S603, S607
    except FileNotFoundError:
        raise SystemExit("gcloud introuvable : installez le Google Cloud SDK puis lancez `gcloud auth login`.")
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"gcloud {' '.join(args)} a échoué (gcloud auth login ?) : {error.stderr.strip()}")
    return result.stdout.strip()


def _run(store: RestStore, apply: bool, production: bool) -> int:
    if apply and production:
        typed = input(f"Écriture en production : tapez l'identifiant du projet ({store.project_id}) pour confirmer : ")
        if typed.strip() != store.project_id:
            print("Confirmation incorrecte : rien n'a été écrit.", file=sys.stderr)
            return 1
    report = Report()
    migrate_competitions(apply, report)
    # Directory before users: a directory document without `sex` reads its `gender`
    migrate_directory(store, apply, report)
    migrate_users(store, apply, report)
    print_report(report, apply)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--apply", action="store_true", help="write the changes (default: dry run)")
    parser.add_argument("--emulator", action="store_true", help="allow the Firestore emulator (FIRESTORE_EMULATOR_HOST)")
    parser.add_argument("--project", help="Firestore project (default: gcloud config get-value project)")
    args = parser.parse_args(argv)

    emulator = runtime_env.firestore_emulator_host()
    if os.environ.get("FIRESTORE_EMULATOR_HOST") and not emulator:
        # The emulator is only used in dev mode: without ALJ_ENV=dev this would silently target production
        print("FIRESTORE_EMULATOR_HOST défini sans ALJ_ENV=dev : environnement incohérent, chargez dev/dev.env "
              "(émulateur) ou retirez la variable (production).", file=sys.stderr)
        return 2
    if emulator and not args.emulator:
        print(f"FIRESTORE_EMULATOR_HOST={emulator} : ajoutez --emulator pour migrer l'émulateur.", file=sys.stderr)
        return 2
    if args.emulator and not emulator:
        print("--emulator sans FIRESTORE_EMULATOR_HOST : chargez dev/dev.env.", file=sys.stderr)
        return 2
    if emulator:
        store = RestStore()
        print(f"Projet Firestore : {store.project_id} (émulateur {emulator})")
        return _run(store, args.apply, production=False)

    project = args.project or gcloud("config", "get-value", "project")
    if not project:
        print("Aucun projet : `gcloud config set project <id>` ou --project <id>.", file=sys.stderr)
        return 2
    token = gcloud("auth", "print-access-token")  # valid one hour: the run takes seconds
    print(f"Projet Firestore : {project} (PRODUCTION, compte gcloud {gcloud('config', 'get-value', 'account')})")
    store = RestStore(project, lambda: token)
    # The competitions and directory go through FirestoreClient, which takes the app's own account otherwise
    with patch.object(FirestoreClient, "get_project_id", return_value=project), \
            patch.object(FirestoreClient, "get_access_token", return_value=token):
        return _run(store, args.apply, production=True)


if __name__ == "__main__":
    runtime_env.load_env_files()  # .env files as the server reads them (never at import: tests call main())
    sys.exit(main())
