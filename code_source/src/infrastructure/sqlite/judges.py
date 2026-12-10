"""Competition judges in the SQLite cache (table judges, plans/judges.md)."""

from __future__ import annotations

import datetime
import sqlite3
from typing import List, TypedDict

from domain.errors import Conflict
from infrastructure.sqlite.connection import SqliteDatabase


class JudgeRow(TypedDict):
    """A member judge: everything but the id comes from the member."""
    id: int
    user_id: int
    last_name: str
    first_name: str
    email: str
    phone: str
    licence_ffme: str
    address: str
    zip_code: str
    city: str
    raw_diplomas: str
    last_season: str  # latest season they had a membership in (their record), "" without any


def insert_member_judges(conn: sqlite3.Connection, user_ids: List[int]) -> int:
    """Adds these members to the judges, in the caller's transaction; those already listed are left alone. Returns the
    number added."""
    now = datetime.datetime.now().isoformat(timespec="seconds")
    return sum(conn.execute("INSERT OR IGNORE INTO judges (type, user_id, created_at, updated_at) VALUES ('MEMBER', ?, ?, ?)",
                            (user_id, now, now)).rowcount for user_id in user_ids)


class JudgeRepository:
    @classmethod
    def list_judges(cls) -> List[JudgeRow]:
        with SqliteDatabase.connect() as conn:
            rows = conn.execute("""
                SELECT j.id, j.user_id, u.last_name, u.first_name,
                       COALESCE(NULLIF(TRIM(u.email_primary), ''), TRIM(u.email_secondary), '') AS email,
                       COALESCE(u.phone, '') AS phone, COALESCE(u.licence_ffme, '') AS licence_ffme,
                       COALESCE(u.address, '') AS address, COALESCE(u.zip_code, '') AS zip_code, COALESCE(u.city, '') AS city,
                       COALESCE(u.raw_diplomas, '') AS raw_diplomas,
                       COALESCE((SELECT MAX(s.name) FROM purchases p JOIN orders o ON o.id = p.order_id
                                 JOIN seasons s ON s.id = o.season_id WHERE p.user_id = u.id), '') AS last_season
                FROM judges j JOIN users u ON u.id = j.user_id
                WHERE j.type = 'MEMBER'
                ORDER BY u.last_name_key, u.first_name_key
            """).fetchall()
            return [JudgeRow(**dict(row)) for row in rows]  # type: ignore[typeddict-item]  # the SELECT names the fields

    @classmethod
    def add_member(cls, user_id: int) -> None:
        """Conflict when this member is already a judge."""
        with SqliteDatabase.transaction() as conn:
            if not insert_member_judges(conn, [user_id]):
                raise Conflict("Cet adhérent est déjà dans la liste des juges.", "already_judge")

    @classmethod
    def delete(cls, judge_id: int) -> bool:
        """False when there is no such judge."""
        with SqliteDatabase.transaction() as conn:
            return conn.execute("DELETE FROM judges WHERE id = ?", (judge_id,)).rowcount > 0
