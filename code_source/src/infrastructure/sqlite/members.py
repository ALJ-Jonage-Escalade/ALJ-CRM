"""Members (schema v2: users / orders / purchases / purchase_options): reads, imports, edits."""

from __future__ import annotations

import datetime
import logging
import sqlite3
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set

from domain.errors import InvalidRequest, NotFound
from domain.members.emergency_contacts import EmergencyContact, clean_contacts, keep_stored_values
from domain.members.sex import parse_sex
from domain.members.view import is_cancelled
from domain.utils import normalize_name
from infrastructure.sqlite import member_schema
from infrastructure.sqlite.connection import SqliteDatabase

logger = logging.getLogger("alj")

HIGHER_PRIORITY_REGISTRATION = ("Une inscription plus prioritaire existe déjà pour cet adhérent "
                                "cette saison (statut/montant supérieurs).")
DUPLICATE_MEMBER = "Un autre adhérent avec les mêmes nom, prénom et date de naissance existe déjà."
UNKNOWN_MEMBER = "Adhérent ou adhésion introuvable : la liste a peut-être changé, rechargez la page."

EXTRA_COLUMNS = {
    "is_modified": "TEXT DEFAULT 'Non'",
    "commentaires_correctif": "TEXT DEFAULT ''",
    "badge_rouge": "TEXT DEFAULT 'Non'",
    "autonomie_bloc": "TEXT DEFAULT 'Non'",
    "raw_passports": "TEXT DEFAULT ''",
    "raw_diplomas": "TEXT DEFAULT ''",
    "parental_auth_autonomous": "TEXT DEFAULT 'Non'",
    "parental_auth_family": "TEXT DEFAULT 'Non'",
}


# Optional fields of a manual addition: field -> (record column, default when empty); absent fields are not written
MANUAL_OPTIONAL_TEXT_FIELDS = {
    "email_secondary": ("champ_Deuxième adresse mail pour la réception des informations du club", ""),
    "licence_ffme": ("champ_Numéro de Licence FFME (6 chiffres)", ""),
    "badge_rouge": ("badge_rouge", "Non"),
    "autonomie_bloc": ("autonomie_bloc", "Non"),
    "photo_auth": ("photo_auth", "Oui"),
}


def _text(fields: Mapping[str, Any], *keys: str, default: str = "") -> str:
    """The first non-empty value among `keys`, as stripped text (`default` when all are empty)."""
    value = next((fields.get(key) for key in keys if fields.get(key)), None)
    return str(value or default).strip()


def _manual_member_record(fields: Mapping[str, Any], order_ref: str, order_date: str) -> Dict[str, Any]:
    """The record of a manual addition, shaped like a HelloAsso export row (keys of member_schema.write_members)."""
    payer_email = _text(fields, "email_primary")
    rec: Dict[str, Any] = {
        "order_ref": order_ref,
        "order_date": order_date,
        "status": _text(fields, "status", default="Validé"),
        "tarif_name": _text(fields, "tarif_name"),
        "amount": float(fields.get("amount") or 0.0),
        "user_lastName": _text(fields, "last_name"),
        "user_firstName": _text(fields, "first_name"),
        member_schema.DOB_COLUMN: _text(fields, "birth_date"),
        "champ_Sexe": _text(fields, "sex"),
        "champ_Téléphone ": _text(fields, "phone"),
        "champ_Adresse mail pour la réception des informations du club": payer_email,
        "champ_Adresse : numéro et nom de rue": _text(fields, "address"),
        "champ_Code postal": _text(fields, "zip_code"),
        "champ_Ville": _text(fields, "city"),
        "champ_Pays": _text(fields, "country", default="France"),
        "champ_Nationalité": _text(fields, "nationality"),
        "payer_lastName": _text(fields, "payer_lastName", "payer_last_name", "last_name"),
        "payer_firstName": _text(fields, "payer_firstName", "payer_first_name", "first_name"),
        "payer_email": _text(fields, "payer_email", default=payer_email),
        "is_modified": "Non",
    }
    for field, (column, default) in MANUAL_OPTIONAL_TEXT_FIELDS.items():
        if field in fields:
            rec[column] = _text(fields, field, default=default)
    if "emergency_contacts" in fields:
        rec["emergency_contacts"] = fields["emergency_contacts"] or []
    comment = fields.get("commentaires_correctif") if "commentaires_correctif" in fields else fields.get("commentaire")
    if comment is not None:
        rec["commentaires_correctif"] = str(comment).strip()
    return rec


