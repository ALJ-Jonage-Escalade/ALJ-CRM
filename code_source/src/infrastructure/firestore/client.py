"""
Client REST Google Cloud Firestore (API v1) du serveur.

Fournit les opérations document (get / list / upsert / update partiel / delete)
et les écritures par lot (commit) utilisées par le référentiel des compétitions, ainsi que
ce que partage la réplication du cache SQLite (cloud_sync.rest_store) : projet, jeton,
conversion des valeurs et erreurs.

Authentification :
- Sur Cloud Run / GCP : jeton du compte de service (metadata server).
- Sur le poste de bureau : jeton OAuth2 du club (GoogleDriveClient), dont le
  consentement inclut déjà le scope Firestore `https://www.googleapis.com/auth/datastore`.
"""
import base64
import datetime
import math
from typing import Dict, Any, List, Optional

import requests

from infrastructure import runtime_env
from infrastructure.security.secret_store import SecretStore
from infrastructure.google.drive import GoogleAuthError, GoogleDriveClient

DEFAULT_PROJECT_ID = "smart-amplifier-510811-n6"
DATABASE_PATH = "projects/{pid}/databases/(default)/documents"

# Le nombre maximal d'écritures par requête :commit est limité à 500.
BATCH_WRITE_LIMIT = 450


class FirestoreError(RuntimeError):
    """Erreur d'échange avec l'API Firestore (statut HTTP non attendu)."""


class FirestoreConflictError(FirestoreError):
    """Écriture refusée : le document a été modifié depuis sa lecture
    (précondition `currentDocument.updateTime` non satisfaite)."""


# Clés techniques ajoutées aux documents lus (jamais réécrites dans Firestore).
META_KEYS = ("_doc_id", "_update_time")


def python_to_firestore_value(val: Any) -> Dict[str, Any]:
    """Convertit une valeur Python native en format de champ Firestore REST."""
    if val is None:
        return {"nullValue": None}
    if isinstance(val, bool):
        return {"booleanValue": val}
    if isinstance(val, int):
        return {"integerValue": str(val)}
    if isinstance(val, float):
        if math.isnan(val):
            return {"doubleValue": "NaN"}
        if math.isinf(val):
            return {"doubleValue": "Infinity" if val > 0 else "-Infinity"}
        return {"doubleValue": val}
    if isinstance(val, (bytes, bytearray, memoryview)):
        return {"bytesValue": base64.b64encode(bytes(val)).decode("ascii")}
    if isinstance(val, (datetime.date, datetime.datetime)):
        iso = val.isoformat()
        if isinstance(val, datetime.date) and not isinstance(val, datetime.datetime):
            iso = f"{iso}T00:00:00Z"
        elif not iso.endswith("Z"):
            iso = f"{iso}Z"
        return {"timestampValue": iso}
    if isinstance(val, list):
        return {"arrayValue": {"values": [python_to_firestore_value(x) for x in val]}}
    if isinstance(val, dict):
        return {"mapValue": {"fields": {k: python_to_firestore_value(v) for k, v in val.items()}}}
    return {"stringValue": str(val)}


def firestore_to_python_value(f_val: Dict[str, Any]) -> Any:
    """Convertit un champ Firestore REST en valeur Python native."""
    if not isinstance(f_val, dict):
        return None
    if "nullValue" in f_val:
        return None
    if "booleanValue" in f_val:
        return bool(f_val["booleanValue"])
    if "integerValue" in f_val:
        try:
            return int(f_val["integerValue"])
        except (ValueError, TypeError):
            return 0
    if "doubleValue" in f_val:
        try:
            return float(f_val["doubleValue"])
        except (ValueError, TypeError):
            return 0.0
    if "stringValue" in f_val:
        return f_val["stringValue"]
    if "timestampValue" in f_val:
        return f_val["timestampValue"]
    if "bytesValue" in f_val:
        return base64.b64decode(f_val["bytesValue"])
    if "arrayValue" in f_val:
        arr = f_val["arrayValue"].get("values", [])
        return [firestore_to_python_value(x) for x in arr]
    if "mapValue" in f_val:
        fields = f_val["mapValue"].get("fields", {})
        return {k: firestore_to_python_value(v) for k, v in fields.items()}
    return None


def dict_to_firestore_fields(d: Dict[str, Any]) -> Dict[str, Any]:
    """Convertit un dictionnaire Python en structure de champs Firestore."""
    return {k: python_to_firestore_value(v) for k, v in (d or {}).items()
            if k not in META_KEYS}


def _is_precondition_failure(resp) -> bool:
    """Vrai si Firestore a refusé l'écriture pour cause de précondition
    (document modifié entre-temps)."""
    if resp.status_code not in (400, 409, 412):
        return False
    text = resp.text or ""
    return "FAILED_PRECONDITION" in text or "ABORTED" in text or resp.status_code == 412


