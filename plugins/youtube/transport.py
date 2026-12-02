"""One place that builds the HTTP client every YouTube/Google call goes through.

Tests install an ``httpx.MockTransport`` on ``_TRANSPORT``; production leaves it ``None``.
"""

from __future__ import annotations

import httpx

_TRANSPORT: httpx.BaseTransport | None = None

TIMEOUT = httpx.Timeout(30.0, connect=10.0)


def new_client(**kwargs) -> httpx.Client:
    return httpx.Client(transport=_TRANSPORT, timeout=kwargs.pop("timeout", TIMEOUT), **kwargs)
