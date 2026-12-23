"""POST /api/helloasso/sync: the campaign must be read completely before anything is written, since the automatic
links are recomputed from the items read (a partial read would unlink the payments it missed)."""

from __future__ import annotations

from unittest.mock import patch

from infrastructure.firestore.app_settings import HELLOASSO_COMPETITION_CAMPAIGN, AppSettingsRepository
from infrastructure.firestore.client import FirestoreClient
from infrastructure.firestore.competitions import helloasso_items
from infrastructure.helloasso.api import HelloAssoApiError
from support.api_case import ApiTestCase

FETCH = "services.competitions.helloasso_items.fetch_form_items"


class TestHelloAssoSync(ApiTestCase):

    def test_no_campaign_chosen(self) -> None:
        with patch(FETCH) as fetch:
            r = self.client.post("/api/helloasso/sync")
        self.assertEqual((r.status_code, r.json()["code"]), (400, "no_campaign"))
        fetch.assert_not_called()

    def test_helloasso_failure_writes_nothing(self) -> None:
        AppSettingsRepository.save(HELLOASSO_COMPETITION_CAMPAIGN, "Event:competitions-2026-2027")
        for failure in (HelloAssoApiError("API HelloAsso injoignable : ReadTimeout"),
                        HelloAssoApiError("Identifiants manquants.", "helloasso_credentials_missing")):
            with self.subTest(code=failure.code), patch(FETCH, side_effect=failure), \
                 patch.object(helloasso_items, "update_helloasso_mirror") as mirror, patch.object(helloasso_items, "replace_auto_links") as relink:
                r = self.client.post("/api/helloasso/sync")
            self.assertEqual((r.status_code, r.json()["code"]), (502, failure.code))
            self.assertIn("Rien n'a été modifié", r.json()["message"])
            mirror.assert_not_called()
            relink.assert_not_called()

    def test_campaign_read_and_linked(self) -> None:
        AppSettingsRepository.save(HELLOASSO_COMPETITION_CAMPAIGN, "Event:competitions-2026-2027")
        with patch(FETCH, return_value=[]) as fetch:
            r = self.client.post("/api/helloasso/sync")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["stats"]["nb_items"], 0)
        fetch.assert_called_once_with("Event", "competitions-2026-2027")

    def test_a_link_firestore_refuses_is_an_error_not_a_successful_sync(self) -> None:
        AppSettingsRepository.save(HELLOASSO_COMPETITION_CAMPAIGN, "Event:competitions-2026-2027")
        self.seed_adherent(101)
        self.create(id_ffme="18846", prix=15)
        item = {"id": 7777, "amount": 1500, "state": "Processed", "order": {"id": 9999, "date": "2026-10-07T15:45:10+02:00"},
                "user": {"firstName": "Lucas", "lastName": "MARTIN"},
                "customFields": [{"name": "Numéro de licence FFME", "answer": "654321"},
                                 {"name": "Numéro de la compétition", "answer": "18846"}]}
        save = FirestoreClient.batch_upsert

        def refuse_links(writes, **kwargs):
            if "competition_id" in writes[0].get("update_fields", []):
                return {"written": 0, "errors_count": len(writes), "errors": ["commit HTTP 503"]}
            return save(writes, **kwargs)
        with patch(FETCH, return_value=[item]), patch.object(FirestoreClient, "batch_upsert", side_effect=refuse_links):
            r = self.client.post("/api/helloasso/sync")
        self.assertEqual((r.status_code, r.json()["code"]), (503, "unavailable"))
