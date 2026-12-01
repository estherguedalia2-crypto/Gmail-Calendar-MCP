import io
import json
import time
import unittest
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from unittest.mock import Mock, patch
from uuid import uuid4

from gmail_calendar.approval import Approval, fingerprint
from gmail_calendar.desktop_oauth import TOKEN_ENDPOINT, prepare_transport
from gmail_calendar.live_demo import DEMO_SCOPES, run

ACCOUNT = "operator@example.invalid"


class DesktopOAuthTests(unittest.TestCase):
    def saved_grant(self, minutes):
        return {
            "token": "fictional-access-token",
            "expiry": (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat(),
            "scopes": list(DEMO_SCOPES),
            "client_id": "fictional-client",
            "client_secret": "fictional-secret",
            "refresh_token": "fictional-refresh-token",
        }

    def test_fresh_grant_needs_no_refresh_and_scope_mismatch_fails_closed(self):
        with (
            patch("gmail_calendar.desktop_oauth.read_private_json", return_value=self.saved_grant(30)) as read,
            patch("gmail_calendar.desktop_oauth.refresh") as refresh,
        ):
            transport, status = prepare_transport("/unused", ACCOUNT, str(uuid4()), DEMO_SCOPES, Mock())
            self.assertIsNotNone(transport)
            self.assertIsNone(status)
            read.return_value["scopes"].append("unexpected")
            self.assertEqual(
                prepare_transport("/unused", ACCOUNT, str(uuid4()), DEMO_SCOPES, Mock()),
                (None, "oauth_grant_unavailable"),
            )
            refresh.assert_not_called()

    def test_refresh_denial_and_audit_failure_prevent_network(self):
        with (
            patch("gmail_calendar.desktop_oauth.read_private_json", return_value=self.saved_grant(-1)),
            patch("gmail_calendar.desktop_oauth.Terminal.authorize", return_value=None),
            patch("gmail_calendar.desktop_oauth.refresh") as refresh,
        ):
            audit = Mock()
            self.assertEqual(prepare_transport("/unused", ACCOUNT, str(uuid4()), DEMO_SCOPES, audit),
                             (None, "approval_required"))
            audit.record.side_effect = OSError
            self.assertEqual(prepare_transport("/unused", ACCOUNT, str(uuid4()), DEMO_SCOPES, audit),
                             (None, "audit_unavailable"))
            refresh.assert_not_called()

    def test_refresh_and_write_require_distinct_approvals(self):
        reviewed = []

        def approve(action):
            reviewed.append(action)
            return Approval(fingerprint(action), time.monotonic() + 30)

        payload = json.dumps({
            "tool": "create_draft", "request_id": str(uuid4()),
            "arguments": {"to": "reader@example.invalid", "subject": "Fictional", "body": "Demo"},
        })
        with (
            patch("gmail_calendar.live_demo.claim"),
            patch("gmail_calendar.live_demo.Audit"),
            patch("gmail_calendar.desktop_oauth.read_private_json", return_value=self.saved_grant(-1)),
            patch("gmail_calendar.desktop_oauth.Terminal.authorize", side_effect=approve),
            patch("gmail_calendar.desktop_oauth.refresh", return_value={
                "access_token": "fictional-new-token",
                "token_type": "Bearer",
            }) as refresh,
            patch("gmail_calendar.desktop_oauth.GoogleTransport") as transport,
        ):
            from pathlib import Path

            transport.return_value.execute.return_value = {"id": "fictional-id"}
            self.assertEqual(run(payload, ACCOUNT, Path("/unused"), Path("/unused"), desktop_oauth=True),
                             "succeeded")
            self.assertEqual([action["tool"] for action in reviewed], ["oauth_refresh", "create_draft"])
            self.assertEqual(reviewed[0]["parameters"]["refresh_token"], "[redacted]")
            refresh.assert_called_once()
            transport.assert_called_once_with("fictional-new-token")
            transport.return_value.execute.assert_called_once_with(reviewed[1])


    def test_refresh_diagnostics_are_specific_and_sanitized(self):
        sensitive = "fixture-secret-that-must-not-be-disclosed"

        def rejected(reason):
            body = json.dumps({"error": reason, "error_description": sensitive}).encode()
            return HTTPError(TOKEN_ENDPOINT, 400, sensitive, {}, io.BytesIO(body))

        cases = (
            (rejected("invalid_grant"), "oauth_refresh_grant_rejected"),
            (rejected("invalid_client"), "oauth_refresh_client_rejected"),
            (rejected("invalid_scope"), "oauth_refresh_scope_rejected"),
            (rejected(sensitive), "oauth_refresh_http_rejected"),
            (URLError(sensitive), "oauth_refresh_transport_failed"),
            (b"invalid JSON", "oauth_refresh_response_invalid"),
            (b'{"access_token":"fictional","token_type":null}', "oauth_refresh_response_invalid"),
            (b'{"scope":null}', "oauth_refresh_response_invalid"),
            (b'{"scope":"unexpected"}', "oauth_refresh_scope_mismatch"),
        )
        for response, expected in cases:
            with (
                self.subTest(expected=expected),
                patch("gmail_calendar.desktop_oauth.read_private_json", return_value=self.saved_grant(-1)),
                patch("gmail_calendar.desktop_oauth.Terminal.authorize", side_effect=lambda action: Approval(
                    fingerprint(action), time.monotonic() + 30,
                )),
                patch("gmail_calendar.desktop_oauth.google_https_opener") as opener,
            ):
                open_request = opener.return_value.open
                if isinstance(response, Exception):
                    open_request.side_effect = response
                else:
                    open_request.return_value = io.BytesIO(response)
                audit = Mock()
                status = prepare_transport("/unused", ACCOUNT, str(uuid4()), DEMO_SCOPES, audit)
                self.assertEqual(status, (None, expected))
                audit.record.assert_called_with("oauth_refresh", "approved", expected)
                self.assertNotIn(sensitive, repr(audit.mock_calls))
                open_request.assert_called_once()
