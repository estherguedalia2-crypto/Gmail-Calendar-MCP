import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gmail_calendar.demo_handoff import MAX_ENVELOPE_BYTES, StagingService
from gmail_calendar.files import Audit
from gmail_calendar.live_demo import run
from gmail_calendar.requests import WRITE_LABEL_LIMIT, WRITE_TEXT_LIMIT

from test_live_demo import DRAFT, EVENT


class HandoffLimitsTests(unittest.TestCase):
    def test_valid_ascii_and_unicode_limits_round_trip_to_operator(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            staging = StagingService(None, None, Audit(state / "staging.jsonl"))
            for tool, fixture, label, content in (
                ("create_draft", DRAFT, "subject", "body"),
                ("create_event", EVENT, "title", "description"),
            ):
                for character in ("a", "א", "😀", "\\"):
                    with self.subTest(tool=tool, character=character):
                        arguments = {**fixture, label: character * WRITE_LABEL_LIMIT,
                                     content: character * WRITE_TEXT_LIMIT}
                        staged = staging.dispatch(tool, arguments)
                        self.assertEqual(staged["status"], "operator_review_required")
                        handoff = staged["handoff"].encode("ascii")
                        self.assertLessEqual(len(handoff), MAX_ENVELOPE_BYTES)
                        self.assertEqual(json.loads(handoff)["arguments"], arguments)
                        with patch("gmail_calendar.live_demo.OperatorTerminal.authorize", return_value=None):
                            self.assertEqual(run(handoff, "fixture@example.invalid", state / "unused", state),
                                             "approval_required")
                        for field in (label, content):
                            oversized = {**arguments, field: arguments[field] + character}
                            self.assertEqual(staging.dispatch(tool, oversized)["status"], "invalid_input")

    def test_operator_enforces_byte_limit_before_claim(self):
        payload = "😀" * (MAX_ENVELOPE_BYTES // 4 + 1)
        with patch("gmail_calendar.live_demo.claim") as claim:
            self.assertEqual(run(payload, "fixture@example.invalid", Path("/unused"), Path("/unused")),
                             "invalid_input")
            claim.assert_not_called()


    def test_excessively_nested_handoff_is_rejected_before_claim(self):
        with patch("gmail_calendar.live_demo.claim") as claim:
            payload = "[" * 10_000 + "]" * 10_000
            self.assertEqual(run(payload, "fixture@example.invalid", Path("/unused"), Path("/unused")),
                             "invalid_input")
            claim.assert_not_called()
