"""Temporary loopback callback for approved desktop OAuth browser consent."""

import base64
import hashlib
import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/auth"
CALLBACK_PATH = "/oauth/callback"


class CallbackHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(max(0.001, min(3, self.server.deadline - time.monotonic())))
        super().setup()

    def log_message(self, *_args):
        pass

    def do_GET(self):
        try:
            target = urlsplit(self.path)
            fields = parse_qs(target.query, keep_blank_values=True, max_num_fields=16)
            valid = (
                self.headers.get_all("Host") == [f"127.0.0.1:{self.server.server_port}"]
                and not target.netloc
                and target.path == CALLBACK_PATH
                and time.monotonic() < self.server.deadline
                and fields.get("state") == [self.server.oauth_state]
            )
        except ValueError:
            valid = False
        if valid:
            codes, errors = fields.get("code", []), fields.get("error", [])
            has_code = (len(codes) == 1 and not errors and 0 < len(codes[0]) <= 4096
                        and codes[0].isascii() and codes[0].isprintable())
            denied = len(errors) == 1 and bool(errors[0]) and not codes
            valid = has_code or denied
            if valid:
                self.server.code = codes[0] if has_code else None
                self.server.finished = True
        self.send_response(200 if valid else 400)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(b"Return to the Terminal." if valid else b"Invalid callback.")


class CallbackServer(HTTPServer):
    allow_reuse_address = False

    def handle_error(self, *_args):
        pass


def capture_code(client_id, account, scope, verifier, port):
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    with CallbackServer(("127.0.0.1", port), CallbackHandler) as server:
        server.oauth_state = secrets.token_urlsafe(32)
        server.finished = False
        server.code = None
        server.deadline = time.monotonic() + 300
        redirect = f"http://127.0.0.1:{server.server_port}{CALLBACK_PATH}"
        query = urlencode({
            "client_id": client_id, "redirect_uri": redirect, "response_type": "code",
            "scope": scope, "state": server.oauth_state, "code_challenge": challenge,
            "code_challenge_method": "S256", "access_type": "offline",
            "prompt": "consent", "login_hint": account,
        })
        if not webbrowser.open(AUTH_ENDPOINT + "?" + query):
            return None, redirect
        while not server.finished and (remaining := server.deadline - time.monotonic()) > 0:
            server.timeout = remaining
            server.handle_request()
        return server.code, redirect
