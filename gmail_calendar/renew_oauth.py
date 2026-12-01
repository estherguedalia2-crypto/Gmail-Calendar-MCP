"""Operator-only desktop OAuth renewal using the existing Lesson 06 client."""

import argparse
import json
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from .approval import Terminal
from .desktop_oauth import TOKEN_ENDPOINT, check_grant, refresh, refreshed_transport
from .files import Audit, check_private, open_private_parent, read_private_json
from .demo_handoff import DEMO_SCOPES
from .oauth_callback import AUTH_ENDPOINT, CALLBACK_PATH, capture_code

def approved(action, audit):
    tool = action["tool"]
    audit.record(tool, "pending", "awaiting_approval")
    approval = Terminal().authorize(action)
    if approval is None or not approval.consume(action):
        audit.record(tool, "denied", "no_valid_approval")
        return False
    audit.record(tool, "approved", "execution_pending")
    if time.monotonic() >= approval.deadline:
        audit.record(tool, "denied", "approval_expired_before_execution")
        return False
    return True


def save_grant(path, grant):
    with open_private_parent(path) as directory:
        try:
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        except FileNotFoundError:
            pass
        else:
            with os.fdopen(fd, "rb") as existing:
                check_private(existing.fileno())
        temporary = ".renew-" + uuid4().hex
        fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW,
                     0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                check_private(file.fileno())
                json.dump(grant, file)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, path.name, src_dir_fd=directory, dst_dir_fd=directory)
            os.fsync(directory)
        finally:
            try:
                os.unlink(temporary, dir_fd=directory)
            except FileNotFoundError:
                pass


def renew(account, directory, audit):
    scope = " ".join(DEMO_SCOPES)
    try:
        client = read_private_json(directory / "credentials.json")["installed"]
        client_id, secret = client["client_id"], client["client_secret"]
        if any(type(value) is not str or not value for value in (client_id, secret)):
            raise ValueError
        if client["auth_uri"] != AUTH_ENDPOINT or client["token_uri"] != TOKEN_ENDPOINT:
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        return "oauth_client_unavailable"

    port = 49152 + secrets.randbelow(16384)
    consent = {
        "tool": "oauth_browser_consent", "method": "GET", "url": AUTH_ENDPOINT,
        "account": account, "scope": scope, "client_id": "[redacted]",
        "redirect": f"http://127.0.0.1:{port}{CALLBACK_PATH}",
        "response_type": "code", "access_type": "offline", "prompt": "consent",
        "code_challenge_method": "S256", "state": "[redacted]", "code_challenge": "[redacted]",
        "expected_effect": "Open browser consent for the displayed account and exact scopes.",
    }
    if not approved(consent, audit):
        return "approval_required"
    verifier = secrets.token_urlsafe(48)
    code, redirect = capture_code(client_id, account, scope, verifier, port)
    if code is None:
        audit.record(consent["tool"], "approved", "callback_unavailable")
        return "oauth_callback_unavailable"
    audit.record(consent["tool"], "approved", "callback_received")
    exchange = {
        "tool": "oauth_code_exchange", "method": "POST", "url": TOKEN_ENDPOINT,
        "account": account, "scope": scope, "redirect_uri": redirect,
        "grant_type": "authorization_code", "client_id": "[redacted]",
        "client_secret": "[redacted]", "code": "[redacted]", "code_verifier": "[redacted]",
        "expected_effect": "Confirm you selected the displayed account in the browser. "
                           "Exchange the code once and replace the private Lesson 06 grant.",
    }
    if not approved(exchange, audit):
        return "approval_required"
    try:
        result = refresh({
            "grant_type": "authorization_code", "code": code, "client_id": client_id,
            "client_secret": secret, "redirect_uri": redirect, "code_verifier": verifier,
        })
        check_grant(result["scope"].split(), DEMO_SCOPES)
        refreshed_transport(result, scope, DEMO_SCOPES)
        expiry = result["expires_in"]
        token = result["refresh_token"]
        if type(expiry) is not int or not 0 < expiry <= 86400 or type(token) is not str or not token:
            raise ValueError
    except Exception:
        audit.record(exchange["tool"], "approved", "oauth_exchange_unverified")
        return "oauth_exchange_unverified"
    try:
        save_grant(directory / "token.json", {
            "token": result["access_token"], "refresh_token": token, "token_uri": TOKEN_ENDPOINT,
            "client_id": client_id, "client_secret": secret, "scopes": list(DEMO_SCOPES),
            "expiry": (datetime.now(timezone.utc) + timedelta(seconds=expiry)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "account": account,
        })
    except OSError:
        audit.record(exchange["tool"], "approved", "oauth_grant_save_unverified")
        return "oauth_grant_save_unverified"
    audit.record(exchange["tool"], "approved", "succeeded")
    return "oauth_grant_renewed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True)
    parser.add_argument("--state", required=True, type=Path)
    args = parser.parse_args()
    if os.getuid() == 0:
        parser.error("Run as an unprivileged operator.")
    audit_path = args.state / "oauth-renewal-audit.jsonl"
    try:
        with open_private_parent(audit_path):
            outcome = renew(args.account, Path.home() / ".config" / "biu-lesson06",
                            Audit(audit_path, str(uuid4())))
    except Exception:
        outcome = "oauth_renewal_unverified"
    print(outcome)
    return 0 if outcome == "oauth_grant_renewed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
