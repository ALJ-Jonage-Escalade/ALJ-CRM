"""Competition judges (Adhérents › Juges, plans/judges.md), on a temporary member database and an
in-memory Firestore, auth off (roles: required_role and the route inventory)."""

from __future__ import annotations

from typing import Any

from support.api_case import ApiTestCase
from support.member_db import MemberDbTestCase

from infrastructure.sqlite.connection import SqliteDatabase
from infrastructure.sqlite.members import MemberRepository


# Without any competition (with some: tests/api/competitions/test_judges.py)
NO_COMPETITION = {"season_competition_count": 0, "last_competition_date": None, "competitions_by_season": [],
                  "shares_children_with": [], "season_children_competition_count": 0, "children_competitions_by_season": []}


class JudgesTestCase(MemberDbTestCase, ApiTestCase):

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
            "type": "MEMBER", "user_id": harry, "child_name": "", "last_name": "POTTER", "first_name": "Harry", "email": "harry@test.com",
            "phone": "06 12 34 56 78", "licence": "123456", "address": "4 Privet Drive, 69330 Jonage", "season": "2026-2027",
            "qualifications": [{"discipline": "bloc", "level": "N1", "date": None, "expires_on": None, "expired": False}],
            "children": [], **NO_COMPETITION})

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

    def set_diplomas(self, judge_id: int, *held: tuple[str, str]) -> Any:  # Any: the test client's response
        return self.client.put(f"/api/judges/{judge_id}/diplomas", json={
            "qualifications": [{"discipline": discipline, "level": level} for discipline, level in held]})

    def test_typed_diplomas_replace_the_judge_ones_and_keep_the_others(self) -> None:
        harry = self.member("1", "Harry", "POTTER", "Juge de bloc local, Initiateur SAE")
        self.add(harry)
        judge_id = self.listed()["judges"][0]["id"]
        r = self.set_diplomas(judge_id, ("bloc", "N1"), ("difficulte", "local"))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([(held["discipline"], held["level"]) for held in self.listed()["judges"][0]["qualifications"]],
                         [("bloc", "N1"), ("difficulte", "local")])
        # The text of the FFME file, so that its next import replaces it
        [member] = MemberRepository.list_member_rows("2026-2027")
        self.assertEqual(member["raw_diplomas"], "Initiateur SAE, Juge de bloc 1, Juge de difficulté local")

    def test_one_typed_diploma_per_discipline(self) -> None:
        self.add(self.member("1", "Harry", "POTTER"))
        judge_id = self.listed()["judges"][0]["id"]
        self.assertEqual(self.set_diplomas(judge_id, ("bloc", "N1"), ("bloc", "local")).status_code, 422)

    def test_only_a_member_judge_has_typed_diplomas(self) -> None:
        harry = self.member("1", "Harry", "POTTER", "Initiateur SAE")
        self.client.post("/api/judges", json={
            "type": "PARENT", "user_id": harry, "last_name": "POTTER", "first_name": "Lily", "email": "lily@test.com",
            "phone": "", "licence": "", "qualifications": []})
        judge_id = self.listed()["judges"][0]["id"]
        self.assertEqual(self.set_diplomas(judge_id, ("bloc", "N1")).status_code, 404)
        self.assertEqual(MemberRepository.list_member_rows("2026-2027")[0]["raw_diplomas"], "Initiateur SAE")