# A row of a member read: column -> value. Any: SQLite values (text, number or None) of many columns
MemberRow = Dict[str, Any]
# A flat member record to write (HelloAsso export keys, or the fields of a manual addition). Any: as above
MemberRecord = Mapping[str, Any]


def replace_emergency_contacts(cur: sqlite3.Cursor, user_id: int, contacts: Iterable[Mapping[str, object]], now_iso: str) -> None:
    """Makes the member's contacts exactly `contacts`, in that order: rows are reused by position, and those that do
    not change are not rewritten, so the sync only sends what changed. A contact sent as the form shows it keeps its stored values."""
    rows = cur.execute("SELECT id, name, phone, position FROM emergency_contacts WHERE user_id = ? ORDER BY position, id", (user_id,)).fetchall()
    wanted = keep_stored_values(clean_contacts(contacts), [EmergencyContact(row[1] or "", row[2] or "") for row in rows])
    for position, contact in enumerate(wanted):
        if position >= len(rows):
            cur.execute("INSERT INTO emergency_contacts (user_id, name, phone, position, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (user_id, contact.name, contact.phone, position, now_iso, now_iso))
        elif tuple(rows[position])[1:] != (contact.name, contact.phone, position):
            cur.execute("UPDATE emergency_contacts SET name = ?, phone = ?, position = ?, updated_at = ? WHERE id = ?",
                        (contact.name, contact.phone, position, now_iso, rows[position][0]))
    for surplus in rows[len(wanted):]:
        cur.execute("DELETE FROM emergency_contacts WHERE id = ?", (surplus[0],))


class MemberRepository:
    @classmethod
    def list_flat_member_rows(cls, season: Optional[str]) -> List[MemberRow]:
        """Purchases of `season` (None: every season) from the flat member view, newest members first. Callers that
        need an order of their own sort the rows themselves (the FFME export, the attendance sheets)."""
        with SqliteDatabase.connect() as conn:
            if season is None:
                rows = conn.execute('SELECT * FROM v_member_flat ORDER BY "user_id" DESC').fetchall()
            else:
                rows = conn.execute('SELECT * FROM v_member_flat WHERE season_name = ? ORDER BY "user_id" DESC',
                                    (season,)).fetchall()
        return [dict(row) for row in rows]


    # One row per purchase (users ⨝ orders ⨝ purchases ⨝ seasons), the fields of the web member pages
    _MEMBER_ROWS_SELECT = """
        SELECT u.id AS user_id, p.id AS purchase_id, p.helloasso_item_id,
               u.last_name, u.first_name, u.birth_date, u.sex,
               u.address, u.zip_code, u.city, u.country, u.nationality, u.phone, u.email_primary, u.email_secondary,
               u.licence_ffme, u.ffme_category, u.health_commitment, u.photo_auth, u.badge_rouge, u.autonomie_bloc,
               u.raw_passports, u.raw_diplomas,
               o.payer_first_name, o.payer_last_name, o.payer_email, o.order_ref, o.order_date,
               p.tarif_name, p.amount, p.status, p.document_sante, p.email_sent_date,
               p.commentaires_correctif,
               s.name AS season_name
    """
    _MEMBER_ROWS_FROM = """
        FROM purchases p
        JOIN users u ON u.id = p.user_id
        JOIN orders o ON o.id = p.order_id
        JOIN seasons s ON s.id = o.season_id
    """

    @classmethod
    def _query_member_rows(cls, where: str, params: tuple) -> List[MemberRow]:
        with SqliteDatabase.connect() as conn:
            rows = [dict(r) for r in conn.execute(f"{cls._MEMBER_ROWS_SELECT} {cls._MEMBER_ROWS_FROM} WHERE {where}", params).fetchall()]
            contacts_by_user: Dict[int, List[Dict[str, str]]] = {}
            for contact in conn.execute(
                    f"SELECT user_id, name, phone FROM emergency_contacts WHERE user_id IN (SELECT p.user_id {cls._MEMBER_ROWS_FROM} WHERE {where}) "  # noqa: S608 - fragments SQL littéraux du code, valeurs en paramètres
                    "ORDER BY user_id, position, id", params).fetchall():
                contacts_by_user.setdefault(contact["user_id"], []).append({"name": contact["name"] or "", "phone": contact["phone"] or ""})
        for row in rows:
            row["emergency_contacts"] = contacts_by_user.get(row["user_id"], [])
        return rows

    @classmethod
    def list_member_rows(cls, season_name: str) -> List[MemberRow]:
        """One row per purchase of the season (users ⨝ orders ⨝ purchases), with the fields of
        the web member pages. Unlike the flat member view, carries `purchase_id` (needed by
        /api/members/update) and skips the insurance-option subqueries."""
        return cls._query_member_rows("s.name = ?", (season_name,))

    @classmethod
    def list_member_rows_of_users(cls, user_ids: Iterable[int]) -> List[MemberRow]:
        """Rows of list_member_rows for these users only, every season."""
        ids = tuple(user_ids)
        if not ids:
            return []
        return cls._query_member_rows(f"u.id IN ({', '.join('?' * len(ids))})", ids)

    @classmethod
    def upsert_members(cls, members: List[MemberRecord], season_name: str) -> int:
        """Insère ou met à jour un lot d'adhérents dans le schéma v2 (users / orders / purchases / purchase_options).
        Returns the number of purchases written; a database failure is rolled back and raised."""
        with SqliteDatabase.transaction() as conn:
            stats = member_schema.write_members(conn.cursor(), members, season_name)
        inserted_count = stats["purchases"]
        logger.info(f"[SQLITE] Synchro reussie : {inserted_count} adhesions enregistrees/mises a jour "
                    f"pour la saison {season_name}.")
        return inserted_count


    @classmethod
    def add_manual_member(cls, fields: dict, season_name: str) -> str:
        """
        Ajoute manuellement un adhérent dans le schéma v2 (users + orders + purchases),
        en synthétisant une commande « MANUEL-... » équivalente à une inscription HelloAsso.
        Champs attendus : last_name, first_name, birth_date ('JJ/MM/AAAA' ou ISO), sex,
        phone, email_primary, address, zip_code, city, country, nationality, tarif_name, status, amount.
        Returns the order reference. InvalidRequest when a registration with a higher priority already exists;
        a database error is rolled back and raised.
        """
        with SqliteDatabase.transaction() as conn:
            now = datetime.datetime.now()
            order_ref = f"MANUEL-{now.strftime('%Y%m%d-%H%M%S')}"
            rec = _manual_member_record(fields, order_ref, now.strftime("%Y-%m-%d"))

            cursor = conn.cursor()
            stats = member_schema.write_members(cursor, [rec], season_name)
            if not stats.get("purchases"):
                raise InvalidRequest(HIGHER_PRIORITY_REGISTRATION)
        # Personal data (names) never goes to the logs: the order reference identifies the purchase
        logger.info(f"[SQLITE] Manual member added ({order_ref}, season {season_name}).")
        return order_ref

    @classmethod
    def count_members(cls) -> int:
        """Number of members (users) in the cache, every season."""
        with SqliteDatabase.connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM users").fetchone()
        return row[0] if row else 0

    @classmethod
    def list_contact_emails(cls) -> set[str]:
        """Every member and payer address in the database (lower-cased)."""
        emails: set[str] = set()
        with SqliteDatabase.connect() as conn:
            for sql in ("SELECT email_primary, email_secondary FROM users", "SELECT payer_email FROM orders"):
                for row in conn.execute(sql).fetchall():
                    emails.update(str(v).strip().lower() for v in tuple(row) if v)
        emails.discard("")
        return emails

    @classmethod
    def get_users_by_ids(cls, ids: List[int]) -> Dict[int, dict]:
        """Contact details of the given users, keyed by id (unknown ids are omitted)."""
        ids = list(dict.fromkeys(ids or []))
        if not ids:
            return {}
        placeholders = ",".join("?" * len(ids))
        with SqliteDatabase.connect() as conn:
            rows = conn.execute(
                "SELECT id, first_name, last_name, email_primary, email_secondary, phone, licence_ffme "  # noqa: S608 - uniquement des marqueurs ?
                f"FROM users WHERE id IN ({placeholders})",
                ids,
            ).fetchall()
        return {row["id"]: dict(row) for row in rows}

    @classmethod
    def members_of_season(cls, season_name: str) -> Set[int]:
        """Ids of the people with a membership of the season that was not cancelled."""
        with SqliteDatabase.connect() as conn:
            rows = conn.execute("""
                SELECT p.user_id, p.status FROM purchases p
                JOIN orders o ON o.id = p.order_id JOIN seasons s ON s.id = o.season_id
                WHERE s.name = ? AND p.user_id IS NOT NULL
            """, (season_name,)).fetchall()
            return {r["user_id"] for r in rows if not is_cancelled(r["status"])}

    @classmethod
    def update_email_sent_date(cls, order_ref: str, last_name: str, first_name: str, date_str: str, purchase_id: Optional[int] = None) -> bool:
        """Met à jour la date d'envoi d'e-mail sur les achats v2 de la commande.
        False when no purchase matches; a database failure is rolled back and raised."""
        with SqliteDatabase.transaction() as conn:
            cursor = conn.cursor()
            if purchase_id:
                cursor.execute("""
                    UPDATE purchases
                    SET email_sent_date = ?
                    WHERE id = ?
                """, (date_str, int(purchase_id)))
                if cursor.rowcount > 0:
                    return True

            cursor.execute("""
                UPDATE purchases
                SET email_sent_date = ?
                WHERE order_id IN (SELECT id FROM orders WHERE order_ref = ?)
                  AND user_id IN (
                      SELECT id FROM users
                      WHERE UPPER(TRIM(last_name)) = ? AND LOWER(TRIM(first_name)) = ?
                  )
            """, (date_str, str(order_ref or "").strip(),
                  str(last_name or "").strip().upper(), str(first_name or "").strip().lower()))
            rows_affected = cursor.rowcount
            if rows_affected == 0 and order_ref:
                cursor.execute("""
                    UPDATE purchases
                    SET email_sent_date = ?
                    WHERE order_id IN (SELECT id FROM orders WHERE order_ref = ?)
                """, (date_str, str(order_ref).strip()))
                rows_affected = cursor.rowcount
        if rows_affected > 0:
            return True
        logger.info(f"[SQLITE] Aucun achat trouve pour la commande {order_ref} (achat #{purchase_id})")
        return False

    @classmethod
    def latest_season_of(cls, user_id: Optional[int] = None, purchase_id: Optional[int] = None,
                         order_ref: Optional[str] = None) -> Optional[str]:
        """The season of the member's most recent membership (member found as by update_member_fields), None when unknown."""
        with SqliteDatabase.connect() as conn:
            cursor = conn.cursor()
            resolved_uid = _resolve_user_id(cursor, user_id, purchase_id, order_ref)
            if resolved_uid is None:
                return None
            row = cursor.execute("SELECT MAX(s.name) FROM purchases p JOIN orders o ON o.id = p.order_id"
                                 " JOIN seasons s ON s.id = o.season_id WHERE p.user_id = ?", (int(resolved_uid),)).fetchone()
        return row[0] if row and row[0] else None

    @classmethod
    def update_member_fields(
        cls,
        user_id: Optional[int] = None,
        fields: Optional[dict] = None,
        purchase_id: Optional[int] = None,
        order_ref: Optional[str] = None
    ) -> None:
        """
        Met à jour de manière ciblée les informations d'un adhérent :
        - Table users : badge_rouge, autonomie_bloc, email_primary, email_secondary, phone, sex…
        - Table purchases : tarif_name.
        InvalidRequest when nothing is given or when the change would duplicate another member; NotFound when the
        member or the membership to change does not exist (nothing is written); any other database error is rolled
        back and raised.
        """
        if not fields:
            raise InvalidRequest("Aucun champ à mettre à jour.")

        try:
            with SqliteDatabase.transaction() as conn:
                cursor = conn.cursor()
                now_iso = datetime.datetime.now().isoformat(timespec="seconds")

                resolved_uid = _resolve_user_id(cursor, user_id, purchase_id, order_ref)
                if resolved_uid is None or not cursor.execute("SELECT 1 FROM users WHERE id = ?", (int(resolved_uid),)).fetchone():
                    raise NotFound(UNKNOWN_MEMBER)

                user_updates = _user_column_updates(fields)
                if user_updates:
                    sets = [f'"{col}" = ?' for col in user_updates.keys()]
                    sets.append('updated_at = ?')
                    params = list(user_updates.values()) + [now_iso, int(resolved_uid)]
                    cursor.execute(f'UPDATE users SET {", ".join(sets)} WHERE id = ?', params)  # noqa: S608 - columns from _user_column_updates' fixed lists

                if fields.get("emergency_contacts") is not None:
                    replace_emergency_contacts(cursor, int(resolved_uid), fields["emergency_contacts"], now_iso)

                purchase_updates = _purchase_column_updates(fields)
                if purchase_updates and not _update_purchases(cursor, purchase_updates, purchase_id, order_ref, int(resolved_uid), now_iso):
                    raise NotFound(UNKNOWN_MEMBER)
                if "status" in purchase_updates:  # the order carries the status too
                    status_params = (purchase_updates["status"], purchase_updates["status_normalized"], now_iso)
                    if order_ref:
                        cursor.execute("""
                            UPDATE orders
                            SET status = ?, status_normalized = ?, updated_at = ?
                            WHERE order_ref = ?
                        """, (*status_params, str(order_ref).strip()))
                    elif purchase_id:
                        cursor.execute("""
                            UPDATE orders
                            SET status = ?, status_normalized = ?, updated_at = ?
                            WHERE id = (SELECT order_id FROM purchases WHERE id = ?)
                        """, (*status_params, int(purchase_id)))
        except sqlite3.IntegrityError:
            raise InvalidRequest(DUPLICATE_MEMBER) from None


# Member fields written as trimmed text, and the yes/no fields with their default
_USER_TEXT_FIELDS = (
    "email_primary", "email_secondary", "phone", "licence_ffme", "address", "zip_code", "city", "country", "nationality",
    "ffme_category",
)
_USER_YES_NO_DEFAULTS = {"badge_rouge": "Non", "autonomie_bloc": "Non", "photo_auth": "Oui"}


def _resolve_user_id(cursor: sqlite3.Cursor, user_id: Optional[int], purchase_id: Optional[int],
                     order_ref: Optional[str]) -> Optional[int]:
    """The member: user_id, else the one of the purchase, else of the order."""
    if user_id is not None:
        return user_id
    if purchase_id:
        row = cursor.execute("SELECT user_id FROM purchases WHERE id = ?", (int(purchase_id),)).fetchone()
        if row:
            return int(row[0])
    if order_ref:
        row = cursor.execute("SELECT p.user_id FROM purchases p JOIN orders o ON o.id = p.order_id WHERE o.order_ref = ? LIMIT 1",
                             (str(order_ref).strip(),)).fetchone()
        if row:
            return int(row[0])
    return None


def _user_column_updates(fields: Dict[str, object]) -> Dict[str, Optional[str]]:
    """users columns to write for the fields sent (an empty name is left unchanged)."""
    updates: Dict[str, Optional[str]] = {}
    last_name = str(fields.get("last_name") or "").strip().upper()
    if last_name:
        updates["last_name"] = last_name
        updates["last_name_key"] = normalize_name(last_name).upper()
    first_name = str(fields.get("first_name") or "").strip()
    if first_name:
        updates["first_name"] = first_name
        updates["first_name_key"] = normalize_name(first_name).lower()
    if "birth_date" in fields:
        raw_birth_date = str(fields["birth_date"] or "").strip()
        updates["birth_date"] = member_schema.legacy_date_to_iso(raw_birth_date) if raw_birth_date else ""
        updates["birth_date_raw"] = raw_birth_date
    for column, default in _USER_YES_NO_DEFAULTS.items():
        if column in fields:
            updates[column] = str(fields[column] or default).strip()
    for column in _USER_TEXT_FIELDS:
        if column in fields:
            updates[column] = str(fields[column] or "").strip()
    if "sex" in fields:
        sex = parse_sex(fields["sex"])
        updates["sex"] = sex.value if sex else None
    return updates


def _normalized_status(status: str) -> str:
    lowered = status.lower()
    if lowered in ("processed", "validated", "validé", "valide"):
        return "Validé"
    if lowered in ("annulé", "annule", "canceled", "cancelled"):
        return "Annulé"
    return status.title()


def _purchase_column_updates(fields: Dict[str, object]) -> Dict[str, object]:
    """purchases columns to write for the fields sent (an empty tariff or status is left unchanged)."""
    updates: Dict[str, object] = {}
    tariff = str(fields.get("tarif_name") or "").strip()
    if tariff:
        updates["tarif_name"] = tariff
    if fields.get("amount") is not None:
        updates["amount"] = float(fields["amount"])  # type: ignore[arg-type]  # validated by MemberFields (a number)
    status = str(fields.get("status") or "").strip()
    if status:
        updates["status"] = status
        updates["status_normalized"] = _normalized_status(status)
    comment = next((fields[key] for key in ("commentaires_correctif", "commentaire", "comment") if key in fields), None)
    if comment is not None:
        updates["commentaires_correctif"] = str(comment or "").strip()
    return updates


def _update_purchases(cursor: sqlite3.Cursor, updates: Dict[str, object], purchase_id: Optional[int],
                      order_ref: Optional[str], user_id: int, now_iso: str) -> int:
    """Writes `updates` on the edited purchase: by id, else the member's purchase of the order, else all the member's
    purchases. Marks it as edited by hand (is_modified). Returns the number of purchases written."""
    sets = ", ".join(f'"{column}" = ?' for column in updates) + ", updated_at = ?, is_modified = 'Oui'"
    values = [*updates.values(), now_iso]
    if purchase_id:
        cursor.execute(f"UPDATE purchases SET {sets} WHERE id = ?", (*values, int(purchase_id)))  # noqa: S608 - columns from _purchase_column_updates
    elif order_ref:
        cursor.execute(f"UPDATE purchases SET {sets} WHERE user_id = ? AND order_id IN "  # noqa: S608 - as above
                       "(SELECT id FROM orders WHERE order_ref = ?)", (*values, int(user_id), str(order_ref).strip()))
    else:
        cursor.execute(f"UPDATE purchases SET {sets} WHERE user_id = ?", (*values, int(user_id)))  # noqa: S608 - as above
    return cursor.rowcount
