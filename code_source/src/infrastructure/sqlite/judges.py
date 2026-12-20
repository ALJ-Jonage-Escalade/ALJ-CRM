"""Competition judges in the SQLite cache (table judges, plans/judges.md)."""

from __future__ import annotations

import datetime
import json
import sqlite3
from typing import Iterable, List, Literal, Optional, Set, Tuple, TypedDict

from domain.errors import Conflict
from domain.judges.qualifications import ParentQualification, Qualification, with_judge_diplomas
from infrastructure.sqlite.connection import SqliteDatabase


JudgeType = Literal["MEMBER", "PARENT"]
ChildStatus = Literal["linked", "dismissed"]


class JudgeRow(TypedDict):
    """MEMBER: everything but the id comes from the member. PARENT: their own details, the child's address and season."""
    id: int
    type: JudgeType
    user_id: int  # the judge, or the parent's child
    child_last_name: str  # "" for a member
    child_first_name: str
    last_name: str
    first_name: str
    email: str
    phone: str
    licence_ffme: str
    address: str
    zip_code: str
    city: str
    raw_diplomas: str  # "" for a parent
    qualifications: str  # JSON list of ParentQualification, "[]" for a member
    last_season: str  # latest season the member (or the child) had a membership in (their record), "" without any


class JudgeLink(TypedDict):
    type: JudgeType
    user_id: int  # as JudgeRow


class ChildRow(TypedDict):
    """A child linked to a judge."""
    judge_id: int
    user_id: int
    last_name: str
    first_name: str
    last_season: str  # as JudgeRow
    is_reference: bool  # the child of a parent judge who gives the address (judges.user_id)


class RelativeRow(TypedDict):
    """An emergency contact or a payer of a member."""
    user_id: int  # the member
    last_name: str
    first_name: str
    last_season: str  # as JudgeRow
    relative_name: str
    relative_phone: str  # "" for a payer
    relative_email: str  # "" for an emergency contact


class ParentDetails(TypedDict):
    """What is typed for a parent judge."""
    last_name: str
    first_name: str
    email: str
    phone: str
    licence_ffme: str
    qualifications: List[ParentQualification]


# Latest season the member `u` had a membership in, "" without any
_LAST_SEASON = """COALESCE((SELECT MAX(s.name) FROM purchases p JOIN orders o ON o.id = p.order_id
                            JOIN seasons s ON s.id = o.season_id WHERE p.user_id = u.id), '')"""


def insert_member_judges(conn: sqlite3.Connection, user_ids: List[int]) -> int:
    """Adds these members to the judges, in the caller's transaction; those already listed are left alone. Returns the
    number added."""
    now = datetime.datetime.now().isoformat(timespec="seconds")
    return sum(conn.execute("INSERT OR IGNORE INTO judges (type, user_id, created_at, updated_at) VALUES ('MEMBER', ?, ?, ?)",
                            (user_id, now, now)).rowcount for user_id in user_ids)


def _set_child(conn: sqlite3.Connection, judge_id: int, user_id: int, status: ChildStatus) -> None:
    now = datetime.datetime.now().isoformat(timespec="seconds")
    conn.execute("""INSERT INTO judge_children (judge_id, user_id, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT (judge_id, user_id) DO UPDATE SET status = excluded.status, updated_at = excluded.updated_at""",
                 (judge_id, user_id, status, now, now))


def _parent_columns(details: ParentDetails) -> tuple[str, ...]:
    return (details["last_name"], details["first_name"], details["email"], details["phone"], details["licence_ffme"],
            json.dumps(details["qualifications"]))


