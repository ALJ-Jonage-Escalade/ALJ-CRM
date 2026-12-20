"""Children of the judges and the competitions they entered (plans/parent-judge-statistics.md), on a temporary member
database and an in-memory Firestore, auth off."""

from __future__ import annotations

import datetime
from typing import Any

from support.api_case import ApiTestCase
from support.member_db import MemberDbTestCase

from domain.members.age_rules import season_of
from infrastructure.sqlite.connection import SqliteDatabase
from infrastructure.sqlite.members import MemberRepository

TODAY = datetime.date.today().isoformat()
SEASON = season_of(datetime.date.today())


class JudgeChildrenTestCase(MemberDbTestCase, ApiTestCase):

    def member(self, first_name: str, last_name: str = "DUPONT") -> int:
        """A member of the 2026-2027 season; their user id."""
        self.seed(f"{last_name}-{first_name}", first_name, last_name, "Loisir")
        return next(row["user_id"] for row in MemberRepository.list_member_rows("2026-2027")
                    if (row["first_name"], row["last_name"]) == (first_name, last_name))

    def add_parent(self, child_id: int, first_name: str = "Marie", **fields: Any) -> Any:  # Any: JSON values, the test client's response
        return self.client.post("/api/judges", json={
            "type": "PARENT", "user_id": child_id, "last_name": "DUPONT", "first_name": first_name,
            "email": "parent@test.com", "phone": "", "licence": "", "qualifications": [], **fields})

    def parent_judge(self, child_id: int, first_name: str = "Marie") -> int:
        r = self.add_parent(child_id, first_name)
        self.assertEqual(r.status_code, 201, r.text)
        return self.judge_named(first_name)["id"]

    def member_judge(self, user_id: int, first_name: str) -> int:
        self.assertEqual(self.client.post("/api/judges", json={"type": "MEMBER", "user_id": user_id}).status_code, 201)
        return self.judge_named(first_name)["id"]

    def set_child(self, judge_id: int, user_id: int, status: str = "linked") -> Any:  # Any: the test client's response
        return self.client.put(f"/api/judges/{judge_id}/children/{user_id}", json={"status": status})

    def children(self, judge_id: int) -> list[int]:
        return [child["user_id"] for child in self.judge(judge_id)["children"]]

    def judges(self) -> list[dict[str, Any]]:  # Any: JSON values
        r = self.client.get("/api/judges")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["judges"]

    def judge_named(self, first_name: str) -> dict[str, Any]:  # Any: JSON values
        return next(judge for judge in self.judges() if judge["first_name"] == first_name)

    def judge(self, judge_id: int) -> dict[str, Any]:  # Any: JSON values
        return next(judge for judge in self.judges() if judge["id"] == judge_id)

    def competition(self, name: str, date: str, *selected: int, judges: tuple[int, ...] = ()) -> int:
        """A competition with these members selected and these judges; its id."""
        competition_id: int = self.create(nom=name, date_competition=date)["id"]
        for user_id in selected:
            r = self.client.post(f"/api/competitions/{competition_id}/participants", json={"adherent_id": user_id, "selectionne": True})
            self.assertEqual(r.status_code, 200, r.text)
        if judges:
            r = self.client.put(f"/api/competitions/{competition_id}/judges", json={"judge_ids": list(judges)})
            self.assertEqual(r.status_code, 200, r.text)
        return competition_id


