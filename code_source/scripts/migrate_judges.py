"""One-shot script: adds to the judges the members whose judge diploma was imported before the FFME import did it
(plans/judges.md F8).

Run it once against PRODUCTION, after the deploy of the version with Adhérents › Juges: a second run would add back the
judges removed since. Delete this script and its test once it ran.

    uv run python scripts/migrate_judges.py                 # dry run: report only, nothing written
    uv run python scripts/migrate_judges.py --apply         # writes (asks to type the project id)
    uv run python scripts/migrate_judges.py --project <id>  # another project than the gcloud config's
    uv run python scripts/migrate_judges.py --emulator      # same against the emulator (dev/dev.env loaded)

Production access is your gcloud account (`gcloud auth login`, needs Firestore read/write on the project).

Adds the members with a judge diploma and a membership of the active season that was not cancelled, unless they are
judges already. Only writes new `crm_judges` documents, which the running instances pull like any other change.
"""

from __future__ import annotations

import argparse
import datetime
import os
import subprocess  # noqa: S404 (gcloud, fixed arguments)
import sys
from typing import Any, Dict, List, Optional

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from domain.judges.qualifications import judge_qualifications  # noqa: E402
from domain.members.view import is_cancelled  # noqa: E402
from infrastructure import runtime_env  # noqa: E402
from infrastructure.firestore.cloud_sync.common import collection_for  # noqa: E402
from infrastructure.firestore.cloud_sync.rest_store import RestStore  # noqa: E402

JUDGES = collection_for("judges")


def _live(store: RestStore, table: str) -> List[Dict[str, Any]]:  # Any: Firestore values
    return [doc["fields"] for doc in store.list_all(collection_for(table)) if not doc.get("deleted")]


def missing_judges(store: RestStore) -> List[int]:
    """Ids of the members to add."""
    active_seasons = {season["id"] for season in _live(store, "seasons") if season.get("is_active")}
    orders = {order["id"] for order in _live(store, "orders") if order.get("season_id") in active_seasons}
    registered = {purchase.get("user_id") for purchase in _live(store, "purchases")
                  if purchase.get("order_id") in orders and not is_cancelled(purchase.get("status"))}
    listed = {judge["user_id"] for judge in _live(store, "judges") if judge.get("type") == "MEMBER"}
    return sorted(user["id"] for user in _live(store, "users")
                  if user["id"] in registered - listed and judge_qualifications(user.get("raw_diplomas") or ""))


def add_judges(store: RestStore, user_ids: List[int]) -> None:
    """One document per judge, all or none; refused when an instance took one of the ids meanwhile (run it again)."""
    now = datetime.datetime.now().isoformat(timespec="seconds")
    first_id = store.max_int_id(JUDGES, "id") + 1
    store.commit([{
        "collection": JUDGES, "doc_id": str(judge_id), "by": "migration judges", "precondition": {"exists": False},
        "fields": {"id": judge_id, "type": "MEMBER", "user_id": user_id, "last_name": "", "first_name": "", "email": "",
                   "phone": "", "licence_ffme": "", "qualifications": "[]", "created_at": now, "updated_at": now},
    } for judge_id, user_id in enumerate(user_ids, start=first_id)])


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
    user_ids = missing_judges(store)
    print(f"\nJuges à ajouter : {len(user_ids)}" + (f" (users {', '.join(map(str, user_ids))})" if user_ids else ""))
    if not user_ids:
        return 0
    if not apply:
        print("Simulation : rien n'a été écrit. Relancez avec --apply pour écrire.")
        return 0
    if production:
        typed = input(f"Écriture en production : tapez l'identifiant du projet ({store.project_id}) pour confirmer : ")
        if typed.strip() != store.project_id:
            print("Confirmation incorrecte : rien n'a été écrit.", file=sys.stderr)
            return 1
    add_judges(store, user_ids)
    print("✅ Juges ajoutés.")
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
    if bool(emulator) != args.emulator:
        print("Émulateur : il faut à la fois --emulator et FIRESTORE_EMULATOR_HOST (chargez dev/dev.env).", file=sys.stderr)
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
    return _run(RestStore(project, lambda: token), args.apply, production=True)


if __name__ == "__main__":
    runtime_env.load_env_files()  # .env files as the server reads them (never at import: tests call main())
    sys.exit(main())
