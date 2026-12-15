"""PUT /api/competitions/{id}/judges (plans/competition-judges.md): the competition keeps a copy of its judges.
In-memory Firestore for the competitions, temporary member database for the judges."""

from __future__ import annotations

from typing import Any

from support.api_case import ApiTestCase
from support.member_db import MemberDbTestCase

from infrastructure.sqlite.members import MemberRepository


class CompetitionJudgesTestCase(MemberDbTestCase, ApiTestCase):

    def member_judge(self, ref: str, first_name: str, last_name: str, season: str = "2026-2027") -> int:
        """A member of `season` made a judge; their judge id."""
        self.seed(ref, first_name, last_name, "Loisir", season=season)
        user_id = next(r["user_id"] for r in MemberRepository.list_member_rows(season)
                       if (r["first_name"], r["last_name"]) == (first_name, last_name))
        r = self.client.post("/api/judges", json={"type": "MEMBER", "user_id": user_id})
        self.assertEqual(r.status_code, 201, r.text)
        return self.judge_id(first_name)

    def judge_id(self, first_name: str) -> int:
        return next(judge["id"] for judge in self.client.get("/api/judges").json()["judges"] if judge["first_name"] == first_name)

    def assign(self, competition_id: int, *judge_ids: int) -> Any:  # Any: the test client's response
        return self.client.put(f"/api/competitions/{competition_id}/judges", json={"judge_ids": list(judge_ids)})

    def judges_of(self, competition_id: int) -> list[dict[str, Any]]:  # Any: JSON values
        return next(comp for comp in self.client.get("/api/competitions").json() if comp["id"] == competition_id)["judges"]


class TestCompetitionJudges(CompetitionJudgesTestCase):

    def test_assigned_judges_are_copied_on_the_competition(self) -> None:
        harry = self.member_judge("1", "Harry", "POTTER")
        hermione = self.member_judge("2", "Hermione", "GRANGER")
        competition_id = self.create()["id"]
        r = self.assign(competition_id, harry, hermione)
        self.assertEqual(r.status_code, 200, r.text)
        expected = [{"judge_id": harry, "type": "MEMBER", "last_name": "POTTER", "first_name": "Harry"},
                    {"judge_id": hermione, "type": "MEMBER", "last_name": "GRANGER", "first_name": "Hermione"}]
        self.assertEqual(r.json()["judges"], expected)
        self.assertEqual(self.judges_of(competition_id), expected)

    def test_a_deleted_judge_stays_on_the_competition_when_the_list_is_saved_again(self) -> None:
        harry = self.member_judge("1", "Harry", "POTTER")
        competition_id = self.create()["id"]
        self.assign(competition_id, harry)
        self.assertEqual(self.client.delete(f"/api/judges/{harry}").status_code, 200)
        r = self.assign(competition_id, harry)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.judges_of(competition_id),
                         [{"judge_id": harry, "type": "MEMBER", "last_name": "POTTER", "first_name": "Harry"}])

    def test_an_unknown_judge_or_competition_is_refused(self) -> None:
        harry = self.member_judge("1", "Harry", "POTTER")
        competition_id = self.create()["id"]
        self.assertEqual(self.assign(competition_id, harry, 999).status_code, 404)
        self.assertEqual(self.judges_of(competition_id), [])
        self.assertEqual(self.assign(1, harry).status_code, 404)

    def test_a_member_judge_from_a_past_season_is_copied_with_their_name(self) -> None:
        harry = self.member_judge("1", "Harry", "POTTER", season="2024-2025")
        competition_id = self.create()["id"]
        self.assertEqual(self.assign(competition_id, harry).json()["judges"],
                         [{"judge_id": harry, "type": "MEMBER", "last_name": "POTTER", "first_name": "Harry"}])

    def test_editing_the_competition_keeps_its_judges(self) -> None:
        harry = self.member_judge("1", "Harry", "POTTER")
        competition_id = self.create()["id"]
        self.assign(competition_id, harry)
        r = self.client.patch(f"/api/competitions/{competition_id}", json={"nom": "Coupe Isère", "date_competition": "2027-01-10"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([judge["judge_id"] for judge in self.judges_of(competition_id)], [harry])
