"""Minimal client for the official WhatsApp Business Cloud API (Meta Graph API).

No scraping, no unofficial protocol. Sends require a :class:`compliance.SendAuthorization`.
Transient failures (HTTP 429/5xx, network errors) retry a bounded number of times.
"""

from __future__ import annotations

import time
from typing import Any, Optional

import httpx

from plugins.whatsapp_marketing import compliance, config

GRAPH_BASE = "https://graph.facebook.com"
MAX_ATTEMPTS = 3


class GraphError(Exception):
    def __init__(self, message: str, status: int = 0, code: str = "", retryable: bool = False) -> None:
        super().__init__(message)
        self.status, self.code, self.retryable = status, code, retryable


class NotConfigured(GraphError):
    pass


def _sleep(seconds: float) -> None:  # seam for tests
    time.sleep(seconds)


class GraphClient:
    def __init__(self, creds: Optional[dict[str, str]] = None, client: Optional[httpx.Client] = None,
                 settings: Optional[dict[str, Any]] = None) -> None:
        self.creds = creds if creds is not None else config.credentials()
        self.settings = settings if settings is not None else config.settings()
        self._client = client or httpx.Client(timeout=float(self.settings["request_timeout_seconds"]))

    # -- plumbing ------------------------------------------------------------
    def _require(self, *keys: str) -> None:
        missing = [k for k in keys if not self.creds.get(k)]
        if missing:
            raise NotConfigured(f"missing WhatsApp Cloud credentials: {', '.join(missing)}; "
                                "set WHATSAPP_CLOUD_PHONE_NUMBER_ID / _ACCESS_TOKEN / _WABA_ID in .env")

    def _url(self, path: str) -> str:
        return f"{GRAPH_BASE}/{self.settings['api_version']}/{path.lstrip('/')}"

    def _request(self, method: str, path: str, json: Optional[dict] = None, params: Optional[dict] = None) -> dict[str, Any]:
        self._require("access_token")
        headers = {"Authorization": f"Bearer {self.creds['access_token']}"}
        last: Optional[GraphError] = None
        for attempt in range(MAX_ATTEMPTS):
            try:
                resp = self._client.request(method, self._url(path), json=json, params=params, headers=headers)
            except httpx.HTTPError as exc:
                last = GraphError(f"network error: {exc.__class__.__name__}", retryable=True)
            else:
                body = _json(resp)
                if resp.status_code < 400:
                    return body
                err = body.get("error") or {}
                last = GraphError(str(err.get("message") or f"HTTP {resp.status_code}"), resp.status_code,
                                  str(err.get("code") or ""), retryable=resp.status_code == 429 or resp.status_code >= 500)
            if not last.retryable:
                break
            if attempt < MAX_ATTEMPTS - 1:
                _sleep(min(2 ** attempt, 8))
        assert last is not None
        raise last

    # -- messages ------------------------------------------------------------
    def _send(self, auth: compliance.SendAuthorization, to: str, kind: str, template: str, payload: dict) -> str:
        if not isinstance(auth, compliance.SendAuthorization) or not auth.valid_for(to, kind, template):
            raise PermissionError("send refused: no valid compliance authorization for this recipient")
        self._require("phone_number_id")
        body = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to, **payload}
        data = self._request("POST", f"{self.creds['phone_number_id']}/messages", json=body)
        messages = data.get("messages") or [{}]
        return str(messages[0].get("id") or "")

    def send_template(self, auth: compliance.SendAuthorization, to: str, name: str, language: str,
                      components: Optional[list] = None) -> str:
        tpl: dict[str, Any] = {"name": name, "language": {"code": language}}
        if components:
            tpl["components"] = components
        return self._send(auth, to, "template", name, {"type": "template", "template": tpl})

    def send_text(self, auth: compliance.SendAuthorization, to: str, text: str) -> str:
        return self._send(auth, to, "session", "", {"type": "text", "text": {"body": text, "preview_url": False}})

    # -- templates (WABA) ----------------------------------------------------
    def list_templates(self) -> list[dict[str, Any]]:
        self._require("waba_id")
        out: list[dict[str, Any]] = []
        params: Optional[dict] = {"limit": 100, "fields": "id,name,language,category,status,components,rejected_reason"}
        path = f"{self.creds['waba_id']}/message_templates"
        for _ in range(50):  # bounded pagination
            data = self._request("GET", path, params=params)
            out += data.get("data") or []
            after = ((data.get("paging") or {}).get("cursors") or {}).get("after")
            if not (data.get("paging") or {}).get("next") or not after:
                break
            params = {**(params or {}), "after": after}
        return out

    def create_template(self, name: str, language: str, category: str, components: list) -> dict[str, Any]:
        self._require("waba_id")
        return self._request("POST", f"{self.creds['waba_id']}/message_templates",
                             json={"name": name, "language": language, "category": category, "components": components})

    def delete_template(self, name: str) -> dict[str, Any]:
        self._require("waba_id")
        return self._request("DELETE", f"{self.creds['waba_id']}/message_templates", params={"name": name})


def _json(resp: httpx.Response) -> dict[str, Any]:
    try:
        data = resp.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}
