"""
Tests unitaires pour le service d'expédition d'e-mails et les endpoints FastAPI associés.
"""

import unittest
from unittest.mock import patch

from domain.errors import InvalidRequest, UpstreamUnavailable
from infrastructure.mail.sender import MailError
from services.communications import email_log
from services.communications.email_dispatch import EmailDispatchService, OutgoingEmail, competition_values, render_email
from api.communications.email import get_email_templates, get_email_status
from infrastructure.sqlite.connection import _COMPETITION_EMAIL_TEMPLATES


class TestEmailDispatchService(unittest.TestCase):
    """Vérifie la résolution des variables, l'aperçu et l'envoi d'e-mails."""

    def test_render_with_variables(self):
        comp_ctx = {
            "name_competition": "Coupe Régionale Bugey",
            "no_competition": "18866",
            "montant_competition": "18,00 €",
            "date_competition": "03/10/2026",
            "whatsapp_link": "https://chat.whatsapp.com/testgroup"
        }
        recipient = {
            "first_name": "Éden",
            "last_name": "COCHE",
            "licence_ffme": "615830",
            "email": "eden.coche@example.com"
        }
        template_subj = "Convocation {name_competition} - {first_name}"
        template_body = "Bonjour {first_name} {last_name},\nTa sélection pour {name_competition} (#{no_competition}) est confirmée.\nMontant : {montant_competition}.\nGroupe WhatsApp : {whatapp_Id}"

        rendered = render_email(template_subj, template_body, recipient, comp_ctx, add_signature=False)
        self.assertIn("Convocation Coupe Régionale Bugey - Éden", rendered["subject"])
        self.assertIn("Bonjour Éden COCHE", rendered["body_plain"])
        self.assertIn("Coupe Régionale Bugey (#18866)", rendered["body_plain"])
        self.assertIn("18,00 €", rendered["body_plain"])
        self.assertIn("https://chat.whatsapp.com/testgroup", rendered["body_plain"])
        self.assertIn("<div", rendered["body_html"])

    def test_render_drops_the_empty_whatsapp_line_of_the_html_part_only(self):
        """The line goes away before the body becomes HTML (one line joined by <br>), not the whole body."""
        recipient = {"first_name": "léo", "last_name": "martin", "email": "leo@example.com"}
        rendered = render_email("Sujet", "Bonjour {first_name}\n{bloc_whatsapp}\nFin", recipient, {"whatsapp_link": ""},
                                add_signature=False)
        self.assertEqual(rendered["body_plain"], "Bonjour Léo\nFin")
        self.assertIn(">Bonjour Léo<br>Fin</div>", rendered["body_html"])

    def test_competition_values(self):
        doc = {"id": 12, "nom": "Coupe Bugey", "id_ffme": "12345", "prix": 15.0, "date_competition": "2026-10-03",
               "whatsapp_link": " https://chat.whatsapp.com/abc "}
        self.assertEqual(competition_values(doc, 1), {
            "name_competition": "Coupe Bugey", "no_competition": "12345", "montant_competition": "15",
            "date_competition": "03/10/2026", "competition_deadline": "26/09/2026", "whatsapp_link": "https://chat.whatsapp.com/abc",
        })

    def test_competition_values_give_the_deadline_set_by_hand(self):
        doc = {"id": 12, "nom": "Coupe Bugey", "date_competition": "2026-10-03", "deadline": "2026-09-20"}
        self.assertEqual(competition_values(doc, None)["competition_deadline"], "20/09/2026")

    @patch("infrastructure.mail.sender.EmailSender.send_email")
    def test_dispatch_emails_success(self, mock_send):
        mock_send.return_value = True

        recipients = [
            {"id": 1, "first_name": "Alice", "last_name": "DURAND", "email": "alice@example.com", "licence_ffme": "111111"},
            {"id": 2, "first_name": "Bob", "last_name": "LEFEVRE", "email": "bob@example.com", "licence_ffme": "222222"}
        ]

        message = OutgoingEmail(subject="Information {first_name}", body="Bonjour {first_name}, rappel licence {num_licence}.",
                                add_signature=False)
        res = EmailDispatchService.dispatch_emails(message, recipients=recipients)

        self.assertEqual(res["status"], "success")
        self.assertEqual(res["sent_count"], 2)
        self.assertEqual(res["errors_count"], 0)
        self.assertEqual(mock_send.call_count, 2)

    @patch("services.communications.email_dispatch.competitions.get_competition_doc", return_value=None)
    @patch("infrastructure.mail.sender.EmailSender.send_email")
    def test_dispatch_records_one_log_entry(self, mock_send, _competition):
        """One send, one entry: each recipient with the address used and its own status, a partial failure included."""
        mock_send.side_effect = [None, MailError("550 mailbox unavailable")]
        recipients = [
            {"id": 1, "first_name": "Alice", "last_name": "DURAND", "email": "alice@example.com"},
            {"id": 2, "first_name": "Bob", "last_name": "DURAND", "email": "bob@example.com"},
            {"id": 3, "first_name": "Carl", "last_name": "SANS", "email": "pas-une-adresse"},
        ]
        res = EmailDispatchService.dispatch_emails(OutgoingEmail(subject="Rappel {first_name}", body="Bonjour", add_signature=False),
            recipients=recipients, competition_id=7, author="coach@alj.example")
        self.assertEqual((res["status"], res["log_notice"]), ("partial", None))
        (entry,) = email_log.current_store().entries
        self.assertEqual((entry["kind"], entry["author"], entry["competition_ids"], entry["member_ids"]),
                         ("competition_email", "coach@alj.example", [7], [1, 2]))
        self.assertEqual(entry["subject"], "Rappel Alice")
        self.assertEqual([(r["member_id"], r["email"], r["status"]) for r in entry["recipients"]],
                         [(1, "alice@example.com", "sent"), (2, "bob@example.com", "failed")])
        self.assertNotIn("550", entry["recipients"][1]["error"])  # the mailer's reason stays in the logs

    @patch("infrastructure.mail.sender.EmailSender.send_email", side_effect=MailError("down"))
    def test_dispatch_all_failed_is_recorded(self, _send):
        with self.assertRaises(UpstreamUnavailable):
            EmailDispatchService.dispatch_emails(OutgoingEmail(subject="Info", body="Bonjour", add_signature=False),
                recipients=[{"id": 1, "email": "a@example.com"}])
        (entry,) = email_log.current_store().entries
        self.assertEqual((entry["kind"], [r["status"] for r in entry["recipients"]]), ("member_email", ["failed"]))

    @patch("infrastructure.mail.sender.EmailSender.send_email")
    def test_dispatch_log_down_still_sent(self, _send):
        email_log.current_store().failing = True
        res = EmailDispatchService.dispatch_emails(OutgoingEmail(subject="Info", body="Bonjour", add_signature=False),
            recipients=[{"id": 1, "email": "a@example.com"}])
        self.assertEqual((res["status"], res["sent_count"], res["log_notice"]), ("success", 1, email_log.NOT_RECORDED))

    def test_fastapi_templates_and_status_endpoints(self):
        """Teste les route handlers FastAPI /api/email-templates et /api/email-status."""
        # 1. Templates
        res_t = get_email_templates()
        self.assertEqual(res_t.status, "success")
        template_names = [t.name for t in res_t.templates]
        self.assertIn("Compétition - 1er Inscription", template_names)
        self.assertIn("Compétition - relance", template_names)

        # 2. Email Status
        res_st = get_email_status()
        self.assertEqual(res_st.status, "success")
        self.assertIn(res_st.mode, ("gmail_oauth2", "smtp", "none"))

    def test_email_status_modes(self):
        """Gmail API first, then SMTP; nothing configured answers mode "none" and no sender."""
        gmail = {"GMAIL_USER_EMAIL": "club@example.org", "GMAIL_CLIENT_ID": "id", "GMAIL_REFRESH_TOKEN": "token"}
        smtp = {"SMTP_HOST": "smtp.example.org", "SMTP_USER": "relay@example.org", "SMTP_PASSWORD": "pw"}
        cases = [
            ({**gmail, **smtp}, True, "gmail_oauth2", "club@example.org"),
            (smtp, True, "smtp", "relay@example.org"),
            ({**smtp, "SMTP_PASSWORD": ""}, False, "none", ""),
            ({}, False, "none", ""),
        ]
        for secrets, configured, mode, sender in cases:
            with self.subTest(mode=mode, keys=sorted(secrets)), \
                    patch("api.communications.email.SecretStore.get_secret", side_effect=lambda key, s=secrets: s.get(key, "")):
                status = get_email_status()
                self.assertEqual((status.configured, status.mode, status.sender), (configured, mode, sender))


