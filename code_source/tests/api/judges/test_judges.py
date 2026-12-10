"""Competition judges (Adhérents › Juges, plans/judges.md), on a temporary member database, auth off (roles:
required_role and the route inventory)."""

from __future__ import annotations

import os
from typing import Any
from unittest.mock import patch

from fastapi.testclient import TestClient

from support.member_db import MemberDbTestCase

import server
from infrastructure.sqlite.connection import SqliteDatabase
from infrastructure.sqlite.members import MemberRepository


class JudgesTestCase(MemberDbTestCase):

    def setUp(self) -> None:
        super().setUp()
        env = patch.dict(os.environ, {"ALJ_API_AUTH": "off"})
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(server.app)

    def member(self, ref: str, first_name: str, last_name: str, diplomas: str = "", season: str = "2026-2027") -> int:
        """A member of the season (2026-2027 is the active one) with these FFME diplomas; their user id."""
        self.seed(ref, first_name, last_name, "Loisir", season=season)
        user_id = next(r["user_id"] for r in MemberRepository.list_member_rows(season)
                       if (r["first_name"], r["last_name"]) == (first_name, last_name))
        self.set_member(user_id, raw_diplomas=diplomas)
        return user_id

    def set_member(self, user_id: int, **values: str) -> None:
        with SqliteDatabase.transaction() as conn:
            for column, value in values.items():
                conn.execute(f"UPDATE users SET {column} = ? WHERE id = ?", (value, user_id))

    def listed(self) -> dict[str, Any]:  # Any: the JSON answer
        r = self.client.get("/api/judges")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def add(self, user_id: int) -> Any:  # Any: the test client's response
        return self.client.post("/api/judges", json={"type": "MEMBER", "user_id": user_id})


class TestMemberJudges(JudgesTestCase):

    def test_a_member_judge_shows_the_member_s_current_details(self) -> None:
        harry = self.member("1", "Harry", "POTTER", "Initiateur SAE, Juge de bloc local")
        self.assertEqual(self.add(harry).status_code, 201)
        self.set_member(harry, email_primary="harry@test.com", phone="0612345678", licence_ffme="123456",
                        address="4 Privet Drive", zip_code="69330", city="JONAGE", raw_diplomas="Juge de bloc 1")
        [judge] = self.listed()["judges"]
        judge.pop("id")
        self.assertEqual(judge, {
            "user_id": harry, "last_name": "POTTER", "first_name": "Harry", "email": "harry@test.com", "phone": "06 12 34 56 78",
            "licence": "123456", "address": "4 Privet Drive, 69330 JONAGE", "season": "2026-2027",
            "qualifications": [{"discipline": "bloc", "level": "N1"}]})

    def test_a_member_is_a_judge_only_once(self) -> None:
        harry = self.member("1", "Harry", "POTTER")
        self.add(harry)
        r = self.add(harry)
        self.assertEqual((r.status_code, r.json()["code"]), (409, "already_judge"))

    def test_an_unknown_member_is_refused(self) -> None:
        self.assertEqual(self.add(999).status_code, 404)

    def test_removing_a_judge_keeps_the_member(self) -> None:
        harry = self.member("1", "Harry", "POTTER")
        self.add(harry)
        judge_id = self.listed()["judges"][0]["id"]
        self.assertEqual(self.client.delete(f"/api/judges/{judge_id}").status_code, 200)
        self.assertEqual(self.listed()["judges"], [])
        self.assertIn(harry, MemberRepository.get_users_by_ids([harry]))
        self.assertEqual(self.client.delete(f"/api/judges/{judge_id}").status_code, 404)

    def test_suggests_the_season_s_members_with_a_judge_diploma_not_listed_yet(self) -> None:
        harry = self.member("1", "Harry", "POTTER", "Juge de bloc local")
        ron = self.member("2", "Ron", "WEASLEY", "Juge de difficulté 1")
        self.member("3", "Hermione", "GRANGER", "Initiateur SAE")
        self.member("4", "Cedric", "DIGGORY", "Juge de bloc 1", season="2025-2026")
        self.add(harry)
        self.assertEqual(self.listed()["suggestions"], [{"user_id": ron, "last_name": "WEASLEY", "first_name": "Ron"}])