class TestChildrenCompetitions(JudgeChildrenTestCase):

    def test_a_parent_judge_comes_with_their_child_and_the_child_s_competitions(self) -> None:
        lea = self.member("Léa")
        marie = self.parent_judge(lea)
        judged = self.competition("Coupe Isère", TODAY, lea, judges=(marie,))
        judge = self.judge(marie)
        self.assertEqual(judge["children"], [
            {"user_id": lea, "last_name": "DUPONT", "first_name": "Léa", "season": "2026-2027", "is_reference": True}])
        self.assertEqual(judge["season_children_competition_count"], 1)
        self.assertEqual(judge["children_competitions_by_season"], [{"season": SEASON, "competitions": [
            {"id": judged, "name": "Coupe Isère", "date": TODAY, "discipline": "", "children": ["Léa"], "judged": True}]}])

    def counts(self, judge_id: int) -> tuple[int, int]:
        """Competitions judged and competitions of the children, this season."""
        judge = self.judge(judge_id)
        return judge["season_competition_count"], judge["season_children_competition_count"]

    def test_a_competition_counts_once_whatever_the_number_of_children(self) -> None:
        lea, tom = self.member("Léa"), self.member("Tom")
        marie = self.parent_judge(lea)
        self.set_child(marie, tom)
        self.competition("Ensemble", TODAY, lea, tom)
        self.assertEqual(self.counts(marie), (0, 1))
        self.assertEqual(self.judge(marie)["children_competitions_by_season"][0]["competitions"][0]["children"], ["Léa", "Tom"])
        self.competition("Léa seule", TODAY, lea)
        self.competition("Tom seul", TODAY, tom)
        self.assertEqual(self.counts(marie), (0, 3))

    def test_only_a_selected_child_counts(self) -> None:
        lea, hugo = self.member("Léa"), self.member("Hugo", "MARTIN")
        marie = self.parent_judge(lea)
        self.competition("Autre enfant", TODAY, hugo)
        listed = self.competition("Inscrite, non retenue", TODAY)
        self.client.post(f"/api/competitions/{listed}/participants", json={"adherent_id": lea, "selectionne": False})
        cancelled = self.competition("Annulée", TODAY, lea)
        r = self.client.post(f"/api/competitions/{cancelled}/participants/{lea}/cancel", json={"mode": "perdu", "note": "Blessée"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.counts(marie), (0, 0))
        self.assertEqual(self.judge(marie)["children_competitions_by_season"], [])

    def test_a_competition_judged_without_the_child_counts_as_judged(self) -> None:
        lea = self.member("Léa")
        marie = self.parent_judge(lea)
        self.competition("Sans Léa", TODAY, judges=(marie,))
        self.competition("Sans Marie", TODAY, lea)
        self.assertEqual(self.counts(marie), (1, 1))
        [season] = self.judge(marie)["children_competitions_by_season"]
        self.assertEqual([(competition["name"], competition["judged"]) for competition in season["competitions"]], [("Sans Marie", False)])

    def test_the_season_changes_on_the_first_of_september(self) -> None:
        lea = self.member("Léa")
        marie = self.parent_judge(lea)
        year = int(SEASON[:4])
        self.competition("Saison passée", f"{year}-08-31", lea)
        self.competition("Rentrée", f"{year}-09-01", lea)
        self.competition("Fin de saison", f"{year + 1}-08-31", lea)
        self.competition("Sans date", "", lea)
        self.assertEqual(self.counts(marie), (0, 3))
        self.assertEqual([(group["season"], len(group["competitions"])) for group in self.judge(marie)["children_competitions_by_season"]],
                         [(SEASON, 3), (f"{year - 1}-{year}", 1)])

    def test_two_judges_sharing_a_child_name_each_other_and_keep_their_own_count(self) -> None:
        lea, hugo, paul = self.member("Léa"), self.member("Hugo", "MARTIN"), self.member("Paul")
        marie, paul_judge = self.parent_judge(lea), self.member_judge(paul, "Paul")
        other = self.parent_judge(hugo, "Anne")
        self.set_child(paul_judge, lea)
        self.competition("Coupe Isère", TODAY, lea, judges=(marie,))
        self.assertEqual([self.judge(judge_id)["shares_children_with"] for judge_id in (marie, paul_judge, other)],
                         [["DUPONT Paul"], ["DUPONT Marie"], []])
        self.assertEqual((self.counts(marie), self.counts(paul_judge)), ((1, 1), (0, 1)))


class TestLinkedChildren(JudgeChildrenTestCase):

    def test_a_member_judge_has_the_children_linked_until_unlinked(self) -> None:
        paul = self.member("Paul")
        lea, tom = self.member("Léa"), self.member("Tom")
        judge_id = self.member_judge(paul, "Paul")
        self.assertEqual(self.children(judge_id), [])
        for child in (tom, lea, lea):  # linking twice changes nothing
            r = self.set_child(judge_id, child)
            self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.children(judge_id), [lea, tom])
        self.assertEqual(self.set_child(judge_id, lea, "dismissed").status_code, 200)
        self.assertEqual(self.children(judge_id), [tom])
        self.set_child(judge_id, lea)  # a dismissed child can still be linked by hand
        self.assertEqual(self.children(judge_id), [lea, tom])

    def test_an_unknown_judge_or_child_is_refused(self) -> None:
        lea = self.member("Léa")
        marie = self.parent_judge(lea)
        self.assertEqual(self.set_child(999, lea).status_code, 404)
        self.assertEqual(self.set_child(marie, 999).status_code, 404)

    def test_a_member_is_not_their_own_child(self) -> None:
        paul = self.member("Paul")
        judge_id = self.member_judge(paul, "Paul")
        self.assertEqual(self.set_child(judge_id, paul).status_code, 400)
        self.assertEqual(self.children(judge_id), [])

    def test_the_reference_child_of_a_parent_cannot_be_unlinked(self) -> None:
        lea = self.member("Léa")
        marie = self.parent_judge(lea)
        r = self.set_child(marie, lea, "dismissed")
        self.assertEqual((r.status_code, r.json()["code"]), (409, "reference_child"))
        self.assertEqual(self.children(marie), [lea])

    def set_reference(self, judge_id: int, user_id: int) -> Any:  # Any: the test client's response
        return self.client.put(f"/api/judges/{judge_id}/reference-child", json={"user_id": user_id})

    def test_choosing_another_reference_child_keeps_both_and_changes_the_address(self) -> None:
        lea, tom = self.member("Léa"), self.member("Tom")
        MemberRepository.update_member_fields(user_id=tom, fields={"address": "12 rue des Lilas"})
        marie = self.parent_judge(lea)
        self.set_child(marie, tom)
        r = self.set_reference(marie, tom)
        self.assertEqual(r.status_code, 200, r.text)
        judge = self.judge(marie)
        self.assertEqual([(child["user_id"], child["is_reference"]) for child in judge["children"]], [(lea, False), (tom, True)])
        self.assertEqual((judge["user_id"], judge["child_name"]), (tom, "DUPONT Tom"))
        self.assertIn("12 rue des Lilas", judge["address"])
        self.assertEqual(self.set_child(marie, lea, "dismissed").status_code, 200)  # the former reference can now be unlinked
        self.assertEqual(self.children(marie), [tom])

    def test_the_reference_is_a_linked_child_of_a_parent_judge(self) -> None:
        lea, tom, paul = self.member("Léa"), self.member("Tom"), self.member("Paul")
        marie, member_judge = self.parent_judge(lea), self.member_judge(paul, "Paul")
        r = self.set_reference(marie, tom)
        self.assertEqual((r.status_code, r.json()["code"]), (409, "child_not_linked"))
        self.set_child(member_judge, tom)
        self.assertEqual(self.set_reference(member_judge, tom).status_code, 404)
        self.assertEqual(self.set_reference(999, tom).status_code, 404)
        self.assertEqual(self.judge(marie)["user_id"], lea)

    def test_deleting_a_judge_deletes_their_links(self) -> None:
        paul, lea = self.member("Paul"), self.member("Léa")
        self.set_child(self.member_judge(paul, "Paul"), lea)
        self.client.delete(f"/api/judges/{self.judge_named('Paul')['id']}")
        with SqliteDatabase.connect() as conn:  # the links of a deleted judge show nowhere in the API
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM judge_children").fetchone()[0], 0)