DISPATCH = "services.communications.email_dispatch"


@patch("infrastructure.mail.sender.EmailSender.send_email")
class TestEmailDispatchInputs(unittest.TestCase):
    """Recipients from member ids, template defaults and the requests refused before any send."""

    def test_recipient_ids_use_the_members_database_then_the_competition_directory(self, mock_send):
        members = {1: {"first_name": "Alice", "last_name": "DURAND", "email_primary": "",
                       "email_secondary": " alice@example.com ", "licence_ffme": None},
                   3: {"first_name": "Carl", "last_name": "SANS", "email_primary": None, "email_secondary": None,
                       "licence_ffme": ""}}
        directory = [{"id": 2, "first_name": "Bob", "last_name": "LEFEVRE", "email_primary": "bob@example.com", "licence_ffme": "222"}]
        with patch(f"{DISPATCH}.MemberRepository.get_users_by_ids", return_value=members), \
                patch(f"{DISPATCH}.member_directory.list_members", return_value=directory):
            res = EmailDispatchService.dispatch_emails(OutgoingEmail(subject="Info", body="Licence {num_licence}", add_signature=False),
                recipient_ids=[1, 2, 3, 4])
        self.assertEqual([(d["id"], d["email"], d["status"]) for d in res["details"]],
                         [(1, "alice@example.com", "sent"), (2, "bob@example.com", "sent"), (3, "", "error")])
        self.assertEqual(mock_send.call_count, 2)
        self.assertEqual(mock_send.call_args.kwargs["body"], "Licence 222")

    def test_template_fills_the_fields_left_empty(self, mock_send):
        template = {"name": "Relance Compétition", "subject": "Relance {first_name}", "body": "Bonjour",
                    "sender_email": "bureau@example.org", "sender_name": "Bureau"}
        with patch.object(EmailDispatchService, "list_templates", return_value=[template]):
            message = OutgoingEmail(template_name="relance competition", body="Message propre", add_signature=False)
            EmailDispatchService.dispatch_emails(message, recipients=[{"first_name": "Alice", "email": "a@example.com"}])
        sent = mock_send.call_args.kwargs
        self.assertEqual((sent["subject"], sent["body"]), ("Relance Alice", "Message propre"))
        self.assertEqual((sent["from_email"], sent["from_name"]), ("bureau@example.org", "Bureau"))

    def test_member_e_mail_fills_group_season_and_amount(self, mock_send):
        recipient = {"first_name": "alice", "email": "a@example.com", "tarif": "Ados", "season": "2026-2027", "amount": "195.5"}
        EmailDispatchService.dispatch_emails(OutgoingEmail(subject="Rappel", body="{tarif} {season} : {amount} €", add_signature=False),
            recipients=[recipient])
        self.assertEqual(mock_send.call_args.kwargs["body"], "Ados 2026-2027 : 195,50 €")

    def test_shipped_competition_templates_leave_no_raw_token(self, mock_send):
        competition = {"id": 7, "nom": "Coupe", "id_ffme": "42", "date_competition": "2026-11-15", "prix": 15.0, "whatsapp_link": ""}
        for _name, subject, body, *_sender in _COMPETITION_EMAIL_TEMPLATES:
            with self.subTest(template=_name), patch(f"{DISPATCH}.competitions.get_competition_doc", return_value=competition):
                EmailDispatchService.dispatch_emails(OutgoingEmail(subject=subject, body=body, add_signature=False),
                    competition_id=7, recipients=[{"first_name": "alice", "email": "a@example.com"}])
                sent = mock_send.call_args.kwargs
                self.assertNotRegex(sent["subject"] + sent["body"] + sent["html_body"], r"\{[^{}<>\"\n]+\}")
                self.assertNotIn("WhatsApp", sent["body"])

    def test_unknown_template_and_no_subject_is_refused(self, mock_send):
        with patch.object(EmailDispatchService, "list_templates", return_value=[]), self.assertRaises(InvalidRequest):
            EmailDispatchService.dispatch_emails(OutgoingEmail(template_name="Absent", body="Bonjour"),
                recipients=[{"email": "a@example.com"}])
        mock_send.assert_not_called()

    def test_no_recipient_with_an_address_is_refused(self, mock_send):
        with self.assertRaises(InvalidRequest):
            EmailDispatchService.dispatch_emails(OutgoingEmail(subject="Info", body="Bonjour"),
                recipients=[{"email": "sans-arobase"}])
        mock_send.assert_not_called()

    def test_unknown_competition_gives_no_variables(self, mock_send):
        with patch(f"{DISPATCH}.competitions.get_competition_doc", return_value=None):
            EmailDispatchService.dispatch_emails(OutgoingEmail(subject="Info", body="[{name_competition}]", add_signature=False),
                competition_id=99, recipients=[{"email": "a@example.com"}])
        self.assertEqual(mock_send.call_args.kwargs["body"], "[]")


