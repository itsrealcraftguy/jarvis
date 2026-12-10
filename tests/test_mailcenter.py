import tempfile, time, unittest
from pathlib import Path
from unittest import mock
from jarvis.core import state


def M(i, frm, subj, labels=("INBOX",), days=1, unsub=False, snippet=""):
    h = [{"name": "From", "value": frm}, {"name": "Subject", "value": subj}]
    if unsub: h.append({"name": "List-Unsubscribe", "value": "<mailto:x@y>"})
    return {"id": i, "labelIds": list(labels), "snippet": snippet, "internalDate": str(int((time.time() - days * 86400) * 1000)), "payload": {"headers": h}}


class MailCenter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.old = state.F; state.F = Path(self.tmp.name) / "s.json"
        from jarvis.integrations import mailcenter; self.MC = mailcenter

    def tearDown(self):
        state.F = self.old; self.tmp.cleanup()

    def msgs(self):
        return [M("1", "Amazon <versand@amazon.de>", "Ihre Bestellung wurde versendet"),
                M("2", "Shop <news@shop.de>", "Black Friday Deals", labels=("INBOX", "CATEGORY_PROMOTIONS"), days=10, unsub=True),
                M("3", "Shop <news@shop.de>", "Neue Angebote", labels=("INBOX", "UNREAD", "CATEGORY_PROMOTIONS"), days=12, unsub=True),
                M("4", "PayPal Service <alert@paypa1-secure.xyz>", "Ihr Konto wurde gesperrt", snippet="Bestätigen Sie sofort Ihre Daten"),
                M("5", "Google <no-reply@accounts.google.com>", "Neue Anmeldung auf Ihrem Konto"),
                M("6", "Stadtwerke <rechnung@stadtwerke.de>", "Ihre Rechnung Dezember"),
                M("7", "Freund <max@example.org>", "Treffen morgen?"),
                M("8", "EduPage <noreply@edupage.org>", "Neue Hausaufgabe Mathe")]

    def test_plan(self):
        p = self.MC.plan(self.msgs())
        L = p["label"]
        self.assertEqual(L["Bestellungen"], ["1"]); self.assertEqual(L["Verdacht"], ["4"]); self.assertEqual(L["Konten"], ["5"])
        self.assertEqual(L["Rechnungen"], ["6"]); self.assertEqual(L["Schule"], ["8"]); self.assertEqual(sorted(L["Newsletter"]), ["2", "3"])
        self.assertEqual(p["archive"], ["2"])                                  # nur gelesen + aelter als 7 Tage
        self.assertNotIn("4", p["archive"]); self.assertNotIn("7", sum(L.values(), []))
        txt = self.MC.preview_text(p)
        self.assertIn("Phishing-Verdacht", txt); self.assertIn("Archivieren: 1", txt)

    def test_apply_needs_permission_and_undo(self):
        p = self.MC.plan(self.msgs())
        with mock.patch.object(self.MC, "can_modify", return_value=False):
            self.assertIn("Google neu anmelden", self.MC.apply(p))
        g = mock.MagicMock()
        g.users().labels().list().execute.return_value = {"labels": []}
        g.users().labels().create().execute.side_effect = lambda: {"id": "L" + str(g.users().labels().create().execute.call_count)}
        from jarvis.integrations import google
        with mock.patch.object(self.MC, "can_modify", return_value=True), mock.patch.object(google, "gm", return_value=g):
            out = self.MC.apply(p)
            self.assertIn("einsortiert", out); self.assertIn("1 archiviert", out)
            bodies = [c.kwargs["body"] for c in g.users().messages().batchModify.call_args_list]
            self.assertTrue(any(b.get("removeLabelIds") == ["INBOX"] and b["ids"] == ["2"] for b in bodies))
            self.assertFalse(any("delete" in str(c) for c in g.mock_calls if "messages().delete" in str(c)))
            g.users().messages().batchModify.reset_mock()
            self.assertIn("Rückgängig gemacht", self.MC.undo())
            bodies = [c.kwargs["body"] for c in g.users().messages().batchModify.call_args_list]
            self.assertTrue(any(b.get("addLabelIds") == ["INBOX"] and b["ids"] == ["2"] for b in bodies))
            self.assertIn("keine Sortierung", self.MC.undo())

    def test_routes(self):
        from jarvis.core import router as r
        self.assertEqual(r.route("sortier meine mails", "whatsapp"), ("mailcenter", "plan"))
        self.assertEqual(r.route("räum mein postfach auf", "whatsapp"), ("mailcenter", "plan"))
        self.assertEqual(r.route("sortierung rückgängig", "whatsapp"), ("mailcenter", "undo"))
        self.assertEqual(r.route("welche newsletter bekomme ich", "whatsapp"), ("mailcenter", "newsletter"))
        self.assertEqual(r.route("was gibt's neues in meinen mails", "whatsapp"), ("mailsort",))
