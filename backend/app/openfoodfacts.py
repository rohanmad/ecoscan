"""Thin async client for the Open Food Facts APIs with throttling and retries.

Product-by-barcode lookups go to world.openfoodfacts.org/api/v2/product.
Text and category searches go to search.openfoodfacts.org (Search-a-licious), which supports
full-text queries, popularity sorting, and has far higher availability than legacy v2 search.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from app.config import Settings

PRODUCT_FIELDS = (
    "code,product_name,product_name_en,generic_name,brands,categories_tags,"
    "ecoscore_grade,ecoscore_score,ecoscore_data,nutriscore_grade,nova_group,"
    "nutriments,additives_tags,ingredients_analysis_tags,ingredients_n,"
    "ingredients_text,ingredients_text_en,labels_tags,packagings,"
    "image_front_small_url,quantity,unique_scans_n"
)
SEARCH_FIELDS = (
    "code,product_name,product_name_en,generic_name,brands,categories,"
    "environmental_score_grade,environmental_score_score,nutriscore_grade,nova_group,"
    "nutriments,additives_tags,ingredients_analysis_tags,ingredients_n,labels,"
    "image_front_small_url,quantity,unique_scans_n"
)
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


class UpstreamUnavailable(Exception):
    """Open Food Facts could not be reached or kept failing after retries."""


class UpstreamBusy(Exception):
    """Our own outbound throttle queue is too long to wait for. Retry later."""

    def __init__(self, retry_after: float):
        super().__init__(f"Open Food Facts rate limit; retry in about {retry_after:.0f}s")
        self.retry_after = retry_after


class Throttle:
    """Spaces requests at least `min_interval` apart, and refuses to queue beyond `max_wait`."""

    def __init__(self, min_interval: float, max_wait: float):
        self.min_interval = min_interval
        self.max_wait = max_wait
        self._lock = asyncio.Lock()
        self._next_slot = 0.0

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            start = max(now, self._next_slot)
            wait = start - now
            if wait > self.max_wait:
                raise UpstreamBusy(retry_after=wait)
            self._next_slot = start + self.min_interval
        if wait > 0:
            await asyncio.sleep(wait)


class OpenFoodFactsClient:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        headers = {"User-Agent": settings.user_agent, "Accept": "application/json"}
        self._http = httpx.AsyncClient(
            base_url=settings.off_base_url,
            headers=headers,
            timeout=settings.request_timeout_seconds,
            transport=transport,
        )
        self._search_http = httpx.AsyncClient(
            base_url=settings.off_search_url,
            headers=headers,
            timeout=settings.request_timeout_seconds,
            transport=transport,
        )
        self._product_throttle = Throttle(
            settings.product_min_interval_seconds, settings.max_queue_wait_seconds
        )
        self._search_throttle = Throttle(
            settings.search_min_interval_seconds, settings.max_queue_wait_seconds
        )

    async def aclose(self) -> None:
        await self._http.aclose()
        await self._search_http.aclose()

    async def _get(
        self,
        client: httpx.AsyncClient,
        path: str,
        params: dict[str, Any],
        throttle: Throttle,
    ) -> dict[str, Any]:
        # Retry transient 5xx/429 responses with exponential backoff.
        last_error: Exception | None = None
        for attempt in range(4):
            await throttle.acquire()
            try:
                response = await client.get(path, params=params)
            except httpx.TransportError as exc:
                last_error = exc
            else:
                if response.status_code not in RETRYABLE_STATUS:
                    response.raise_for_status()
                    return response.json()
                last_error = UpstreamUnavailable(f"HTTP {response.status_code}")
            await asyncio.sleep(0.5 * 2**attempt)
        raise UpstreamUnavailable(str(last_error))

    async def get_product(self, code: str) -> dict[str, Any] | None:
        data = await self._get(
            self._http,
            f"/api/v2/product/{code}.json",
            {"fields": PRODUCT_FIELDS},
            self._product_throttle,
        )
        if data.get("status") != 1:
            return None
        return data.get("product") or None

    async def search_category(self, tag: str, page_size: int = 100) -> list[dict[str, Any]]:
        data = await self._get(
            self._search_http,
            "/search",
            {
                "q": f'categories:"{tag}"',
                "fields": SEARCH_FIELDS,
                "page_size": page_size,
                "sort_by": "-unique_scans_n",
            },
            self._search_throttle,
        )
        return list(data.get("hits") or [])

    async def search_text(self, query: str, page_size: int = 12) -> list[dict[str, Any]]:
        data = await self._get(
            self._search_http,
            "/search",
            {
                "q": query,
                "fields": SEARCH_FIELDS,
                "page_size": page_size,
                "sort_by": "-unique_scans_n",
            },
            self._search_throttle,
        )
        return list(data.get("hits") or [])

    async def search_top_rated(
        self,
        category: str | None = None,
        sort: str = "eco",
        min_score: int = 80,
        page_size: int = 40,
    ) -> list[dict[str, Any]]:
        if sort == "health":
            q = "nutriscore_grade:a"
        elif sort == "both":
            q = f"environmental_score_score:[{min(min_score, 70)} TO 100] AND nutriscore_grade:a"
        else:
            q = f"environmental_score_score:[{min_score} TO 100]"
        if category:
            q = f'categories:"{category}" AND {q}'
        data = await self._get(
            self._search_http,
            "/search",
            {
                "q": q,
                "fields": SEARCH_FIELDS,
                "page_size": page_size,
                "sort_by": "-unique_scans_n",
            },
            self._search_throttle,
        )
        return list(data.get("hits") or [])
