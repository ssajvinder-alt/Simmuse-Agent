"""Meta Graph API client with rate-limit awareness.

Only official, documented endpoints are called. The client never retries a throttling error: it
records a cooldown for that credential and raises :class:`RateLimited`, so a later call fails fast
without touching the network until Meta says the budget is back. Only transient server faults retry,
with bounded exponential backoff. Tokens travel in the ``Authorization`` header (never a URL) and
never appear in exceptions.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import threading
import time
from typing import Any, Callable, Optional

import httpx

GRAPH_HOST = "https://graph.facebook.com"
# Documented throttling codes: 4 app, 17 user, 32 page, 613 custom, 80000-80014 business-use-case.
_THROTTLE_CODES = {4, 17, 32, 613} | set(range(80000, 80015))
_AUTH_CODES = {102, 190}
_DEFAULT_COOLDOWN_S = 300.0
# Back off pre-emptively once any usage meter passes this share of its budget.
_USAGE_SOFT_LIMIT_PCT = 85
_USAGE_COOLDOWN_S = 60.0

_cooldowns: dict[str, float] = {}
_cooldown_lock = threading.Lock()


class GraphError(Exception):
    def __init__(self, message: str, *, status: int = 0, code: int = 0, subcode: int = 0, transient: bool = False):
        super().__init__(message)
        self.status, self.code, self.subcode, self.transient = status, code, subcode, transient


class AuthError(GraphError):
    """Token expired, revoked or missing a permission: the user must reconnect."""


class RateLimited(GraphError):
    def __init__(self, message: str, retry_after: float):
        super().__init__(message, code=4)
        self.retry_after = retry_after


def default_transport() -> Optional[httpx.BaseTransport]:
    """Tests replace this to mock HTTP; production uses httpx's own transport."""
    return None


