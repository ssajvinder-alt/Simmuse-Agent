"""Shared fake Meta Graph server for the meta_studio tests (no network: httpx.MockTransport)."""

from __future__ import annotations

import json
import re
from typing import Any, Callable
from urllib.parse import parse_qs

import httpx

Handler = Callable[[httpx.Request, dict[str, Any]], Any]


class FakeMeta:
    """Route table ``(METHOD, regex) -> handler(request, params)``; every request is recorded."""

    def __init__(self) -> None:
        self.routes: list[tuple[str, re.Pattern, Handler]] = []
        self.calls: list[tuple[str, str, dict[str, Any]]] = []
        self.requests: list[httpx.Request] = []

    def on(self, method: str, pattern: str, response: Any, status: int = 200, headers: dict | None = None) -> None:
        def handler(request: httpx.Request, params: dict[str, Any]) -> httpx.Response:
            body = response(request, params) if callable(response) else response
            return httpx.Response(status, json=body, headers=headers or {})
        self.routes.append((method, re.compile(pattern), handler))

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = re.sub(r"^/v[\d.]+/", "", request.url.path).lstrip("/")
        params = {k: v[0] for k, v in parse_qs(request.url.query.decode()).items()}
        if request.content:
            params.update({k: v[0] for k, v in parse_qs(request.content.decode()).items()})
        self.calls.append((request.method, path, params))
        self.requests.append(request)
        for method, pattern, handler in self.routes:
            if method == request.method and pattern.fullmatch(path):
                return handler(request, params)
        return httpx.Response(404, json={"error": {"message": f"no route {request.method} {path}", "code": 100}})

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    def paths(self, method: str = "") -> list[str]:
        return [p for m, p, _ in self.calls if not method or m == method]

    def last(self, path_regex: str) -> dict[str, Any]:
        return [p for _, path, p in self.calls if re.fullmatch(path_regex, path)][-1]


def graph_error(code: int, message: str = "boom", **extra: Any) -> dict[str, Any]:
    return {"error": {"message": message, "code": code, **extra}}


def usage_header(pct: int, regain_minutes: int = 0) -> dict[str, str]:
    payload = {"123": [{"type": "instagram", "call_count": pct, "total_time": 1, "total_cputime": 1,
                        "estimated_time_to_regain_access": regain_minutes}]}
    return {"x-business-use-case-usage": json.dumps(payload)}
