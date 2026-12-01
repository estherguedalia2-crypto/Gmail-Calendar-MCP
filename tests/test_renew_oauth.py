import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from gmail_calendar.files import read_private_json
from gmail_calendar.renew_oauth import AUTH_ENDPOINT, DEMO_SCOPES, TOKEN_ENDPOINT, renew, save_grant

CLIENT = {"installed": {"auth_uri": AUTH_ENDPOINT, "token_uri": TOKEN_ENDPOINT,
                        "client_id": "fixture-client", "client_secret": "fixture-secret"}}
ACCOUNT = "fixture@example.invalid"
RESPONSE = {"scope": " ".join(DEMO_SCOPES), "token_type": "Bearer", "access_token": "fixture-access",
            "refresh_token": "fixture-refresh", "expires_in": 3600}


class RenewalTests(unittest.TestCase):
    def test_consent_and_exchange_are_approved_separately(self):
        with (
            patch("gmail_calendar.renew_oauth.read_private_json", return_value=CLIENT),
            patch("gmail_calendar.renew_oauth.approved") as approve,
            patch("gmail_calendar.renew_oauth.capture_code", return_value=("fixture-code", "redirect")) as capture,
            patch("gmail_calendar.renew_oauth.refresh", return_value=RESPONSE) as exchange,
            patch("gmail_calendar.renew_oauth.save_grant") as save,
        ):
            approve.return_value = False
            self.assertEqual(renew(ACCOUNT, Path("/unused"), Mock()), "approval_required")
            capture.assert_not_called()
            exchange.assert_not_called()
            approve.side_effect = [True, False, True, True]
            self.assertEqual(renew(ACCOUNT, Path("/unused"), Mock()), "approval_required")
            exchange.assert_not_called()
            save.assert_not_called()
            self.assertEqual(renew(ACCOUNT, Path("/unused"), Mock()), "oauth_grant_renewed")
            exchange.assert_called_once()
            save.assert_called_once()
            self.assertEqual(save.call_args.args[1]["scopes"], list(DEMO_SCOPES))

    def test_save_replaces_private_file_and_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory).resolve() / "token.json"
            save_grant(path, {"token": "first"})
            save_grant(path, {"token": "second"})
            self.assertEqual(read_private_json(path), {"token": "second"})
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            other = path.with_name("link.json")
            os.symlink(path, other)
            with self.assertRaises(OSError):
                save_grant(other, {"token": "unexpected"})
            self.assertEqual(read_private_json(path), {"token": "second"})
