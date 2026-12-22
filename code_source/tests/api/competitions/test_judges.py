"""PUT /api/competitions/{id}/judges (plans/competition-judges.md): the competition keeps a copy of its judges, which
GET /api/judges counts.
In-memory Firestore for the competitions, temporary member database for the judges."""

from __future__ import annotations

import datetime
from typing import Any
from unittest.mock import patch

from support.api_case import ApiTestCase
from support.member_db import MemberDbTestCase

from domain.members.age_rules import season_of
from infrastructure.firestore.client import FirestoreClient, FirestoreError
from infrastructure.sqlite.members import MemberRepository
from services.competitions import store as competition_store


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


class TestJudgeStatistics(CompetitionJudgesTestCase):
    """GET /api/judges: the competitions each judge is assigned to (plans/competition-judges.md, phase 2)."""

    def judge(self, judge_id: int) -> dict[str, Any]:  # Any: JSON values
        r = self.client.get("/api/judges")
        self.assertEqual(r.status_code, 200, r.text)
        return next(judge for judge in r.json()["judges"] if judge["id"] == judge_id)

    def judged(self, judge_id: int, nom: str, date: str, **fields: str) -> int:
        """A competition with this only judge; its id."""
        competition_id: int = self.create(nom=nom, date_competition=date, **fields)["id"]
        self.assign(competition_id, judge_id)
        return competition_id

    def test_a_judge_comes_with_their_competitions(self) -> None:
        harry = self.member_judge("1", "Harry", "POTTER")
        hermione = self.member_judge("2", "Hermione", "GRANGER")
        today = datetime.date.today().isoformat()
        season = season_of(datetime.date.today())
        competition_id = self.judged(harry, "Coupe Isère", today, type="Bloc")
        judge = self.judge(harry)
        self.assertEqual((judge["season_competition_count"], judge["last_competition_date"]), (1, today))
        self.assertEqual(judge["competitions_by_season"], [
            {"season": season, "competitions": [{"id": competition_id, "name": "Coupe Isère", "date": today, "discipline": "Bloc"}]}])
        other = self.judge(hermione)
        self.assertEqual((other["season_competition_count"], other["last_competition_date"], other["competitions_by_season"]), (0, None, []))

    def test_competitions_are_grouped_by_season_archived_and_upcoming_ones_included(self) -> None:
        harry = self.member_judge("1", "Harry", "POTTER")
        season_year = int(season_of(datetime.date.today())[:4])
        self.judged(harry, "Fin de saison passée", f"{season_year}-08-31", statut="close")
        self.judged(harry, "Rentrée", f"{season_year}-09-01")
        self.judged(harry, "Fin de saison", f"{season_year + 1}-08-31")
        judge = self.judge(harry)
        self.assertEqual([(group["season"], [competition["name"] for competition in group["competitions"]])
                          for group in judge["competitions_by_season"]],
                         [(f"{season_year}-{season_year + 1}", ["Fin de saison", "Rentrée"]),
                          (f"{season_year - 1}-{season_year}", ["Fin de saison passée"])])
        self.assertEqual((judge["season_competition_count"], judge["last_competition_date"]), (2, f"{season_year + 1}-08-31"))

    def test_an_undated_competition_counts_in_the_current_season_without_being_the_last(self) -> None:
        harry = self.member_judge("1", "Harry", "POTTER")
        season = season_of(datetime.date.today())
        last_season_day = f"{season[:4]}-05-10"
        self.judged(harry, "Sans date", "")
        self.judged(harry, "Coupe Isère", last_season_day)
        judge = self.judge(harry)
        self.assertEqual((judge["season_competition_count"], judge["last_competition_date"]), (1, last_season_day))
        self.assertEqual([(group["season"], [(competition["name"], competition["date"]) for competition in group["competitions"]])
                          for group in judge["competitions_by_season"]],
                         [(season, [("Sans date", "")]), (f"{int(season[:4]) - 1}-{season[:4]}", [("Coupe Isère", last_season_day)])])

    def test_unreadable_competitions_are_an_error_not_zeros(self) -> None:
        self.member_judge("1", "Harry", "POTTER")
        competition_store.invalidate_cache()
        with patch.object(FirestoreClient, "list_documents", side_effect=FirestoreError("down")):
            self.assertEqual(self.client.get("/api/judges").status_code, 503)
