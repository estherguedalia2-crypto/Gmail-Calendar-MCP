"""Validate and stage the two permitted live demo operations."""

import json
from uuid import uuid4

from .files import Audit
from .google import wire_request
from .requests import BUILDERS, WRITE_LABEL_LIMIT, WRITE_TEXT_LIMIT
from .service import Service

# These constants are independent of the request builders.
WRITE_ENDPOINTS = {
    "create_draft": ("POST", "https://gmail.googleapis.com/gmail/v1/users/me/drafts?fields=id"),
    "create_event": ("POST", "https://www.googleapis.com/calendar/v3/calendars/primary/events?sendUpdates=none&fields=id"),
}
DEMO_SCOPES = (
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/calendar.events.owned",
)
# ensure_ascii may encode one Unicode character as two six-byte surrogate
# escapes. The margin covers fixed fields, the address, timestamps and UUID.
MAX_ENVELOPE_BYTES = (WRITE_LABEL_LIMIT + WRITE_TEXT_LIMIT) * 12 + 1024


def checked_action(tool, arguments):
    if tool not in WRITE_ENDPOINTS:
        raise ValueError("Unsupported demo write")
    action = wire_request(tool, *BUILDERS[tool](**arguments))
    if (action["method"], action["url"]) != WRITE_ENDPOINTS[tool]:
        raise ValueError("Unexpected method or endpoint")
    return action


class StagingService(Service):
    def _dispatch(self, tool, inputs):
        if tool not in WRITE_ENDPOINTS:
            return super()._dispatch(tool, inputs)
        request_id = str(uuid4())
        envelope = {"tool": tool, "arguments": inputs, "request_id": request_id}
        try:
            checked_action(tool, inputs)
            handoff = json.dumps(envelope, ensure_ascii=True, separators=(",", ":"))
            if len(handoff) > MAX_ENVELOPE_BYTES:
                raise ValueError
        except (ValueError, TypeError, OverflowError):
            self._record(tool, "not_requested", "invalid_input")
            return {"status": "invalid_input"}
        try:
            Audit(self.audit.path, request_id).record(tool, "not_requested", "staged")
        except OSError:
            return {"status": "audit_unavailable"}
        return {"status": "operator_review_required", "request_id": request_id, "handoff": handoff}