class TestChildSuggestions(JudgeChildrenTestCase):
    """Members who may be children of a judge, from their emergency contacts and payers."""

    def set_contacts(self, user_id: int, *contacts: tuple[str, str]) -> None:
        """The emergency contacts of a member: name and phone of each."""
        MemberRepository.update_member_fields(user_id=user_id, fields={
            "emergency_contacts": [{"name": name, "phone": phone} for name, phone in contacts]})

    def suggested(self, judge_id: int) -> list[tuple[int, str]]:
        """User id and match of the children suggested for a stored judge."""
        r = self.client.get("/api/judges/child-suggestions")
        self.assertEqual(r.status_code, 200, r.text)
        return [(child["user_id"], child["match"]) for judge in r.json()["judges"] if judge["judge_id"] == judge_id
                for child in judge["children"]]

    def test_a_member_with_the_judge_s_phone_as_a_contact_is_suggested(self) -> None:
        paul, tom = self.member("Paul"), self.member("Tom")
        MemberRepository.update_member_fields(user_id=paul, fields={"phone": "06 12 34 56 78"})
        self.set_contacts(tom, ("Papa", "+33612345678"))
        judge_id = self.member_judge(paul, "Paul")
        self.assertEqual(self.client.get("/api/judges/child-suggestions").json(), {"judges": [{"judge_id": judge_id, "children": [
            {"user_id": tom, "last_name": "DUPONT", "first_name": "Tom", "season": "2026-2027", "match": "phone"}]}]})

    def test_a_payer_s_email_and_a_name_in_any_order_match_too(self) -> None:
        paul, lea, tom = self.member("Paul"), self.member("Léa"), self.member("Tom")
        self.set_contacts(tom, ("dupont PÀUL", "06 99 99 99 99"))
        judge_id = self.member_judge(paul, "Paul")
        # Léa's payer is dupont-léa@test.com (seed): the address of the judge, whatever the case
        MemberRepository.update_member_fields(user_id=paul, fields={"email_primary": "DUPONT-LÉA@test.com"})
        self.assertEqual(self.suggested(judge_id), [(lea, "email"), (tom, "name")])

    def test_nothing_known_never_matches(self) -> None:
        paul, tom = self.member("Paul"), self.member("Tom")
        MemberRepository.update_member_fields(user_id=paul, fields={"phone": "", "email_primary": ""})
        self.set_contacts(tom, ("", "06 99 99 99 99"), ("Mamie", ""))
        self.member_judge(paul, "Paul")
        self.assertEqual(self.client.get("/api/judges/child-suggestions").json(), {"judges": []})

    def test_a_child_is_suggested_once_with_the_strongest_match_strong_matches_first(self) -> None:
        paul, lea, tom = self.member("Paul"), self.member("Léa"), self.member("Tom")
        self.seed("last-season", "Tom", "DUPONT", "Loisir", season="2025-2026")
        MemberRepository.update_member_fields(user_id=paul, fields={"phone": "0612345678"})
        self.set_contacts(lea, ("Paul Dupont", ""))
        self.set_contacts(tom, ("Paul Dupont", ""), ("Papa", "0033 6 12 34 56 78"))
        self.assertEqual(self.suggested(self.member_judge(paul, "Paul")), [(tom, "phone"), (lea, "name")])

    def test_the_judge_and_the_children_linked_or_dismissed_are_not_suggested(self) -> None:
        paul, lea, tom, hugo = self.member("Paul"), self.member("Léa"), self.member("Tom"), self.member("Hugo")
        for user_id in (paul, lea, tom, hugo):  # Paul too: their own contact
            self.set_contacts(user_id, ("Paul Dupont", ""))
        judge_id = self.member_judge(paul, "Paul")
        self.assertEqual(self.suggested(judge_id), [(hugo, "name"), (lea, "name"), (tom, "name")])
        self.set_child(judge_id, lea)
        self.set_child(judge_id, tom, "dismissed")
        self.assertEqual(self.suggested(judge_id), [(hugo, "name")])
        self.set_child(judge_id, lea, "dismissed")  # unlinked: not suggested again
        self.assertEqual(self.suggested(judge_id), [(hugo, "name")])

    def test_a_sibling_who_joins_later_is_suggested_to_a_parent_judge(self) -> None:
        lea = self.member("Léa")
        self.set_contacts(lea, ("DUPONT Marie", ""))
        marie = self.parent_judge(lea)
        self.assertEqual(self.suggested(marie), [])  # Léa is linked: their reference child
        tom = self.member("Tom")
        self.set_contacts(tom, ("Marie Dupont", ""))
        self.assertEqual(self.suggested(marie), [(tom, "name")])

    def test_the_children_of_a_parent_being_added_are_suggested(self) -> None:
        lea, tom = self.member("Léa"), self.member("Tom")
        self.set_contacts(lea, ("DUPONT Marie", ""))
        self.set_contacts(tom, ("Maman", "+33 6 12 34 56 78"))
        r = self.client.post("/api/judges/child-suggestions", json={
            "last_name": "Dupont", "first_name": "Marie", "phone": "0612345678", "email": ""})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([(child["user_id"], child["match"]) for child in r.json()["children"]], [(tom, "phone"), (lea, "name")])


class TestAddingAParentWithChildren(JudgeChildrenTestCase):

    def test_the_chosen_children_are_linked_with_the_judge(self) -> None:
        lea, tom, hugo = self.member("Léa"), self.member("Tom"), self.member("Hugo")
        r = self.add_parent(lea, other_child_ids=[hugo, tom])
        self.assertEqual(r.status_code, 201, r.text)
        judge = self.judge_named("Marie")
        self.assertEqual([(child["user_id"], child["is_reference"]) for child in judge["children"]],
                         [(hugo, False), (lea, True), (tom, False)])

    def test_nothing_is_created_when_a_child_is_unknown(self) -> None:
        lea, tom = self.member("Léa"), self.member("Tom")
        self.assertEqual(self.add_parent(lea, other_child_ids=[tom, 999]).status_code, 404)
        self.assertEqual(self.judges(), [])
