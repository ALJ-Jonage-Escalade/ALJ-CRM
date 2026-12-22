"""The "all paid" e-mail to the club: the prices of the competition and the payments that differ from them."""
from __future__ import annotations

from typing import Any, Callable

import pytest

from domain.competitions.models import Competition, Participant, PaymentStatus
from domain.members.ffme_category import Category
from services.competitions import all_paid_notification

SentBodies = Callable[[Competition, list[Participant]], tuple[str, str]]


def paid(name: str, category: str, amount: float) -> Participant:
    return Participant(nom=name, categorie=category, selectionne=True, statut_paiement=PaymentStatus.PAYE, montant_paye=amount)


@pytest.fixture
def sent_bodies(monkeypatch: pytest.MonkeyPatch) -> SentBodies:
    """Notifies a competition whose competitors have all paid; the text and HTML bodies of the e-mail sent."""
    def notify(competition: Competition, competitors: list[Participant]) -> tuple[str, str]:
        sent: list[dict[str, Any]] = []  # Any: the keyword arguments of send_email
        monkeypatch.setattr(all_paid_notification.competitions, "get_competition", lambda _id: competition)
        monkeypatch.setattr(all_paid_notification.participants, "list_participants", lambda _id, selected_only: competitors)
        monkeypatch.setattr(all_paid_notification.AppSettingsRepository, "get", lambda _key, default="": default)
        monkeypatch.setattr(all_paid_notification.AppSettingsRepository, "save", lambda _key, _value: True)
        monkeypatch.setattr(all_paid_notification.CompetitionResultsBatchService, "get_notification_email", lambda: "club@example.org")
        monkeypatch.setattr(all_paid_notification.EmailSender, "send_email", lambda **email: sent.append(email))
        monkeypatch.setattr(all_paid_notification, "record_send", lambda *_args, **_kwargs: None)
        assert all_paid_notification.check_and_notify_all_paid(10)
        return sent[0]["body"], sent[0]["html_body"]
    return notify


def test_lists_every_price_when_categories_have_their_own(sent_bodies: SentBodies) -> None:
    competition = Competition(id=10, nom="Open", prix=15, prix_categories={
        Category.VETERAN_1: 25, Category.SENIOR: 25, Category.U11: 12})
    for body in sent_bodies(competition, [paid("DUPONT", "SENIOR", 25)]):
        assert "Défaut : 15.00 € · U11 : 12.00 € · Sénior, Vétéran 1 : 25.00 €" in body
        assert "unitaire" not in body


def test_shows_paid_and_expected_amounts_of_each_mismatch(sent_bodies: SentBodies) -> None:
    competition = Competition(id=10, nom="Open", prix=15, prix_categories={Category.SENIOR: 25})
    competitors = [paid("UNDER", "SENIOR", 15), paid("OVER", "U13", 25), paid("EXACT", "SENIOR", 25)]
    for body in sent_bodies(competition, competitors):
        assert "15.00 € sur 25.00 €" in body
        assert "25.00 € sur 15.00 €" in body
        assert body.count(" € sur ") == 2  # the exact payment is not flagged
        assert "Tous les paiements sont complets" not in body
        assert "2 paiement(s) d'un montant différent du tarif" in body


def test_does_not_flag_a_payment_when_the_expected_price_is_zero(sent_bodies: SentBodies) -> None:
    """0 € can mean that no price was entered."""
    for body in sent_bodies(Competition(id=10, nom="Open", prix=0), [paid("DUPONT", "SENIOR", 15)]):
        assert " € sur " not in body
        assert "Tous les paiements sont complets" in body


def test_single_price_without_mismatch_keeps_its_content(sent_bodies: SentBodies) -> None:
    text, html = sent_bodies(Competition(id=10, nom="Open", prix=15), [paid("DUPONT", "SENIOR", 15)])
    assert "Tarif" not in text
    assert "Tarif inscription unitaire :" in html
    for body in (text, html):
        assert "15.00 €" in body
        assert " € sur " not in body
        assert "Tous les paiements sont complets" in body
