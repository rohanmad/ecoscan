"""Application service: cache-aware lookups that combine the Open Food Facts client and domain logic."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from app.cache import MISS, Cache
from app.config import Settings
from app.domain import (
    Alternative,
    Product,
    humanize_tag,
    normalize_product,
    rank_alternatives,
)
from app.openfoodfacts import OpenFoodFactsClient, UpstreamBusy, UpstreamUnavailable

MISSING_MARKER = {"_missing": True}
# Number of category pools to combine. The first is the most specific.
MAX_CATEGORY_ATTEMPTS = 2


class ProductNotFound(Exception):
    pass


log = logging.getLogger("ecoswap.service")


@dataclass
class AlternativesResult:
    product: Product
    category: str | None
    alternatives: list[Alternative]
    note: str | None
    pool_size: int = 0


class ProductService:
    def __init__(self, off: OpenFoodFactsClient, cache: Cache, settings: Settings):
        self._off = off
        self._cache = cache
        self._settings = settings

    async def _cached(
        self, key: str, ttl_seconds: float, fetch: Callable[[], Awaitable[Any]]
    ) -> Any:
        """Serve fresh cache, else fetch upstream. If upstream fails, fall back to stale cache."""
        cached = self._cache.get(key, ttl_seconds)
        if cached is not MISS:
            return cached
        try:
            value = await fetch()
        except (UpstreamUnavailable, UpstreamBusy) as exc:
            stale = self._cache.get_stale(key)
            if stale is MISS:
                raise
            log.warning("Open Food Facts unavailable (%s); serving stale cache for %s", exc, key)
            return stale
        self._cache.set(key, value)
        return value

    async def get_product(self, code: str) -> Product:
        async def fetch() -> Any:
            raw = await self._off.get_product(code)
            return MISSING_MARKER if raw is None else raw

        cached = await self._cached(f"product:{code}", self._settings.product_ttl_seconds, fetch)
        if cached == MISSING_MARKER:
            raise ProductNotFound(code)
        return normalize_product(cached)

    async def _category_pool(self, tag: str) -> list[Product]:
        raws = await self._cached(
            f"category:{tag}",
            self._settings.category_ttl_seconds,
            lambda: self._off.search_category(tag),
        )
        return [normalize_product(raw) for raw in raws]

    async def get_alternatives(self, code: str, limit: int | None = None) -> AlternativesResult:
        limit = min(limit or self._settings.max_alternatives, 20)
        product = await self.get_product(code)

        if not product.eco.known:
            return AlternativesResult(
                product=product,
                category=product.category,
                alternatives=[],
                note="This product has no Eco-Score in Open Food Facts, so it can't be compared.",
            )

        candidates = product.category_tags
        if not candidates:
            return AlternativesResult(
                product=product,
                category=None,
                alternatives=[],
                note="There is no specific category for this product, so there is nothing to compare against.",
            )

        # Combine the top two most-specific category pools so a sparse leaf tag doesn't hide
        # better-known alternatives in the canonical sibling/parent category.
        merged: dict[str, Product] = {}
        chosen_tag: str | None = None
        for tag in candidates[:MAX_CATEGORY_ATTEMPTS]:
            pool = await self._category_pool(tag)
            if chosen_tag is None and pool:
                chosen_tag = tag
            for item in pool:
                if item.code and item.code not in merged:
                    merged[item.code] = item
            if len(merged) >= 100:
                break

        best_pool = len(merged)
        best = rank_alternatives(
            product,
            list(merged.values()),
            min_gain=self._settings.min_eco_gain,
            limit=limit,
            min_similarity=self._settings.min_similarity,
        )
        best_tag = chosen_tag or candidates[0]

        note = None
        if not best:
            note = (
                "No similar products in the Open Food Facts data we checked score "
                f"{self._settings.min_eco_gain} or more Eco-Score points higher."
            )
        return AlternativesResult(
            product=product,
            category=humanize_tag(best_tag) if best_tag else None,
            alternatives=best,
            note=note,
            pool_size=best_pool,
        )

    async def search(self, query: str, limit: int = 12) -> list[Product]:
        key = f"search:{query.strip().lower()}:{limit}"
        raws = await self._cached(
            key,
            self._settings.search_ttl_seconds,
            lambda: self._off.search_text(query, page_size=limit),
        )
        return [normalize_product(raw) for raw in raws if raw.get("code")]

    async def get_top_rated(
        self, category: str | None = None, sort: str = "eco", limit: int = 20
    ) -> list[Product]:
        cat_key = (category or "all").strip().lower()
        key = f"top_rated:{sort}:{cat_key}"
        raws = await self._cached(
            key,
            self._settings.category_ttl_seconds,
            lambda: self._off.search_top_rated(
                category=category, sort=sort, min_score=75 if category else 80, page_size=40
            ),
        )
        products = [p for raw in raws if raw.get("code") and (p := normalize_product(raw)).name]
        if sort == "health":
            products = [p for p in products if p.health.known and p.health.score is not None]
            products.sort(key=lambda p: (-(p.health.score or 0), -p.popularity, p.name.lower()))
        elif sort == "both":
            products = [
                p
                for p in products
                if p.eco.known
                and p.eco.score is not None
                and p.health.known
                and p.health.score is not None
            ]
            products.sort(
                key=lambda p: (
                    -((p.eco.score or 0) + (p.health.score or 0)),
                    -p.popularity,
                    p.name.lower(),
                )
            )
        else:
            products = [p for p in products if p.eco.known and p.eco.score is not None]
            products.sort(key=lambda p: (-(p.eco.score or 0), -p.popularity, p.name.lower()))

        seen: set[tuple[str, str]] = set()
        unique: list[Product] = []
        for product in products:
            dedupe = (product.name.lower(), (product.brand or "").lower())
            if dedupe in seen:
                continue
            seen.add(dedupe)
            unique.append(product)
            if len(unique) >= limit:
                break
        return unique
