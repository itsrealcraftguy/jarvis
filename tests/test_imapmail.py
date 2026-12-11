import os, stat, unittest
from unittest.mock import MagicMock, patch

from jarvis.integrations import imapmail as I


class ImapTest(unittest.TestCase):
    def setUp(self):
        try: I.F.unlink()
        except OSError: pass

    def test_hosts_and_save_perms(self):
        self.assertEqual(I.host_for("x@outlook.com"), "outlook.office365.com"); self.assertEqual(I.host_for("x@posteo.de"), "posteo.de")
        self.assertIsNone(I.host_for("x@firma.example"))
        I._save([{"label": "GMX", "user": "a@example.org", "host": "imap.example.org", "password": "geheim"}])
        self.assertEqual(stat.S_IMODE(os.stat(I.F).st_mode), 0o600)
        self.assertEqual(I.accounts()[0]["label"], "GMX")

    def test_unread_readonly(self):
        M = MagicMock()
        M.search.return_value = ("OK", [b"1 2"])
        M.fetch.return_value = ("OK", [(b"1", b"From: =?utf-8?q?M=C3=BCller?= <m@x.de>\r\nSubject: Rechnung\r\nDate: Thu, 10 Dec 2026 10:00:00 +0100\r\n\r\n")])
        with patch.object(I.imaplib, "IMAP4_SSL", return_value=M):
            out = I.unread({"label": "GMX", "user": "u", "host": "h", "password": "p"})
        M.select.assert_called_with("INBOX", readonly=True)
        self.assertIn("BODY.PEEK", M.fetch.call_args[0][1])
        self.assertEqual(out[0]["from"], "Müller"); self.assertEqual(out[0]["subject"], "Rechnung")

    def test_errors_do_not_leak(self):
        I._save([{"label": "X", "user": "u", "host": "h", "password": "p"}])
        with patch.object(I.imaplib, "IMAP4_SSL", side_effect=OSError("weg")):
            self.assertEqual(I.all_unread(), [{"account": "X", "error": "OSError"}])


if __name__ == "__main__":
    unittest.main()
