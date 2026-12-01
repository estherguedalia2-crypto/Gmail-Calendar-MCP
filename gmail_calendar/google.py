import base64
import json
import ssl
from email.message import EmailMessage
from urllib.parse import urlencode
from urllib.request import (
    HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener,
)

import certifi

SCOPES = (
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/calendar.events.owned",
    "https://www.googleapis.com/auth/calendar.freebusy",
)


EFFECTS = {
    "search_emails": "Search Gmail and display matching IDs in the local terminal.",
    "read_email": "Read one email and display its plain text in the local terminal.",
    "create_draft": "Save an unsent Gmail draft.",
    "list_events": "Read primary calendar events and display them in the local terminal.",
    "find_free_slots": "Read primary calendar busy intervals and display free windows.",
    "create_event": "Create a primary calendar event without attendees or notifications.",
}


def wire_request(tool, method, url, params):
    context = params
    if method == "GET":
        url += "?" + urlencode(params)
        body = None
    elif tool == "create_draft":
        message = EmailMessage()
        message["To"] = params["to"]
        message["Subject"] = params["subject"]
        message.set_content(params["body"])
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
        body = json.dumps({"message": {"raw": raw}})
        context = params
    elif tool == "find_free_slots":
        context = {"durationMinutes": params["durationMinutes"]}
        body = json.dumps({key: value for key, value in params.items() if key not in context})
    else:
        body = json.dumps(params, ensure_ascii=True)

    return {
        "tool": tool, "method": method, "url": url, "body": body,
        "context": context, "expected_effect": EFFECTS[tool],
    }


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def google_https_opener():
    context = ssl.create_default_context(cafile=certifi.where())
    return build_opener(ProxyHandler({}), NoRedirect(), HTTPSHandler(context=context))


class GoogleTransport:
    """Bearer-only HTTPS adapter. OAuth provisioning and refresh are separate actions."""

    def __init__(self, access_token):
        if not access_token or any(not (33 <= ord(c) <= 126) for c in access_token):
            raise ValueError("Invalid access token")
        self._token = access_token
        self._opener = google_https_opener()

    def execute(self, action):
        body = action["body"]
        request = Request(
            action["url"], method=action["method"],
            data=None if body is None else body.encode("ascii"),
            headers={"Authorization": "Bearer " + self._token,
                     "Content-Type": "application/json"},
        )
        with self._opener.open(request, timeout=15) as response:
            payload = response.read(2_000_001)
            if len(payload) > 2_000_000:
                raise ValueError("Response too large")
            result = json.loads(payload)
            if type(result) is not dict:
                raise ValueError("Invalid Google response")
            return result
