"""Facebook Login / OAuth for Pages and Instagram Business accounts, plus per-Page clients.

Only the long-lived *user* token is persisted (``META_USER_ACCESS_TOKEN`` in ``.env``). Page tokens
are derived from it on demand via ``/me/accounts`` and kept in memory only, keyed by profile home.
"""

from __future__ import annotations

import secrets
import threading
import time
from typing import Any, Optional
from urllib.parse import parse_qs, urlencode, urlparse

from hermes_constants import hermes_home_key
from plugins.meta_studio import config, store
from plugins.meta_studio.graph import AuthError, GraphClient, GraphError

STATE_TTL_S = 600
_PAGE_TOKEN_TTL_S = 900
_page_tokens: dict[tuple[str, str], tuple[str, float]] = {}
_page_lock = threading.Lock()
_ACCOUNT_FIELDS = "id,name,access_token,instagram_business_account{id,username}"


def _client(token: str) -> GraphClient:
    _, secret = config.app_credentials()
    return GraphClient(token, version=config.settings()["graph_version"], app_secret=secret)


def login_url() -> dict[str, str]:
    """Authorisation URL to open in the user's browser, with a single-use CSRF ``state``."""
    app_id, _ = config.app_credentials()
    cfg = config.settings()
    if not app_id or not cfg["oauth_redirect_uri"]:
        raise ValueError("Set META_APP_ID in .env and meta_studio.oauth_redirect_uri in config.yaml first.")
    state = secrets.token_urlsafe(24)
    store.execute("DELETE FROM oauth_states WHERE expires_at < ?", [time.time()])
    store.execute("INSERT INTO oauth_states (state, expires_at) VALUES (?, ?)", [state, time.time() + STATE_TTL_S])
    query = urlencode({"client_id": app_id, "redirect_uri": cfg["oauth_redirect_uri"], "state": state,
                       "response_type": "code", "scope": ",".join(cfg["scopes"])})
    return {"url": f"https://www.facebook.com/{cfg['graph_version']}/dialog/oauth?{query}", "state": state}


def _consume_state(state: str) -> bool:
    row = store.one("SELECT expires_at FROM oauth_states WHERE state = ?", [state])
    if row:
        store.execute("DELETE FROM oauth_states WHERE state = ?", [state])
    return bool(row) and row["expires_at"] >= time.time()


def parse_redirect(redirect: str) -> tuple[str, str]:
    """``(code, state)`` from the full redirect URL the user pastes back (or a bare ``code``)."""
    parsed = parse_qs(urlparse(redirect.strip()).query)
    if not parsed.get("code"):
        raise ValueError("The pasted address has no 'code' parameter; paste the full URL from the address bar.")
    if parsed.get("error"):
        raise ValueError(f"Meta reported: {parsed.get('error_description', parsed['error'])[0]}")
    return parsed["code"][0], (parsed.get("state") or [""])[0]


def complete_login(code: str, state: str) -> list[dict[str, Any]]:
    """Exchange the code for a long-lived user token, persist it to ``.env``, and sync accounts."""
    from hermes_cli.config import save_env_value
    if not _consume_state(state):
        raise PermissionError("Login state is missing, expired or already used; start the connection again.")
    app_id, secret = config.app_credentials()
    cfg = config.settings()
    with _client("") as client:
        short = client.request("POST", "oauth/access_token", data={
            "client_id": app_id, "client_secret": secret, "redirect_uri": cfg["oauth_redirect_uri"], "code": code})
        long_lived = client.request("POST", "oauth/access_token", data={
            "grant_type": "fb_exchange_token", "client_id": app_id, "client_secret": secret,
            "fb_exchange_token": short["access_token"]})
    save_env_value(config.USER_TOKEN_ENV, long_lived["access_token"])
    store.audit("human", "oauth_connected")
    return sync_accounts(long_lived["access_token"])


def sync_accounts(token: Optional[str] = None) -> list[dict[str, Any]]:
    token = token or config.user_token()
    if not token:
        raise AuthError("Not connected to Meta.")
    with _client(token) as client:
        pages = list(client.paged("me/accounts", fields=_ACCOUNT_FIELDS, limit=200))
    now, seen = time.time(), set()
    for page in pages:
        ig = page.get("instagram_business_account") or {}
        seen.add(page["id"])
        store.execute(
            "INSERT INTO accounts (page_id, page_name, ig_user_id, ig_username, connected_at) VALUES (?,?,?,?,?) "
            "ON CONFLICT(page_id) DO UPDATE SET page_name=excluded.page_name, ig_user_id=excluded.ig_user_id, "
            "ig_username=excluded.ig_username",
            [page["id"], page.get("name"), ig.get("id"), ig.get("username"), now])
        _remember_page_token(page["id"], page.get("access_token", ""))
    for gone in [a["page_id"] for a in list_accounts() if a["page_id"] not in seen]:
        store.execute("DELETE FROM accounts WHERE page_id = ?", [gone])
    return list_accounts()


def disconnect() -> None:
    from hermes_cli.config import remove_env_value
    remove_env_value(config.USER_TOKEN_ENV)
    with _page_lock:
        for key in [k for k in _page_tokens if k[0] == hermes_home_key()]:
            del _page_tokens[key]
    store.execute("DELETE FROM accounts")
    store.audit("human", "oauth_disconnected")


def list_accounts() -> list[dict[str, Any]]:
    return store.query("SELECT * FROM accounts ORDER BY page_name")


def get_account(page_id: str) -> dict[str, Any]:
    account = store.one("SELECT * FROM accounts WHERE page_id = ?", [page_id])
    if account is None:
        raise KeyError(f"Unknown account {page_id}; connect it first.")
    return account


def resolve_account(page_id: str = "") -> dict[str, Any]:
    """The named account, or the only connected one; ambiguity is an error, never a guess."""
    if page_id:
        return get_account(page_id)
    accounts = list_accounts()
    if len(accounts) != 1:
        raise ValueError("Several accounts are connected; pass page_id." if accounts else "No account connected.")
    return accounts[0]


def _remember_page_token(page_id: str, token: str) -> None:
    if token:
        with _page_lock:
            _page_tokens[(hermes_home_key(), page_id)] = (token, time.time() + _PAGE_TOKEN_TTL_S)


def page_client(page_id: str) -> GraphClient:
    """Client authenticated as the Page (also valid for its linked Instagram account)."""
    key = (hermes_home_key(), page_id)
    with _page_lock:
        cached = _page_tokens.get(key)
    if not cached or cached[1] < time.time():
        sync_accounts()
        with _page_lock:
            cached = _page_tokens.get(key)
    if not cached:
        raise GraphError(f"No access to Page {page_id}; reconnect and grant it.")
    return _client(cached[0])
