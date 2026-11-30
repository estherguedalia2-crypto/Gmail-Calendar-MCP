import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gmail_calendar.files import PROJECT
from gmail_calendar.operator_fixture import FictionalGoogleTransport, run
from gmail_calendar.requests import BUILDERS


REQUEST_ID = "771e1ec5-0fe3-4532-b629-8ed2f8d1426f"
FIXTURES = {
    "search_emails": {"query": "fictional mail", "max_results": 5},
    "read_email": {"message_id": "fictional-id"},
    "create_draft": {"to": "reader@example.invalid", "subject": "Fictional draft",
                     "body": "Fictional message body."},
    "list_events": {"days_ahead": 5},
    "find_free_slots": {"date": "2026-11-25", "duration_minutes": 30},
    "create_event": {"title": "Fictional event", "start": "2026-11-25T11:00:00+02:00",
                     "end": "2026-11-25T12:00:00+02:00", "description": ""},
}


def request(tool):
    return {"tool": tool, "request_id": REQUEST_ID, "arguments": FIXTURES[tool].copy()}


class OperatorFixtureTests(unittest.TestCase):
    def test_all_six_google_fixtures_project_only_allowed_fields(self):
        expected = {
            "search_emails": ("GET", "/messages?", {"message_ids", "more_results"}),
            "read_email": ("GET", "/messages/fictional-id?", {"headers", "plain_text"}),
            "create_draft": ("POST", "/drafts?fields=id", {"status"}),
            "list_events": ("GET", "/primary/events?", {"events", "more_results"}),
            "find_free_slots": ("POST", "/freeBusy", {"free_windows"}),
            "create_event": ("POST", "/primary/events?sendUpdates=none", {"status"}),
        }
        self.assertEqual(expected.keys(), BUILDERS.keys())
        with patch("urllib.request.OpenerDirector.open",
                   side_effect=AssertionError("Google HTTPS is disabled")):
            for tool, (method, path, keys) in expected.items():
                with self.subTest(tool=tool):
                    preview = run(request(tool), ["preview"])
                    action = json.loads(preview)
                    self.assertEqual(action["request_id"], REQUEST_ID)
                    self.assertEqual(action["method"], method)
                    self.assertIn(path, action["url"])
                    output = run(request(tool), ["execute", hashlib.sha256(preview).hexdigest()])
                    self.assertNotIn(b"FICTIONAL_UNDISCLOSED", output)
                    self.assertEqual(json.loads(output).keys(), keys)

    def test_preview_and_mismatched_preview_digest_never_execute(self):
        original = request("create_draft")
        with patch.object(FictionalGoogleTransport, "execute") as execute:
            preview = run(original, ["preview"])
            digest = hashlib.sha256(preview).hexdigest()
            original["arguments"]["body"] = "Changed after review"
            with self.assertRaises(ValueError):
                run(original, ["execute", digest])
            execute.assert_not_called()

    @unittest.skipUnless((PROJECT / "build/approval-broker").is_file(), "build native broker first")
    def test_native_fixture_preview_is_ready_and_audit_failure_prevents_review(self):
        with tempfile.TemporaryDirectory(dir=PROJECT) as path:
            state = Path(path)
            audit = state / "broker-audit.jsonl"
            audit.symlink_to(state / "missing")
            command = [PROJECT / "build/approval-broker", "--google-fixtures", sys.executable]
            payload = json.dumps(request("list_events"), sort_keys=True,
                                 separators=(",", ":")).encode("ascii")

            def submit():
                return subprocess.run(command, input=payload, cwd=state, capture_output=True,
                                      check=True, timeout=10).stdout

            self.assertEqual(submit(), b"audit_unavailable\n")
            self.assertTrue((state / f"request-{REQUEST_ID}").is_file())
            audit.unlink()
            self.assertEqual(submit(), b"request_replayed\n")
            row = json.loads(audit.read_text())
            self.assertEqual(row["request_id"], REQUEST_ID)
            self.assertEqual(row["result"], "request_replayed")
