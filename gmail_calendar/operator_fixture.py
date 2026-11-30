"""Private stdio helper for the operator's offline native approval broker."""

import base64
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
from uuid import UUID

# The broker starts this file by absolute path with Python's isolated mode.
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gmail_calendar.google import wire_request
from gmail_calendar.requests import BUILDERS, ZONE, list_events_at
from gmail_calendar.results import private_result


def encode(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2).encode("ascii")


def prepare(envelope):
    if type(envelope) is not dict or set(envelope) != {"tool", "arguments", "request_id"}:
        raise ValueError
    name, inputs, request_id = (envelope[key] for key in ("tool", "arguments", "request_id"))
    if (type(name) is not str or name not in BUILDERS or type(inputs) is not dict
            or type(request_id) is not str or str(UUID(request_id)) != request_id):
        raise ValueError
    builder = BUILDERS[name]
    if name == "list_events":
        if set(inputs) != {"days_ahead"}:
            raise ValueError
        parts = list_events_at(inputs["days_ahead"], datetime(2026, 11, 25, tzinfo=ZONE))
    else:
        parts = builder(**inputs)
    action = wire_request(name, *parts)
    preview = encode({
        "request_id": request_id,
        "method": action["method"],
        "url": action["url"],
        "body": action["body"],
    })
    return action, preview


class FictionalGoogleTransport:
    """Return Google-shaped fixture data without opening a connection."""

    def execute(self, action):
        tool = action["tool"]
        hidden = "FICTIONAL_UNDISCLOSED"
        starts = "2026-11-25T11:00:00+02:00"
        ends = "2026-11-25T12:00:00+02:00"
        if tool == "search_emails":
            return {"messages": [{"id": "fictional-id", "threadId": hidden}]}
        if tool == "read_email":
            return {"payload": {
                "mimeType": "text/plain",
                "headers": [{"name": "Subject", "value": "Fictional greeting"},
                            {"name": "Bcc", "value": hidden}],
                "body": {"data": base64.urlsafe_b64encode(b"Hello from the offline inbox.").decode()},
            }}
        if tool == "list_events":
            return {"items": [{"summary": "Fictional event", "description": hidden,
                               "start": {"dateTime": starts}, "end": {"dateTime": ends}}]}
        if tool == "find_free_slots":
            return {"calendars": {"primary": {"busy": [{"start": starts, "end": ends}]}}}
        if tool in {"create_draft", "create_event"}:
            return {"id": hidden}
        raise ValueError


def run(envelope, mode):
    action, preview = prepare(envelope)
    if mode == ["preview"]:
        return preview
    if mode != ["execute", hashlib.sha256(preview).hexdigest()]:
        raise ValueError
    result = private_result(action, FictionalGoogleTransport().execute(action))
    return encode(result if result is not None else {"status": "mock_succeeded"})


def main():
    try:
        payload = sys.stdin.buffer.read(4097)
        if len(payload) > 4096:
            return 1
        output = run(json.loads(payload), sys.argv[1:])
    except (TypeError, ValueError, KeyError, OverflowError, OSError):
        return 1
    sys.stdout.buffer.write(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