@patch("infrastructure.mail.sender.EmailSender.send_email")
class TestCompetitorPrice(unittest.TestCase):
    """{montant_competition} is the price of each recipient's category, read from the stored competition."""

    COMPETITION = {
        "id": 7, "nom": "Coupe", "date_competition": "2026-10-03", "prix": 15.0, "prix_categories": {"SENIOR": 25.5},
        "participants": [{"adherent_id": 1, "categorie": "SENIOR"}, {"adherent_id": 2, "categorie": "U13"},
                         {"adherent_id": 3, "categorie": ""}],
    }

    def sent_amounts(self, mock_send, recipients, competition=COMPETITION):
        """{address: price written in the subject, the text and the HTML part} of one send."""
        message = OutgoingEmail(subject="{montant_competition}", body="Prix : {montant_competition} €", add_signature=False)
        with patch(f"{DISPATCH}.competitions.get_competition_doc", return_value=competition):
            EmailDispatchService.dispatch_emails(message, recipients=recipients, competition_id=7)
        amounts = {}
        for call in mock_send.call_args_list:
            sent = call.kwargs
            self.assertEqual(sent["body"], f"Prix : {sent['subject']} €")
            self.assertIn(sent["body"], sent["html_body"])
            amounts[sent["to_email"]] = sent["subject"]
        return amounts

    def test_each_recipient_gets_the_price_of_their_category(self, mock_send):
        recipients = [{"id": 1, "email": "senior@example.com"}, {"id": 2, "email": "u13@example.com"}]
        self.assertEqual(self.sent_amounts(mock_send, recipients), {"senior@example.com": "25,50", "u13@example.com": "15"})

    def test_default_price_without_a_category_or_out_of_the_list(self, mock_send):
        recipients = [{"id": 3, "email": "no-category@example.com"}, {"id": 99, "email": "not-listed@example.com"},
                      {"id": None, "email": "no-id@example.com"}]
        competition = {**self.COMPETITION, "participants": [*self.COMPETITION["participants"],
                                                            {"adherent_id": None, "categorie": "SENIOR"}]}
        self.assertEqual(self.sent_amounts(mock_send, recipients, competition),
                         {"no-category@example.com": "15", "not-listed@example.com": "15", "no-id@example.com": "15"})

    def test_category_of_the_request_is_ignored(self, mock_send):
        recipients = [{"id": 2, "email": "u13@example.com", "categorie": "SENIOR"}]
        self.assertEqual(self.sent_amounts(mock_send, recipients), {"u13@example.com": "15"})

    def test_single_price_competition(self, mock_send):
        competition = {key: value for key, value in self.COMPETITION.items() if key != "prix_categories"}
        recipients = [{"id": 1, "email": "senior@example.com"}, {"id": 2, "email": "u13@example.com"}]
        self.assertEqual(self.sent_amounts(mock_send, recipients, competition), {"senior@example.com": "15", "u13@example.com": "15"})


class TestKnownMemberEmails(unittest.TestCase):
    """Addresses a coach may write to: the members database and the competition directory, lower-cased."""

    def test_members_and_directory_are_merged(self):
        with patch(f"{DISPATCH}.MemberRepository.list_contact_emails", return_value={"alice@example.com"}), \
                patch(f"{DISPATCH}.member_directory.list_members", return_value=[{"email_primary": " Bob@Example.com "}, {}]):
            self.assertEqual(EmailDispatchService.known_member_emails(), {"alice@example.com", "bob@example.com"})

    def test_directory_down_keeps_the_members_database(self):
        with patch(f"{DISPATCH}.MemberRepository.list_contact_emails", return_value={"alice@example.com"}), \
                patch(f"{DISPATCH}.member_directory.list_members", side_effect=ConnectionError("Firestore down")):
            self.assertEqual(EmailDispatchService.known_member_emails(), {"alice@example.com"})


if __name__ == "__main__":
    unittest.main()
