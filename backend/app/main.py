from __future__ import annotations

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Path, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.cache import Cache
from app.config import Settings, get_settings
from app.domain import Alternative, Product
from app.openfoodfacts import OpenFoodFactsClient, UpstreamBusy, UpstreamUnavailable
from app.service import ProductNotFound, ProductService

ATTRIBUTION = "Product data from Open Food Facts (Open Database License), openfoodfacts.org"
CODE_PATTERN = r"^\d{8,14}$"


class AlternativesResponse(BaseModel):
    product: Product
    category: str | None
    alternatives: list[Alternative]
    note: str | None
    pool_size: int
    attribution: str = ATTRIBUTION


class SearchResponse(BaseModel):
    results: list[Product]
    attribution: str = ATTRIBUTION


def create_app(
    settings: Settings | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    off = OpenFoodFactsClient(settings, transport=transport)
    cache = Cache(settings.database_url)
    service = ProductService(off, cache, settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        await off.aclose()
        cache.dispose()

    app = FastAPI(title="EcoSwap API", version="0.1.0", lifespan=lifespan)
    app.state.service = service
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    @app.exception_handler(UpstreamBusy)
    async def _busy(_: Request, exc: UpstreamBusy) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"detail": str(exc)},
            headers={"Retry-After": str(int(exc.retry_after) + 1)},
        )

    @app.exception_handler(UpstreamUnavailable)
    async def _unavailable(_: Request, exc: UpstreamUnavailable) -> JSONResponse:
        return JSONResponse(
            status_code=502,
            content={"detail": "Open Food Facts is unavailable right now. Try again shortly."},
        )

    @app.exception_handler(ProductNotFound)
    async def _not_found(_: Request, exc: ProductNotFound) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"detail": f"No product with barcode {exc} in Open Food Facts."},
        )

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/products/{code}", response_model=Product)
    async def get_product(request: Request, code: str = Path(pattern=CODE_PATTERN)) -> Product:
        return await request.app.state.service.get_product(code)

    @app.get("/api/products/{code}/alternatives", response_model=AlternativesResponse)
    async def get_alternatives(
        request: Request,
        code: str = Path(pattern=CODE_PATTERN),
        limit: int = Query(default=5, ge=1, le=20),
    ) -> AlternativesResponse:
        result = await request.app.state.service.get_alternatives(code, limit)
        return AlternativesResponse(
            product=result.product,
            category=result.category,
            alternatives=result.alternatives,
            note=result.note,
            pool_size=result.pool_size,
        )

    @app.get("/api/search", response_model=SearchResponse)
    async def search(
        request: Request,
        q: str = Query(min_length=2, max_length=80),
        limit: int = Query(default=12, ge=1, le=24),
    ) -> SearchResponse:
        results = await request.app.state.service.search(q, limit)
        return SearchResponse(results=results)

    @app.get("/api/top-rated", response_model=SearchResponse)
    async def top_rated(
        request: Request,
        category: str | None = Query(default=None, pattern=r"^en:[a-z0-9-]+$"),
        sort: str = Query(default="eco", pattern=r"^(eco|health|both)$"),
        limit: int = Query(default=20, ge=1, le=30),
    ) -> SearchResponse:
        results = await request.app.state.service.get_top_rated(
            category=category, sort=sort, limit=limit
        )
        return SearchResponse(results=results)

    return app
