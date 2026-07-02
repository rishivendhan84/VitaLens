"""Shared HTTP utilities for external providers (vision LLM, nutrition APIs).

Two production concerns are centralised here so every provider call gets them
for free:

* **Connection pooling** — a single module-level ``httpx.AsyncClient`` with
  keep-alive, instead of a new TCP+TLS handshake per scan. This alone shaves
  hundreds of milliseconds off each provider round-trip under load.
* **Retries with exponential backoff** — transient failures (429 rate limits,
  5xx, DNS/connect resets) are retried ``settings.EXTERNAL_MAX_RETRIES`` times
  before surfacing, so a single provider hiccup does not fail a user's scan.
"""

from __future__ import annotations

import asyncio
import logging

import httpx

from app.config import settings

logger = logging.getLogger("vitalens.services.http")

_RETRYABLE_STATUS = {429, 500, 502, 503, 504}
_BACKOFF_BASE_SECONDS = 0.5

_LIMITS = httpx.Limits(max_connections=100, max_keepalive_connections=20)

_client: httpx.AsyncClient | None = None


def get_shared_client() -> httpx.AsyncClient:
    """Return the process-wide pooled AsyncClient, creating it lazily."""
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(limits=_LIMITS)
    return _client


async def close_shared_client() -> None:
    """Close the pooled client (called from the app lifespan on shutdown)."""
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
    _client = None


async def request_with_retries(
    method: str,
    url: str,
    *,
    client: httpx.AsyncClient | None = None,
    retries: int | None = None,
    **kwargs: object,
) -> httpx.Response:
    """Issue a request, retrying transient failures with exponential backoff.

    Retries transport errors and 429/5xx responses; any other response is
    returned as-is for the caller to interpret. The last transport error is
    re-raised once retries are exhausted.
    """
    http = client or get_shared_client()
    max_retries = settings.EXTERNAL_MAX_RETRIES if retries is None else retries
    attempts = max(max_retries, 0) + 1

    last_exc: httpx.TransportError | None = None
    for attempt in range(attempts):
        try:
            resp = await http.request(method, url, **kwargs)
        except httpx.TransportError as exc:
            last_exc = exc
            logger.warning(
                "Transport error calling %s (attempt %d/%d): %s",
                url,
                attempt + 1,
                attempts,
                exc,
            )
        else:
            if resp.status_code not in _RETRYABLE_STATUS or attempt == attempts - 1:
                return resp
            logger.warning(
                "Retryable status %s from %s (attempt %d/%d)",
                resp.status_code,
                url,
                attempt + 1,
                attempts,
            )
        if attempt < attempts - 1:
            await asyncio.sleep(_BACKOFF_BASE_SECONDS * (2**attempt))

    assert last_exc is not None  # only reachable via the except branch
    raise last_exc
