"""Klient HTTP dla adapterów: wspólny User-Agent, limit zapytań na host, ponowienia."""

from __future__ import annotations

import logging
import time
from typing import Any, Mapping

import httpx

from .adapters.base import RawPage
from .timeutil import now_utc

log = logging.getLogger(__name__)


class HttpClient:
    def __init__(
        self,
        user_agent: str,
        min_interval: float = 1.0,
        timeout: float = 20.0,
        retries: int = 2,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = httpx.Client(
            headers={"User-Agent": user_agent, "Accept-Language": "pl,en;q=0.8"},
            timeout=timeout,
            follow_redirects=True,
            transport=transport,
        )
        self._min_interval = min_interval
        self._retries = retries
        self._last_request: dict[str, float] = {}

    def _throttle(self, host: str) -> None:
        last = self._last_request.get(host)
        if last is not None:
            wait = self._min_interval - (time.monotonic() - last)
            if wait > 0:
                time.sleep(wait)
        self._last_request[host] = time.monotonic()

    def get(
        self,
        url: str,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> RawPage:
        host = httpx.URL(url).host
        for attempt in range(self._retries + 1):
            self._throttle(host)
            try:
                resp = self._client.get(url, params=params, headers=headers)
            except httpx.TransportError as exc:
                if attempt >= self._retries:
                    raise
                log.warning("GET %s nieudane (%s), ponawiam", url, exc)
                time.sleep(2**attempt)
                continue
            if resp.status_code >= 500 and attempt < self._retries:
                log.warning("GET %s → %s, ponawiam", resp.url, resp.status_code)
                time.sleep(2**attempt)
                continue
            resp.raise_for_status()
            return RawPage(
                url=str(resp.url),
                status=resp.status_code,
                content_type=resp.headers.get("content-type"),
                body=resp.content,
                fetched_at=now_utc(),
                meta=meta or {},
            )
        raise RuntimeError("unreachable")

    def close(self) -> None:
        self._client.close()