def _bucket(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()[:16]


def reset_cooldowns() -> None:
    with _cooldown_lock:
        _cooldowns.clear()


def cooldown_remaining(token: str, now: Optional[float] = None) -> float:
    with _cooldown_lock:
        until = _cooldowns.get(_bucket(token), 0.0)
    return max(0.0, until - (time.time() if now is None else now))


def _set_cooldown(token: str, seconds: float) -> None:
    with _cooldown_lock:
        _cooldowns[_bucket(token)] = time.time() + seconds


def _usage_headers(headers: httpx.Headers) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in ("x-app-usage", "x-page-usage", "x-business-use-case-usage"):
        raw = headers.get(name)
        if not raw:
            continue
        try:
            out[name] = json.loads(raw)
        except ValueError:
            continue
    return out


def _percentages(node: Any) -> list[float]:
    """Every numeric ``call_count`` / ``total_time`` / ``total_cputime`` in a usage payload."""
    if isinstance(node, dict):
        found = [float(v) for k, v in node.items()
                 if k in ("call_count", "total_time", "total_cputime") and isinstance(v, (int, float))]
        for value in node.values():
            found += _percentages(value)
        return found
    if isinstance(node, list):
        return [p for item in node for p in _percentages(item)]
    return []


def _regain_seconds(usage: dict[str, Any]) -> float:
    """``estimated_time_to_regain_access`` (minutes) from the business-use-case header, if present."""
    minutes = 0.0

    def walk(node: Any) -> None:
        nonlocal minutes
        if isinstance(node, dict):
            value = node.get("estimated_time_to_regain_access")
            if isinstance(value, (int, float)):
                minutes = max(minutes, float(value))
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(usage)
    return minutes * 60.0


class GraphClient:
    def __init__(self, access_token: str, *, version: str = "v23.0", app_secret: str = "",
                 transport: Optional[httpx.BaseTransport] = None, max_retries: int = 2,
                 sleep: Callable[[float], None] = time.sleep, timeout: float = 30.0):
        self._token = access_token
        self._version = version.strip("/")
        self._secret = app_secret
        self._max_retries = max_retries
        self._sleep = sleep
        self._http = httpx.Client(transport=transport or default_transport(), timeout=timeout)
        self.last_usage: dict[str, Any] = {}

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "GraphClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"} if self._token else {}

    def upload_hosted_file(self, upload_url: str, file_url: str) -> dict[str, Any]:
        """Reels/stories upload step: ask Meta's rupload host to pull a public ``file_url`` itself."""
        return self.request("POST", "", url=upload_url,
                            headers={"Authorization": f"OAuth {self._token}", "file_url": file_url})

    def _proof(self) -> dict[str, str]:
        # appsecret_proof ties the token to this server-side app (Meta "Require App Secret" setting).
        if not (self._secret and self._token):
            return {}
        return {"appsecret_proof": hmac.new(self._secret.encode(), self._token.encode(), hashlib.sha256).hexdigest()}

    def request(self, method: str, path: str, *, params: Optional[dict] = None, data: Optional[dict] = None,
                url: Optional[str] = None, headers: Optional[dict] = None) -> dict[str, Any]:
        remaining = cooldown_remaining(self._token)
        if remaining > 0:
            raise RateLimited(f"Meta rate limit cooldown: retry in {int(remaining)}s", remaining)
        target = url or f"{GRAPH_HOST}/{self._version}/{path.lstrip('/')}"
        query = {**(params or {}), **self._proof()}
        body = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in (data or {}).items()}
        attempt = 0
        while True:
            try:
                resp = self._http.request(method, target, params=query, data=body or None,
                                          headers={**self._headers(), **(headers or {})})
            except httpx.TransportError as exc:
                if attempt >= self._max_retries:
                    raise GraphError(f"Network error talking to Meta: {type(exc).__name__}", transient=True) from None
                attempt += 1
                self._sleep(min(2.0 ** attempt, 30.0))
                continue
            self.last_usage = _usage_headers(resp.headers)
            if resp.status_code < 400:
                self._note_usage()
                return resp.json() if resp.content else {}
            error = self._parse_error(resp)
            if error.transient and attempt < self._max_retries:
                attempt += 1
                self._sleep(min(2.0 ** attempt, 30.0))
                continue
            raise error

    def _note_usage(self) -> None:
        if self.last_usage and max(_percentages(self.last_usage), default=0.0) >= _USAGE_SOFT_LIMIT_PCT:
            _set_cooldown(self._token, max(_USAGE_COOLDOWN_S, _regain_seconds(self.last_usage)))

    def _parse_error(self, resp: httpx.Response) -> GraphError:
        try:
            err = resp.json().get("error", {})
        except ValueError:
            err = {}
        code, subcode = int(err.get("code") or 0), int(err.get("error_subcode") or 0)
        message = str(err.get("message") or f"HTTP {resp.status_code}")
        if code in _THROTTLE_CODES or resp.status_code == 429:
            wait = _regain_seconds(self.last_usage) or _DEFAULT_COOLDOWN_S
            _set_cooldown(self._token, wait)
            return RateLimited(message, wait)
        if code in _AUTH_CODES or resp.status_code == 401:
            return AuthError(message, status=resp.status_code, code=code, subcode=subcode)
        transient = bool(err.get("is_transient")) or code in (1, 2) or resp.status_code >= 500
        return GraphError(message, status=resp.status_code, code=code, subcode=subcode, transient=transient)

    def get(self, path: str, **params: Any) -> dict[str, Any]:
        return self.request("GET", path, params=params)

    def post(self, path: str, **data: Any) -> dict[str, Any]:
        return self.request("POST", path, data=data)

    def delete(self, path: str, **params: Any) -> dict[str, Any]:
        return self.request("DELETE", path, params=params)

    def paged(self, path: str, *, limit: int = 100, **params: Any):
        """Yield ``data`` items following ``paging.next`` up to ``limit`` items (bounded, never open-ended)."""
        page = self.get(path, **params)
        seen = 0
        while True:
            for item in page.get("data", []):
                yield item
                seen += 1
                if seen >= limit:
                    return
            nxt = page.get("paging", {}).get("next")
            if not nxt:
                return
            page = self.request("GET", "", url=nxt)
