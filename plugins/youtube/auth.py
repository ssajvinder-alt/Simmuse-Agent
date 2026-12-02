"""Google OAuth 2.0 for an installed (desktop) app: authorization-code flow with PKCE (S256).

Secrets: the refresh token and the client secret live in ``.env`` (``YOUTUBE_REFRESH_TOKEN``,
``YOUTUBE_CLIENT_SECRET``), read through ``agent.secret_scope.get_secret`` so one process serving
several profiles never mixes them. The client id is public and lives in ``config.yaml``
(``youtube.client_id``). Access tokens are short-lived and only ever held in memory.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import logging
import secrets
import threading
import time
import webbrowser
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Optional
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from plugins.youtube import transport

logger = logging.getLogger(__name__)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
SCOPES = (
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
)
ENV_CLIENT_SECRET = "YOUTUBE_CLIENT_SECRET"
ENV_REFRESH_TOKEN = "YOUTUBE_REFRESH_TOKEN"
LOGIN_TIMEOUT_SECONDS = 300
_EXPIRY_SKEW = 60


class YouTubeAuthError(Exception):
    """Not configured, not connected, or Google refused the grant (``reauth`` = sign in again)."""

    def __init__(self, message: str, *, reauth: bool = False):
        super().__init__(message)
        self.reauth = reauth


# ── configuration ────────────────────────────────────────────────────────────

def client_id() -> str:
    from hermes_cli.config import cfg_get, load_config_readonly
    return str(cfg_get(load_config_readonly(), "youtube", "client_id", default="") or "").strip()


def client_secret() -> str:
    from agent.secret_scope import get_secret
    return (get_secret(ENV_CLIENT_SECRET, "") or "").strip()


def refresh_token() -> str:
    from agent.secret_scope import get_secret
    return (get_secret(ENV_REFRESH_TOKEN, "") or "").strip()


def is_configured() -> bool:
    return bool(client_id() and client_secret())


def is_connected() -> bool:
    return is_configured() and bool(refresh_token())


def save_client(cid: str, secret: str) -> None:
    """Persist the OAuth client: id to config.yaml, secret to .env."""
    from hermes_cli.config import load_config, save_config, save_env_value
    cid, secret = cid.strip(), secret.strip()
    if not cid or not secret:
        raise YouTubeAuthError("client_id and client_secret are both required")
    cfg = load_config()
    section = cfg.get("youtube")
    if not isinstance(section, dict):
        section = cfg["youtube"] = {}
    section["client_id"] = cid
    save_config(cfg)
    save_env_value(ENV_CLIENT_SECRET, secret)


# ── access-token cache (memory only, per profile home) ──────────────────────

_ACCESS: dict[str, tuple[str, float]] = {}
_ACCESS_LOCK = threading.Lock()


def _home_key() -> str:
    from hermes_constants import hermes_home_key
    return hermes_home_key()


def _token_request(data: dict[str, str]) -> dict[str, Any]:
    with transport.new_client() as c:
        resp = c.post(TOKEN_URL, data=data)
    try:
        body = resp.json()
    except ValueError:
        body = {}
    if resp.status_code >= 400:
        err = body.get("error", "") if isinstance(body, dict) else ""
        desc = (body.get("error_description") if isinstance(body, dict) else "") or err or f"HTTP {resp.status_code}"
        raise YouTubeAuthError(f"Google token endpoint refused the request: {desc}", reauth=err == "invalid_grant")
    return body


def access_token(*, force_refresh: bool = False) -> str:
    """A valid access token for the active profile, refreshing it when stale."""
    if not is_connected():
        raise YouTubeAuthError("YouTube is not connected. Sign in from the YouTube Studio page.", reauth=True)
    key = _home_key()
    with _ACCESS_LOCK:
        cached = _ACCESS.get(key)
        if cached and not force_refresh and cached[1] - _EXPIRY_SKEW > time.time():
            return cached[0]
        try:
            body = _token_request({
                "grant_type": "refresh_token", "refresh_token": refresh_token(),
                "client_id": client_id(), "client_secret": client_secret()})
        except YouTubeAuthError as exc:
            if exc.reauth:
                _forget_tokens()
            raise
        token = body["access_token"]
        _ACCESS[key] = (token, time.time() + float(body.get("expires_in", 3600)))
        return token


def _forget_tokens() -> None:
    from hermes_cli.config import remove_env_value
    _ACCESS.pop(_home_key(), None)
    remove_env_value(ENV_REFRESH_TOKEN)


def disconnect() -> None:
    """Revoke the grant at Google (best effort) and drop the stored refresh token."""
    token = refresh_token()
    if token:
        try:
            with transport.new_client() as c:
                c.post(REVOKE_URL, data={"token": token})
        except httpx.HTTPError as exc:  # revocation is best effort; local removal is what matters
            logger.warning("YouTube token revocation failed: %s", exc)
    with _ACCESS_LOCK:
        _forget_tokens()


# ── authorization-code + PKCE login ─────────────────────────────────────────

@dataclass
class _Login:
    state: str
    verifier: str
    redirect_uri: str
    home_key: str
    status: str = "pending"  # pending | done | error
    error: str = ""
    created: float = field(default_factory=time.time)
    server: Optional[HTTPServer] = None


_LOGINS: dict[str, _Login] = {}
_LOGINS_LOCK = threading.Lock()


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode()
    return verifier, challenge


def begin_login(*, open_browser: bool = False) -> dict[str, str]:
    """Start a loopback listener on 127.0.0.1 and return the Google consent URL to open."""
    if not is_configured():
        raise YouTubeAuthError("Save the OAuth client id and secret first.")
    from agent.memory_provider import spawn_context_thread
    verifier, challenge = _pkce_pair()
    state = secrets.token_urlsafe(24)
    server = HTTPServer(("127.0.0.1", 0), _CallbackHandler)
    redirect_uri = f"http://127.0.0.1:{server.server_address[1]}/callback"
    login = _Login(state=state, verifier=verifier, redirect_uri=redirect_uri, home_key=_home_key(), server=server)
    server.login = login  # type: ignore[attr-defined]
    with _LOGINS_LOCK:
        for old_state, old in list(_LOGINS.items()):
            if time.time() - old.created > LOGIN_TIMEOUT_SECONDS:
                _drop_login(old_state)
        _LOGINS[state] = login
    # The callback completes the login, which writes this profile's .env: the listener thread must
    # run under the spawner's profile scope (copied contextvars), not the launch profile's.
    spawn_context_thread(_serve_once, name="youtube-oauth-callback", args=(login,)).start()
    url = AUTH_URL + "?" + urlencode({
        "client_id": client_id(), "redirect_uri": redirect_uri, "response_type": "code",
        "scope": " ".join(SCOPES), "state": state, "code_challenge": challenge,
        "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent"})
    if open_browser:
        webbrowser.open(url)
    return {"auth_url": url, "state": state, "redirect_uri": redirect_uri}


def login_status(state: str) -> dict[str, str]:
    with _LOGINS_LOCK:
        login = _LOGINS.get(state)
    if login is None:
        return {"status": "unknown", "error": ""}
    if login.status == "pending" and time.time() - login.created > LOGIN_TIMEOUT_SECONDS:
        login.status, login.error = "error", "Sign-in timed out. Start again."
    return {"status": login.status, "error": login.error}


def _drop_login(state: str) -> None:
    login = _LOGINS.pop(state, None)
    if login and login.server is not None:
        try:
            login.server.server_close()
        except OSError:
            pass


def complete_login(state: str, code: str) -> None:
    """Exchange the authorization code (state compared in constant time) and store the refresh token."""
    from hermes_cli.config import save_env_value
    with _LOGINS_LOCK:
        login = next((l for s, l in _LOGINS.items() if hmac.compare_digest(s, state)), None)
    if login is None:
        raise YouTubeAuthError("Unknown or expired sign-in attempt.")
    body = _token_request({
        "grant_type": "authorization_code", "code": code, "redirect_uri": login.redirect_uri,
        "client_id": client_id(), "client_secret": client_secret(), "code_verifier": login.verifier})
    refresh = body.get("refresh_token")
    if not refresh:
        raise YouTubeAuthError("Google returned no refresh token. Revoke the app's access and sign in again.")
    save_env_value(ENV_REFRESH_TOKEN, refresh)
    with _ACCESS_LOCK:
        _ACCESS[login.home_key] = (body["access_token"], time.time() + float(body.get("expires_in", 3600)))


class _CallbackHandler(BaseHTTPRequestHandler):
    def log_message(self, *args: Any) -> None:  # never log: the URL carries the authorization code
        return

    def do_GET(self) -> None:
        url = urlparse(self.path)
        if url.path != "/callback":
            self.send_error(404)
            return
        query = parse_qs(url.query)
        login: _Login = self.server.login  # type: ignore[attr-defined]
        state = (query.get("state") or [""])[0]
        message = "Signed in. You can close this tab and return to Saju Rai."
        if not hmac.compare_digest(state, login.state):
            login.status, login.error = "error", "State mismatch."
            message = "Sign-in failed: state mismatch."
        elif query.get("error"):
            login.status, login.error = "error", query["error"][0]
            message = f"Sign-in was not completed: {query['error'][0]}"
        else:
            try:
                complete_login(state, (query.get("code") or [""])[0])
                login.status = "done"
            except YouTubeAuthError as exc:
                login.status, login.error = "error", str(exc)
                message = f"Sign-in failed: {exc}"
        body = f"<!doctype html><meta charset=utf-8><title>Saju Rai</title><p>{html.escape(message)}</p>".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _serve_once(login: _Login) -> None:
    server = login.server
    assert server is not None
    server.timeout = 1.0
    deadline = login.created + LOGIN_TIMEOUT_SECONDS
    try:
        while login.status == "pending" and time.time() < deadline:
            server.handle_request()
    finally:
        server.server_close()