def firestore_fields_to_dict(fields: Dict[str, Any]) -> Dict[str, Any]:
    """Convertit une structure de champs Firestore en dictionnaire Python."""
    return {k: firestore_to_python_value(v) for k, v in (fields or {}).items()}


def document_to_dict(doc: Dict[str, Any]) -> Dict[str, Any]:  # Any: a Firestore REST document, then its values
    """A REST document as a flat dict of its fields, plus META_KEYS (`_doc_id`, `_update_time`)."""
    data = firestore_fields_to_dict(doc.get("fields", {}))
    data["_doc_id"] = doc.get("name", "").rsplit("/", 1)[-1]
    data["_update_time"] = doc.get("updateTime")
    return data


class FirestoreClient:
    """Passerelle REST vers la base Firestore du projet."""

    @classmethod
    def get_project_id(cls) -> str:
        # Priorité au projet FIREBASE explicite (la base Firestore peut vivre dans
        # un projet différent de celui du service Cloud Run), puis historique
        # GOOGLE_PROJECT_ID, puis le projet Firebase du club.
        return (
            runtime_env.project_id_override() or
            SecretStore.get_secret("FIREBASE_PROJECT_ID") or
            SecretStore.get_secret("GOOGLE_PROJECT_ID") or
            DEFAULT_PROJECT_ID
        )

    @classmethod
    def get_access_token(cls) -> str:
        """Access token: emulator in dev, metadata server on GCP/Cloud Run, the club's OAuth2 otherwise.
        Raises FirestoreError when Google gives none."""
        emulator_tok = runtime_env.emulator_token()
        if emulator_tok:
            return emulator_tok
        if runtime_env.is_cloud_run():
            try:
                url = ("http://metadata.google.internal/computeMetadata/v1/instance/"
                       "service-accounts/default/token")
                # The GCP metadata server only answers over http (link-local, never leaves the host)
                resp = requests.get(url, headers={"Metadata-Flavor": "Google"}, timeout=5)  # nosemgrep: python.lang.security.audit.insecure-transport.requests.request-with-http.request-with-http
                if resp.status_code == 200:
                    return resp.json().get("access_token", "")
            except requests.RequestException:
                pass
        try:
            return GoogleDriveClient.get_access_token()
        except GoogleAuthError as e:
            raise FirestoreError(f"Firestore inaccessible sans jeton Google : {e}") from e

    @classmethod
    def database_url(cls, project_id: Optional[str] = None) -> str:
        pid = project_id or cls.get_project_id()
        return f"{runtime_env.firestore_base_url()}/{DATABASE_PATH.format(pid=pid)}"

    @classmethod
    def _headers(cls, access_token: Optional[str] = None) -> Dict[str, str]:
        token = access_token or cls.get_access_token()
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    # ------------------------------------------------------------------
    # Lecture
    # ------------------------------------------------------------------
    @classmethod
    def get_document(cls, collection_name: str, doc_id: str,
                     project_id: Optional[str] = None,
                     access_token: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Lit un document ; renvoie un dict Python aplati (+ `_doc_id`) ou None."""
        url = f"{cls.database_url(project_id)}/{collection_name}/{doc_id}"
        try:
            resp = requests.get(url, headers=cls._headers(access_token), timeout=15)
        except requests.RequestException as e:
            raise FirestoreError(f"Firestore injoignable ({collection_name}/{doc_id}) : {e}")
        if resp.status_code == 200:
            return document_to_dict(resp.json())
        if resp.status_code == 404:
            return None
        raise FirestoreError(
            f"Lecture Firestore {collection_name}/{doc_id} : HTTP {resp.status_code} - {resp.text[:200]}"
        )

    @classmethod
    def list_documents(cls, collection_name: str,
                       project_id: Optional[str] = None,
                       access_token: Optional[str] = None) -> List[Dict[str, Any]]:
        """Liste tous les documents d'une collection (pagination incluse)."""
        url = f"{cls.database_url(project_id)}/{collection_name}"
        headers = cls._headers(access_token)
        results: List[Dict[str, Any]] = []
        page_token = None
        while True:
            params = {"pageSize": 300}
            if page_token:
                params["pageToken"] = page_token
            try:
                resp = requests.get(url, headers=headers, params=params, timeout=30)
            except requests.RequestException as e:
                raise FirestoreError(f"Firestore injoignable ({collection_name}) : {e}")
            if resp.status_code != 200:
                raise FirestoreError(
                    f"Liste Firestore {collection_name} : HTTP {resp.status_code} - {resp.text[:200]}"
                )
            payload = resp.json()
            results.extend(document_to_dict(doc) for doc in payload.get("documents", []))
            page_token = payload.get("nextPageToken")
            if not page_token:
                break
        return results

    @classmethod
    def list_latest(cls, collection_name: str, field: str, limit: int,
                    project_id: Optional[str] = None,
                    access_token: Optional[str] = None) -> List[Dict[str, Any]]:
        """The `limit` documents with the highest `field` value, highest first (Firestore's automatic
        single-field index); documents without that field are left out."""
        return cls._run_query(collection_name, {
            "orderBy": [{"field": {"fieldPath": field}, "direction": "DESCENDING"}],
            "limit": limit,
        }, project_id, access_token)

    @classmethod
    def list_containing(cls, collection_name: str, field: str, value: Any,
                        project_id: Optional[str] = None,
                        access_token: Optional[str] = None) -> List[Dict[str, Any]]:  # Any: a field value, then documents
        """Every document whose array `field` contains `value` (automatic single-field index: no order, sort them)."""
        return cls._run_query(collection_name, {"where": {"fieldFilter": {
            "field": {"fieldPath": field}, "op": "ARRAY_CONTAINS", "value": python_to_firestore_value(value),
        }}}, project_id, access_token)

    @classmethod
    def list_equal(cls, collection_name: str, field: str, value: Any,
                   project_id: Optional[str] = None,
                   access_token: Optional[str] = None) -> List[Dict[str, Any]]:  # Any: a field value, then documents
        """Every document whose `field` equals `value` (automatic single-field index: no order, sort them)."""
        return cls._run_query(collection_name, {"where": {"fieldFilter": {
            "field": {"fieldPath": field}, "op": "EQUAL", "value": python_to_firestore_value(value),
        }}}, project_id, access_token)

    @classmethod
    def _run_query(cls, collection_name: str, query: Dict[str, Any], project_id: Optional[str],
                   access_token: Optional[str]) -> List[Dict[str, Any]]:  # Any: a structured query, then documents
        url = f"{cls.database_url(project_id)}:runQuery"
        body: Dict[str, Any] = {"structuredQuery": {"from": [{"collectionId": collection_name}], **query}}
        try:
            resp = requests.post(url, headers=cls._headers(access_token), json=body, timeout=30)
        except requests.RequestException as e:
            raise FirestoreError(f"Firestore injoignable ({collection_name}) : {e}")
        if resp.status_code != 200:
            raise FirestoreError(
                f"Requête Firestore {collection_name} : HTTP {resp.status_code} - {resp.text[:200]}"
            )
        return [document_to_dict(row["document"]) for row in resp.json() if row.get("document")]

    # ------------------------------------------------------------------
    # Écriture
    # ------------------------------------------------------------------
    @classmethod
    def upsert_document(cls, collection_name: str, doc_id: str, data: Dict[str, Any],
                        project_id: Optional[str] = None,
                        access_token: Optional[str] = None) -> bool:
        """Crée ou remplace intégralement un document (PATCH sans masque = upsert)."""
        url = f"{cls.database_url(project_id)}/{collection_name}/{doc_id}"
        payload = {"fields": dict_to_firestore_fields(data)}
        try:
            resp = requests.patch(url, headers=cls._headers(access_token), json=payload, timeout=30)
        except requests.RequestException as e:
            raise FirestoreError(f"Firestore injoignable ({collection_name}/{doc_id}) : {e}")
        if resp.status_code in (200, 201):
            return True
        raise FirestoreError(
            f"Écriture Firestore {collection_name}/{doc_id} : HTTP {resp.status_code} - {resp.text[:200]}"
        )

    @classmethod
    def create_document(cls, collection_name: str, doc_id: str, data: Dict[str, Any],
                        project_id: Optional[str] = None,
                        access_token: Optional[str] = None) -> bool:
        """Creates the document unless it exists; False when it already exists (never overwritten).

        Firestore refuses to create an existing id (ALREADY_EXISTS): several instances
        starting together create it only once."""
        url = f"{cls.database_url(project_id)}/{collection_name}"
        payload = {"fields": dict_to_firestore_fields(data)}
        try:
            resp = requests.post(url, headers=cls._headers(access_token), params={"documentId": doc_id},
                                 json=payload, timeout=30)
        except requests.RequestException as e:
            raise FirestoreError(f"Firestore injoignable ({collection_name}/{doc_id}) : {e}")
        if resp.status_code in (200, 201):
            return True
        if resp.status_code == 409:
            return False
        raise FirestoreError(
            f"Création Firestore {collection_name}/{doc_id} : HTTP {resp.status_code} - {resp.text[:200]}"
        )

    @classmethod
    def update_fields(cls, collection_name: str, doc_id: str, patch: Dict[str, Any],
                      project_id: Optional[str] = None,
                      access_token: Optional[str] = None,
                      expected_update_time: Optional[str] = None) -> bool:
        """Mise à jour partielle (updateMask) : seuls les champs fournis sont modifiés.

        Si le document n'existe pas, il est créé avec les champs fournis.

        `expected_update_time` (valeur `_update_time` du document lu) active le
        verrouillage optimiste : si le document a été modifié depuis la lecture,
        Firestore refuse l'écriture et `FirestoreConflictError` est levée."""
        patch = {k: v for k, v in (patch or {}).items() if k not in META_KEYS}
        if not patch:
            return False
        field_paths = list(patch.keys())
        fields = dict_to_firestore_fields(patch)
        try:
            if expected_update_time:
                # Precondition in the body of a :commit (same form as cloud_database uses):
                # the `currentDocument.updateTime` URL parameter is ignored by the
                # Firestore emulator, which then rejects every write.
                pid = project_id or cls.get_project_id()
                name = f"{DATABASE_PATH.format(pid=pid)}/{collection_name}/{doc_id}"
                body: Dict[str, Any] = {"writes": [{
                    "update": {"name": name, "fields": fields},
                    "updateMask": {"fieldPaths": field_paths},
                    "currentDocument": {"updateTime": expected_update_time},
                }]}
                resp = requests.post(f"{cls.database_url(pid)}:commit",
                                     headers=cls._headers(access_token), json=body, timeout=30)
            else:
                url = f"{cls.database_url(project_id)}/{collection_name}/{doc_id}"
                params = [("updateMask.fieldPaths", p) for p in field_paths]
                resp = requests.patch(url, headers=cls._headers(access_token),
                                      params=params, json={"fields": fields}, timeout=30)
        except requests.RequestException as e:
            raise FirestoreError(f"Firestore injoignable ({collection_name}/{doc_id}) : {e}")
        if resp.status_code in (200, 201):
            return True
        if expected_update_time and _is_precondition_failure(resp):
            raise FirestoreConflictError(
                f"Document {collection_name}/{doc_id} modifié entre-temps (conflit d'écriture)"
            )
        raise FirestoreError(
            f"Mise à jour Firestore {collection_name}/{doc_id} : HTTP {resp.status_code} - {resp.text[:200]}"
        )

    @classmethod
    def delete_document(cls, collection_name: str, doc_id: str,
                        project_id: Optional[str] = None,
                        access_token: Optional[str] = None) -> bool:
        url = f"{cls.database_url(project_id)}/{collection_name}/{doc_id}"
        try:
            resp = requests.delete(url, headers=cls._headers(access_token), timeout=15)
        except requests.RequestException as e:
            raise FirestoreError(f"Firestore injoignable ({collection_name}/{doc_id}) : {e}")
        if resp.status_code in (200, 204):
            return True
        if resp.status_code == 404:
            return False
        raise FirestoreError(
            f"Suppression Firestore {collection_name}/{doc_id} : HTTP {resp.status_code} - {resp.text[:200]}"
        )

    @classmethod
    def batch_upsert(cls, writes: List[Dict[str, Any]],
                     project_id: Optional[str] = None,
                     access_token: Optional[str] = None) -> Dict[str, Any]:
        """Exécute des écritures par lot via :commit.

        `writes` : liste de {"path": "col/docid", "data": {...}, "update_fields": [..]?}.
        Retourne un rapport {written, errors_count, errors}.
        """
        pid = project_id or cls.get_project_id()
        url = f"{runtime_env.firestore_base_url()}/{DATABASE_PATH.format(pid=pid)}:commit"
        headers = cls._headers(access_token)
        written = 0
        errors_count = 0
        errors: List[str] = []
        for chunk_start in range(0, len(writes), BATCH_WRITE_LIMIT):
            chunk = writes[chunk_start:chunk_start + BATCH_WRITE_LIMIT]
            body = []
            for w in chunk:
                op: Dict[str, Any] = {"update": {
                    "name": f"{DATABASE_PATH.format(pid=pid)}/{w['path']}",
                    "fields": dict_to_firestore_fields(w.get("data") or {}),
                }}
                if w.get("update_fields"):
                    op["updateMask"] = {"fieldPaths": list(w["update_fields"])}
                body.append(op)
            try:
                resp = requests.post(url, headers=headers, json={"writes": body}, timeout=60)
            except requests.RequestException as e:
                errors_count += len(chunk)
                errors.append(f"Firestore injoignable (commit) : {e}")
                continue
            if resp.status_code in (200, 201):
                written += len(chunk)
            else:
                errors_count += len(chunk)
                errors.append(f"commit HTTP {resp.status_code} - {resp.text[:200]}")
        return {"written": written, "errors_count": errors_count, "errors": errors}
