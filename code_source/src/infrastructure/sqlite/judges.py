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


class MemberDiplomasRow(TypedDict):
    user_id: int
    last_name: str
    first_name: str
    raw_diplomas: str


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
    def members_with_diplomas(cls) -> List[MemberDiplomasRow]:
        """The people with FFME diplomas who are not judges as members."""
        with SqliteDatabase.connect() as conn:
            rows = conn.execute("""
                SELECT u.id, u.last_name, u.first_name, u.raw_diplomas FROM users u
                WHERE TRIM(COALESCE(u.raw_diplomas, '')) != ''
                  AND NOT EXISTS (SELECT 1 FROM judges j WHERE j.type = 'MEMBER' AND j.user_id = u.id)
                ORDER BY u.last_name_key, u.first_name_key
            """).fetchall()
            return [MemberDiplomasRow(user_id=r["id"], last_name=r["last_name"], first_name=r["first_name"],
                                      raw_diplomas=r["raw_diplomas"]) for r in rows]

    @classmethod
    def add_member(cls, user_id: int) -> None:
        """Conflict when this member is already a judge."""
        now = datetime.datetime.now().isoformat(timespec="seconds")
        try:
            with SqliteDatabase.transaction() as conn:
                conn.execute("INSERT INTO judges (type, user_id, created_at, updated_at) VALUES ('MEMBER', ?, ?, ?)",
                             (user_id, now, now))
        except sqlite3.IntegrityError as e:
            raise Conflict("Cet adhérent est déjà dans la liste des juges.", "already_judge") from e

    @classmethod
    def delete(cls, judge_id: int) -> bool:
        """False when there is no such judge."""
        with SqliteDatabase.transaction() as conn:
            return conn.execute("DELETE FROM judges WHERE id = ?", (judge_id,)).rowcount > 0
