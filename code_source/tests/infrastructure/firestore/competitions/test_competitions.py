"""Competition documents on an in-memory Firestore: CRUD, coach ids."""

from unittest.mock import patch

from domain.competitions.models import Competition
from infrastructure.firestore.competitions import coaches, competitions
from support.fake_firestore import FirestoreRepoTestCase


class TestCompetitionsCrud(FirestoreRepoTestCase):
    def test_create_edit_list_delete(self):
        comp = Competition(nom="Coupe Rhône", id_ffme="18846", date_competition="2026-03-15",
                           prix=15.0, whatsapp_link="https://chat.whatsapp.com/testfirestore")
        comp_id = competitions.save_competition(comp)
        self.assertTrue(comp_id)
        self.assertIn(str(comp_id), self.fake.store["competitions"])

        got = competitions.get_competition(comp_id)
        self.assertEqual(got.nom, "Coupe Rhône")
        self.assertEqual(got.whatsapp_link, "https://chat.whatsapp.com/testfirestore")

        got.prix = 18.0
        got.whatsapp_link = "https://chat.whatsapp.com/updated"
        competitions.save_competition(got)
        saved = competitions.get_competition(comp_id)
        self.assertEqual(saved.prix, 18.0)
        self.assertEqual(saved.whatsapp_link, "https://chat.whatsapp.com/updated")
        # Une seule documentation de l'épreuve (pas de doublon)
        self.assertEqual(len(self.fake.store["competitions"]), 1)

        comps = competitions.list_competitions()
        self.assertEqual(len(comps), 1)
        self.assertTrue(competitions.delete_competition(comp_id))
        self.assertEqual(competitions.list_competitions(), [])
        self.assertFalse(competitions.delete_competition(comp_id))

    def test_create_in_the_same_millisecond_keeps_both(self):
        """Ids are millisecond timestamps: a second creation drawing the same id takes the next one instead of
        overwriting the first (parallel e2e workers lost a competition that way)."""
        with patch("infrastructure.firestore.competitions.documents.new_id", return_value=1000):
            first = competitions.save_competition(Competition(nom="Première"))
            second = competitions.save_competition(Competition(nom="Seconde"))
        self.assertEqual((first, second), (1000, 1001))
        self.assertEqual(competitions.get_competition(first).nom, "Première")
        self.assertEqual(competitions.get_competition(second).nom, "Seconde")

    def test_coach_fields_roundtrip(self):
        ids = [1, 2, 3, 4]  # fixed ids: _new_id() repeats within a millisecond (A30)
        for cid, nom in zip(ids, "ABCD", strict=True):
            coaches.save_coach(nom, coach_id=cid)
        comp_id = competitions.save_competition(Competition(nom="Épreuve", coach_ids=ids[::-1]))
        self.assertEqual(competitions.get_competition(comp_id).coach_ids, ids[::-1])  # no limit, order kept
        doc = self.fake.store["competitions"][str(comp_id)]
        # Ids only (plan C2 step B): neither the legacy slots nor a copy of the names
        self.assertFalse({"coach1_id", "coach2_id", "coach3_id", "coaches"} & set(doc))
        self.assertEqual(competitions.get_competition_doc(comp_id)["coaches"], ["D", "C", "B", "A"])  # resolved when read
