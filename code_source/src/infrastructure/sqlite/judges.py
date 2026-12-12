"""Competition judges in the SQLite cache (table judges, plans/judges.md)."""

from __future__ import annotations

import datetime
import json
import sqlite3
from typing import List, Literal, TypedDict

from domain.errors import Conflict
from domain.judges.qualifications import ParentQualification, Qualification, with_judge_diplomas
from infrastructure.sqlite.connection import SqliteDatabase


JudgeType = Literal["MEMBER", "PARENT"]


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


class ParentDetails(TypedDict):
    """What is typed for a parent judge."""
    last_name: str
    first_name: str
    email: str
    phone: str
    licence_ffme: str
    qualifications: List[ParentQualification]


def insert_member_judges(conn: sqlite3.Connection, user_ids: List[int]) -> int:
    """Adds these members to the judges, in the caller's transaction; those already listed are left alone. Returns the
    number added."""
    now = datetime.datetime.now().isoformat(timespec="seconds")
    return sum(conn.execute("INSERT OR IGNORE INTO judges (type, user_id, created_at, updated_at) VALUES ('MEMBER', ?, ?, ?)",
                            (user_id, now, now)).rowcount for user_id in user_ids)


def _parent_columns(details: ParentDetails) -> tuple[str, ...]:
    return (details["last_name"], details["first_name"], details["email"], details["phone"], details["licence_ffme"],
            json.dumps(details["qualifications"]))


class JudgeRepository:
    @classmethod
    def list_judges(cls) -> List[JudgeRow]:
        with SqliteDatabase.connect() as conn:
            rows = conn.execute("""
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
                       COALESCE((SELECT MAX(s.name) FROM purchases p JOIN orders o ON o.id = p.order_id
                                 JOIN seasons s ON s.id = o.season_id WHERE p.user_id = u.id), '') AS last_season
                FROM judges j JOIN users u ON u.id = j.user_id
            """).fetchall()
            return [JudgeRow(**dict(row)) for row in rows]  # type: ignore[typeddict-item]  # the SELECT names the fields

    @classmethod
    def add_member(cls, user_id: int) -> None:
        """Conflict when this member is already a judge."""
        with SqliteDatabase.transaction() as conn:
            if not insert_member_judges(conn, [user_id]):
                raise Conflict("Cet adhérent est déjà dans la liste des juges.", "already_judge")

    @classmethod
    def add_parent(cls, child_id: int, details: ParentDetails) -> None:
        now = datetime.datetime.now().isoformat(timespec="seconds")
        with SqliteDatabase.transaction() as conn:
            conn.execute("""INSERT INTO judges (type, user_id, last_name, first_name, email, phone, licence_ffme, qualifications,
                                                created_at, updated_at) VALUES ('PARENT', ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                         (child_id, *_parent_columns(details), now, now))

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
        """False when there is no such judge."""
        with SqliteDatabase.transaction() as conn:
            return conn.execute("DELETE FROM judges WHERE id = ?", (judge_id,)).rowcount > 0