class JudgeRepository:
    @classmethod
    def list_judges(cls) -> List[JudgeRow]:
        with SqliteDatabase.connect() as conn:
            rows = conn.execute(f"""
                SELECT j.id, j.type, j.user_id, j.qualifications,
                       IIF(j.type = 'PARENT', u.last_name, '') AS child_last_name,
                       IIF(j.type = 'PARENT', u.first_name, '') AS child_first_name,
                       IIF(j.type = 'PARENT', j.last_name, u.last_name) AS last_name,
                       IIF(j.type = 'PARENT', j.first_name, u.first_name) AS first_name,
                       IIF(j.type = 'PARENT', j.email,
                           COALESCE(NULLIF(TRIM(u.email_primary), ''), TRIM(u.email_secondary), '')) AS email,
                       IIF(j.type = 'PARENT', j.phone, COALESCE(u.phone, '')) AS phone,
                       IIF(j.type = 'PARENT', j.licence_ffme, COALESCE(u.licence_ffme, '')) AS licence_ffme,
                       IIF(j.type = 'PARENT', '', COALESCE(u.raw_diplomas, '')) AS raw_diplomas,
                       COALESCE(u.address, '') AS address, COALESCE(u.zip_code, '') AS zip_code, COALESCE(u.city, '') AS city,
                       {_LAST_SEASON} AS last_season
                FROM judges j JOIN users u ON u.id = j.user_id
            """).fetchall()  # noqa: S608 - a constant of this module
            return [JudgeRow(**dict(row)) for row in rows]  # type: ignore[typeddict-item]  # the SELECT names the fields

    @classmethod
    def list_children(cls) -> List[ChildRow]:
        """The linked children of every judge, each child once, by name."""
        with SqliteDatabase.connect() as conn:
            rows = conn.execute(f"""
                SELECT j.id AS judge_id, u.id AS user_id, u.last_name, u.first_name, {_LAST_SEASON} AS last_season,
                       MAX(c.is_reference) AS is_reference
                FROM (SELECT id AS judge_id, user_id, 1 AS is_reference FROM judges WHERE type = 'PARENT'
                      UNION ALL SELECT judge_id, user_id, 0 FROM judge_children WHERE status = 'linked') c
                JOIN judges j ON j.id = c.judge_id JOIN users u ON u.id = c.user_id
                GROUP BY j.id, u.id
                ORDER BY u.last_name, u.first_name, u.id
            """).fetchall()  # noqa: S608 - a constant of this module
            return [ChildRow(judge_id=row["judge_id"], user_id=row["user_id"], last_name=row["last_name"], first_name=row["first_name"],
                             last_season=row["last_season"], is_reference=bool(row["is_reference"])) for row in rows]

    @classmethod
    def list_relatives(cls) -> List[RelativeRow]:
        """The emergency contacts and the payers of every member, all seasons, by member's name."""
        with SqliteDatabase.connect() as conn:
            rows = conn.execute(f"""
                SELECT u.id AS user_id, u.last_name, u.first_name, {_LAST_SEASON} AS last_season,
                       r.name AS relative_name, r.phone AS relative_phone, r.email AS relative_email
                FROM (SELECT user_id, COALESCE(name, '') AS name, COALESCE(phone, '') AS phone, '' AS email FROM emergency_contacts
                      UNION SELECT p.user_id, COALESCE(o.payer_first_name, '') || ' ' || COALESCE(o.payer_last_name, ''), '',
                                   COALESCE(o.payer_email, '')
                            FROM purchases p JOIN orders o ON o.id = p.order_id) r
                JOIN users u ON u.id = r.user_id
                ORDER BY u.last_name, u.first_name, u.id
            """).fetchall()  # noqa: S608 - a constant of this module
            return [RelativeRow(**dict(row)) for row in rows]  # type: ignore[typeddict-item]  # the SELECT names the fields

    @classmethod
    def list_settled_pairs(cls) -> Set[Tuple[int, int]]:
        """Judge and member ids with nothing left to suggest: the judge themself or their reference child, a child linked or dismissed."""
        with SqliteDatabase.connect() as conn:
            return {(row["judge_id"], row["user_id"]) for row in conn.execute(
                "SELECT id AS judge_id, user_id FROM judges UNION SELECT judge_id, user_id FROM judge_children")}

    @classmethod
    def get_link(cls, judge_id: int) -> Optional[JudgeLink]:
        """None when there is no such judge."""
        with SqliteDatabase.connect() as conn:
            row = conn.execute("SELECT type, user_id FROM judges WHERE id = ?", (judge_id,)).fetchone()
            return JudgeLink(type=row["type"], user_id=row["user_id"]) if row else None

    @classmethod
    def set_child(cls, judge_id: int, user_id: int, status: ChildStatus) -> None:
        with SqliteDatabase.transaction() as conn:
            _set_child(conn, judge_id, user_id, status)

    @classmethod
    def set_reference_child(cls, judge_id: int, former_child_id: int, child_id: int) -> None:
        """Swaps the reference child of a parent judge; the former one stays linked."""
        now = datetime.datetime.now().isoformat(timespec="seconds")
        with SqliteDatabase.transaction() as conn:
            _set_child(conn, judge_id, former_child_id, "linked")
            conn.execute("UPDATE judges SET user_id = ?, updated_at = ? WHERE id = ?", (child_id, now, judge_id))

    @classmethod
    def add_member(cls, user_id: int) -> None:
        """Conflict when this member is already a judge."""
        with SqliteDatabase.transaction() as conn:
            if not insert_member_judges(conn, [user_id]):
                raise Conflict("Cet adhérent est déjà dans la liste des juges.", "already_judge")

    @classmethod
    def add_parent(cls, child_id: int, details: ParentDetails, other_child_ids: Iterable[int]) -> None:
        """The judge and the links to their children, together; `child_id` is the reference child."""
        now = datetime.datetime.now().isoformat(timespec="seconds")
        with SqliteDatabase.transaction() as conn:
            judge_id = conn.execute("""INSERT INTO judges (type, user_id, last_name, first_name, email, phone, licence_ffme, qualifications,
                                                created_at, updated_at) VALUES ('PARENT', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                       RETURNING id""", (child_id, *_parent_columns(details), now, now)).fetchone()["id"]
            for other_child_id in other_child_ids:
                _set_child(conn, judge_id, other_child_id, "linked")

    @classmethod
    def update_parent(cls, judge_id: int, details: ParentDetails) -> bool:
        """False when there is no such parent judge."""
        now = datetime.datetime.now().isoformat(timespec="seconds")
        with SqliteDatabase.transaction() as conn:
            return conn.execute("""UPDATE judges SET last_name = ?, first_name = ?, email = ?, phone = ?, licence_ffme = ?,
                                                     qualifications = ?, updated_at = ? WHERE id = ? AND type = 'PARENT'""",
                                (*_parent_columns(details), now, judge_id)).rowcount > 0

    @classmethod
    def set_member_diplomas(cls, judge_id: int, held: List[Qualification]) -> bool:
        """Writes the judge diplomas on the member, where the FFME import replaces them. False when there is no such member judge."""
        with SqliteDatabase.transaction() as conn:
            member = conn.execute("""SELECT u.id, COALESCE(u.raw_diplomas, '') AS raw_diplomas FROM judges j JOIN users u ON u.id = j.user_id
                                     WHERE j.id = ? AND j.type = 'MEMBER'""", (judge_id,)).fetchone()
            if member is None:
                return False
            conn.execute("UPDATE users SET raw_diplomas = ? WHERE id = ?", (with_judge_diplomas(member["raw_diplomas"], held), member["id"]))
            return True

    @classmethod
    def delete(cls, judge_id: int) -> bool:
        """Deletes the judge and their links to children. False when there is no such judge."""
        with SqliteDatabase.transaction() as conn:
            conn.execute("DELETE FROM judge_children WHERE judge_id = ?", (judge_id,))
            return conn.execute("DELETE FROM judges WHERE id = ?", (judge_id,)).rowcount > 0