class TestParentJudges(JudgesTestCase):

    def parent(self, child: int, **changes: Any) -> dict[str, Any]:  # Any: JSON values
        return {"type": "PARENT", "user_id": child, "last_name": "POTTER", "first_name": "Lily", "email": "lily@test.com",
                "phone": "0612345678", "licence": "654321", "qualifications": [], **changes}

    def test_a_parent_judge_has_their_own_details_and_the_child_s_current_address(self) -> None:
        harry = self.member("1", "Harry", "POTTER", "Juge de bloc 1")
        r = self.client.post("/api/judges", json=self.parent(
            harry, qualifications=[{"discipline": "difficulte", "level": "N1", "date": "2020-03-16"}]))
        self.assertEqual(r.status_code, 201, r.text)
        self.set_member(harry, email_primary="harry@test.com", address="4 Privet Drive", zip_code="69330", city="JONAGE")
        [judge] = self.listed()["judges"]
        judge.pop("id")
        self.assertEqual(judge, {
            "type": "PARENT", "user_id": harry, "child_name": "POTTER Harry", "last_name": "POTTER", "first_name": "Lily",
            "email": "lily@test.com", "phone": "06 12 34 56 78", "licence": "654321",
            "address": "4 Privet Drive, 69330 Jonage", "season": "2026-2027",
            "qualifications": [{"discipline": "difficulte", "level": "N1", "date": "2020-03-16",
                                "expires_on": "2024-03-16", "expired": True}],
            "children": [{"user_id": harry, "last_name": "POTTER", "first_name": "Harry", "season": "2026-2027", "is_reference": True}],
            **NO_COMPETITION})

    def test_names_are_written_as_in_the_member_list(self) -> None:
        harry = self.member("1", "HARRY-JAMES", "potter")
        self.add(harry)
        self.client.post("/api/judges", json=self.parent(harry, last_name="potter", first_name="LILY"))
        self.assertEqual([(judge["last_name"], judge["first_name"], judge["child_name"]) for judge in self.listed()["judges"]],
                         [("POTTER", "Harry-James", ""), ("POTTER", "Lily", "POTTER Harry-James")])

    def test_a_parent_without_a_name_or_with_an_invalid_email_is_refused(self) -> None:
        harry = self.member("1", "Harry", "POTTER")
        for changes in ({"last_name": " "}, {"first_name": ""}, {"email": "lily"}):
            with self.subTest(changes):
                self.assertEqual(self.client.post("/api/judges", json=self.parent(harry, **changes)).status_code, 422)

    def test_the_email_of_a_parent_is_optional(self) -> None:
        harry = self.member("1", "Harry", "POTTER")
        r = self.client.post("/api/judges", json=self.parent(harry, email=""))
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(self.listed()["judges"][0]["email"], "")

    def test_one_qualification_per_discipline(self) -> None:
        harry = self.member("1", "Harry", "POTTER")
        twice = [{"discipline": "bloc", "level": level, "date": "2026-03-16"} for level in ("local", "N1")]
        self.assertEqual(self.client.post("/api/judges", json=self.parent(harry, qualifications=twice)).status_code, 422)

    def test_a_parent_judge_is_edited(self) -> None:
        harry = self.member("1", "Harry", "POTTER")
        self.client.post("/api/judges", json=self.parent(harry))
        judge_id = self.listed()["judges"][0]["id"]
        changes = self.parent(harry, email="lily.evans@test.com", phone="",
                              qualifications=[{"discipline": "bloc", "level": "N2", "date": "2026-03-16"}])
        del changes["type"], changes["user_id"]
        r = self.client.patch(f"/api/judges/{judge_id}", json=changes)
        self.assertEqual(r.status_code, 200, r.text)
        [judge] = self.listed()["judges"]
        self.assertEqual((judge["id"], judge["email"], judge["phone"], judge["qualifications"][0]["level"]),
                         (judge_id, "lily.evans@test.com", "", "N2"))

    def test_only_a_parent_judge_is_edited(self) -> None:
        harry = self.member("1", "Harry", "POTTER")
        self.add(harry)
        judge_id = self.listed()["judges"][0]["id"]
        changes = self.parent(harry)
        del changes["type"], changes["user_id"]
        self.assertEqual(self.client.patch(f"/api/judges/{judge_id}", json=changes).status_code, 404)
        self.assertEqual(self.listed()["judges"][0]["first_name"], "Harry")
