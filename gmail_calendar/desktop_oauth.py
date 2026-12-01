"""Read the Lesson 06 authorized-user grant and refresh only with local approval."""

import json
import time
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request

from .approval import Terminal
from .files import read_private_json
from .google import GoogleTransport, google_https_opener

TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"


def check_grant(scopes, required):
    if type(scopes) is not list or sorted(scopes, key=str) != sorted(required):
        raise ValueError("Unexpected OAuth scopes")


class RefreshFailure(Exception):
    """A fixed, safe outcome code for an unsuccessful refresh."""


def read_response(response):
    payload = response.read(16385)
    if len(payload) > 16384:
        raise RefreshFailure("oauth_refresh_response_invalid")
    try:
        result = json.loads(payload)
    except (ValueError, UnicodeError):
        raise RefreshFailure("oauth_refresh_response_invalid") from None
    if type(result) is not dict:
        raise RefreshFailure("oauth_refresh_response_invalid")
    return result


def refresh(fields):
    request = Request(
        TOKEN_ENDPOINT, data=urlencode(fields).encode("ascii"), method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with google_https_opener().open(request, timeout=15) as response:
            return read_response(response)
    except HTTPError as error:
        code = "oauth_refresh_http_rejected"
        with error:
            if error.code in (400, 401):
                try:
                    reason = read_response(error).get("error")
                except RefreshFailure:
                    reason = None
                code = {
                    "invalid_grant": "oauth_refresh_grant_rejected",
                    "invalid_client": "oauth_refresh_client_rejected",
                    "unauthorized_client": "oauth_refresh_client_rejected",
                    "invalid_scope": "oauth_refresh_scope_rejected",
                }.get(reason, code) if isinstance(reason, str) else code
        raise RefreshFailure(code) from None


def refreshed_transport(result, requested_scope, required):
    # RFC 6749 §5.1 allows omission when the granted scope equals the request.
    scope = result.get("scope", requested_scope)
    if not isinstance(scope, str):
        raise RefreshFailure("oauth_refresh_response_invalid")
    try:
        check_grant(scope.split(), required)
    except ValueError:
        raise RefreshFailure("oauth_refresh_scope_mismatch") from None
    token_type = result.get("token_type")
    token = result.get("access_token")
    if not isinstance(token_type, str) or token_type.lower() != "bearer" or not isinstance(token, str):
        raise RefreshFailure("oauth_refresh_response_invalid")
    try:
        return GoogleTransport(token)
    except ValueError:
        raise RefreshFailure("oauth_refresh_response_invalid") from None


def prepare_transport(path, account, request_id, scopes, audit):
    try:
        saved = read_private_json(path)
        check_grant(saved["scopes"], scopes)
        if saved.get("universe_domain", "googleapis.com") != "googleapis.com":
            raise ValueError
        if saved.get("account") and saved["account"] != account:
            raise ValueError
        expiry = datetime.fromisoformat(saved["expiry"])
        if expiry.tzinfo is None:
            raise ValueError
        if expiry > datetime.now(timezone.utc) + timedelta(minutes=2):
            return GoogleTransport(saved["token"]), None
        fields = {
            "grant_type": "refresh_token", "client_id": saved["client_id"],
            "client_secret": saved["client_secret"], "refresh_token": saved["refresh_token"],
            "scope": " ".join(scopes),
        }
        if any(type(value) is not str or not value for value in fields.values()):
            raise ValueError
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None, "oauth_grant_unavailable"

    operation = "oauth_refresh"
    action = {
        "tool": operation, "method": "POST", "url": TOKEN_ENDPOINT,
        "account": account, "request_id": request_id,
        "parameters": {**dict.fromkeys(fields, "[redacted]"),
                       "grant_type": fields["grant_type"], "scope": fields["scope"]},
        "expected_effect": "Obtain a new access token for this invocation only.",
    }
    try:
        audit.record(operation, "pending", "awaiting_approval")
        approval = Terminal().authorize(action)
        if approval is None or not approval.consume(action):
            audit.record(operation, "denied", "no_valid_approval")
            return None, "approval_required"
        audit.record(operation, "approved", "execution_pending")
        if time.monotonic() >= approval.deadline:
            audit.record(operation, "denied", "approval_expired_before_execution")
            return None, "approval_required"
        try:
            transport = refreshed_transport(refresh(fields), fields["scope"], scopes)
        except RefreshFailure as failure:
            code = str(failure)
        except (URLError, OSError):
            code = "oauth_refresh_transport_failed"
        except Exception:
            code = "oauth_refresh_internal_error"
        else:
            code = None
        if code is not None:
            audit.record(operation, "approved", code)
            return None, code
        audit.record(operation, "approved", "succeeded")
    except OSError:
        return None, "audit_unavailable"
    return transport, None
