from __future__ import annotations

import asyncio
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from app import openfoodfacts
from app.config import Settings
from app.main import create_app
from app.openfoodfacts import OpenFoodFactsClient, Throttle, UpstreamBusy

NUTELLA = {
    "code": "3017620422003",
    "product_name": "Nutella",
    "brands": "Ferrero",
    "categories_tags": ["en:breakfasts", "en:spreads", "en:sweet-spreads"],
    "ecoscore_grade": "f",
    "ecoscore_score": 12,
    "nutriscore_grade": "e",
    "nova_group": 4,
}
PEANUT = {
    "code": "3760020507350",
    "product_name": "Peanut butter",
    "brands": "Jardin Bio",
    "categories_tags": ["en:spreads", "en:sweet-spreads"],
    "ecoscore_grade": "b",
    "ecoscore_score": 60,
    "nutriscore_grade": "b",
}
NOCCIOLATA = {
    "code": "8052575090230",
    "product_name": "Nocciolata",
    "brands": "Rigoni di Asiago",
    "categories_tags": ["en:spreads", "en:sweet-spreads"],
    "ecoscore_grade": "d",
    "ecoscore_score": 43,
    "nutriscore_grade": "c",
}
HONEY = {
    "code": "3333333333331",
    "product_name": "Liquid honey",
    "brands": "Apiary",
    "categories_tags": ["en:honeys"],
    "ecoscore_grade": "a",
    "ecoscore_score": 94,
    "nutriscore_grade": "a",
}
MYSTERY = {
    "code": "1234567890128",
    "product_name": "Unscored snack",
    "brands": "Nobody",
    "categories_tags": ["en:sweet-spreads"],
    "ecoscore_grade": "unknown",
}


class FakeOFF:
    """Stands in for Open Food Facts. Records calls so tests can assert on upstream traffic."""

    def __init__(self):
        self.products = {p["code"]: p for p in (NUTELLA, PEANUT, NOCCIOLATA, MYSTERY, HONEY)}
        self.category_products = {"en:sweet-spreads": [NUTELLA, PEANUT, NOCCIOLATA, MYSTERY, HONEY]}
        self.search_hits = {"nutella": [NUTELLA]}
        self.calls: list[str] = []
        self.status_for_search: list[int] = []
        self.fail_products = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request.url.path)
        query = parse_qs(urlparse(str(request.url)).query)
        path = request.url.path
        if path.startswith("/api/v2/product/"):
            if self.fail_products:
                return httpx.Response(503)
            code = path.rsplit("/", 1)[-1].removesuffix(".json")
            product = self.products.get(code)
            if product is None:
                return httpx.Response(200, json={"status": 0, "status_verbose": "not found"})
            return httpx.Response(200, json={"status": 1, "product": product})
        if path == "/search":
            if self.status_for_search:
                return httpx.Response(self.status_for_search.pop(0))
            q = query.get("q", [""])[0]
            if "environmental_score_score:" in q:
                return httpx.Response(200, json={"hits": [HONEY, PEANUT, NOCCIOLATA]})
            if q.startswith('categories:"') and q.endswith('"'):
                tag = q[len('categories:"') : -1]
                return httpx.Response(200, json={"hits": self.category_products.get(tag, [])})
            return httpx.Response(200, json={"hits": self.search_hits.get(q.lower(), [])})
        return httpx.Response(404)


@pytest.fixture
def off():
    return FakeOFF()


@pytest.fixture
def client(tmp_path, off):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        off_base_url="https://off.test",
        search_min_interval_seconds=0,
        product_min_interval_seconds=0,
        min_eco_gain=10,
        cors_origins=["http://localhost:5173"],
    )
    app = create_app(settings, transport=httpx.MockTransport(off))
    with TestClient(app) as test_client:
        yield test_client


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_product_lookup_returns_normalized_product(client):
    body = client.get(f"/api/products/{NUTELLA['code']}").json()
    assert body["name"] == "Nutella"
    assert body["brand"] == "Ferrero"
    assert body["eco"] == {
        "known": True,
        "grade": "f",
        "score": 12,
        "components": [],
        "metrics": {},
    }
    assert body["category"] == "Sweet spreads"
    assert "category_tags" not in body  # internal field is not exposed


def test_product_lookup_is_cached(client, off):
    client.get(f"/api/products/{NUTELLA['code']}")
    client.get(f"/api/products/{NUTELLA['code']}")
    assert off.calls.count(f"/api/v2/product/{NUTELLA['code']}.json") == 1


def test_unknown_barcode_returns_404_and_is_negatively_cached(client, off):
    missing = "9999999999999"
    assert client.get(f"/api/products/{missing}").status_code == 404
    assert client.get(f"/api/products/{missing}").status_code == 404
    assert off.calls.count(f"/api/v2/product/{missing}.json") == 1


def test_invalid_barcode_is_rejected(client):
    assert client.get("/api/products/abc").status_code == 422
    assert client.get("/api/products/123").status_code == 422


def test_alternatives_rank_better_products_in_the_same_category(client):
    body = client.get(f"/api/products/{NUTELLA['code']}/alternatives").json()
    assert body["category"] == "Sweet spreads"
    names = [alt["name"] for alt in body["alternatives"]]
    # PEANUT (60) beats NOCCIOLATA (43). MYSTERY has no score, and HONEY scores higher but is a
    # different kind of product, so neither is suggested.
    assert names == ["Peanut butter", "Nocciolata"]
    assert body["alternatives"][0]["eco_gain"] == 48
    assert body["note"] is None
    assert "Open Food Facts" in body["attribution"]
    assert body["pool_size"] == 5


def test_alternatives_respect_limit(client):
    body = client.get(f"/api/products/{NUTELLA['code']}/alternatives?limit=1").json()
    assert [alt["name"] for alt in body["alternatives"]] == ["Peanut butter"]


def test_alternatives_explain_when_product_has_no_eco_score(client):
    body = client.get(f"/api/products/{MYSTERY['code']}/alternatives").json()
    assert body["alternatives"] == []
    assert "no Eco-Score" in body["note"]


def test_alternatives_explain_when_nothing_beats_the_product(client, off):
    off.category_products["en:sweet-spreads"] = [NUTELLA, NOCCIOLATA]
    body = client.get(f"/api/products/{PEANUT['code']}/alternatives").json()
    assert body["alternatives"] == []
    assert "No similar products" in body["note"]


def test_alternatives_for_a_product_without_specific_category(client, off):
    off.products["5555555555555"] = {
        "code": "5555555555555",
        "product_name": "Plain thing",
        "ecoscore_grade": "c",
        "ecoscore_score": 50,
        "categories_tags": ["en:foods"],
    }
    body = client.get("/api/products/5555555555555/alternatives").json()
    assert body["alternatives"] == []
    assert "no specific category" in body["note"]


def test_search_returns_normalized_results(client):
    body = client.get("/api/search?q=nutella").json()
    assert [p["name"] for p in body["results"]] == ["Nutella"]
    assert "Open Food Facts" in body["attribution"]


def test_search_rejects_too_short_queries(client):
    assert client.get("/api/search?q=a").status_code == 422


def test_top_rated_returns_highest_scores_first(client):
    body = client.get("/api/top-rated?limit=2").json()
    assert [p["name"] for p in body["results"]] == ["Liquid honey", "Peanut butter"]
    assert "Open Food Facts" in body["attribution"]


def test_top_rated_rejects_invalid_category_tag(client):
    assert client.get("/api/top-rated?category=not-a-tag").status_code == 422


def test_upstream_busy_returns_503_with_retry_after(tmp_path, off, monkeypatch):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'busy.db'}",
        off_base_url="https://off.test",
        search_min_interval_seconds=60,
        max_queue_wait_seconds=1,
        product_min_interval_seconds=0,
    )
    app = create_app(settings, transport=httpx.MockTransport(off))
    with TestClient(app) as client:
        assert client.get("/api/search?q=nutella").status_code == 200
        # A second, different search would have to wait ~60s, which is over the 1s budget.
        response = client.get("/api/search?q=peanut")
        assert response.status_code == 503
        assert int(response.headers["Retry-After"]) >= 1


def test_upstream_failure_returns_502(tmp_path, off, monkeypatch):
    async def no_sleep(_):
        return None

    monkeypatch.setattr(openfoodfacts.asyncio, "sleep", no_sleep)
    off.status_for_search = [503, 503, 503, 503]
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'down.db'}",
        off_base_url="https://off.test",
        search_min_interval_seconds=0,
        product_min_interval_seconds=0,
    )
    app = create_app(settings, transport=httpx.MockTransport(off))
    with TestClient(app) as client:
        response = client.get("/api/search?q=nutella")
        assert response.status_code == 502


def test_client_retries_transient_errors_then_succeeds(tmp_path, off, monkeypatch):
    async def no_sleep(_):
        return None

    monkeypatch.setattr(openfoodfacts.asyncio, "sleep", no_sleep)
    off.status_for_search = [503, 503]
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'retry.db'}",
        off_base_url="https://off.test",
        search_min_interval_seconds=0,
        product_min_interval_seconds=0,
    )
    client = OpenFoodFactsClient(settings, transport=httpx.MockTransport(off))
    products = asyncio.run(client.search_text("nutella"))
    assert [p["code"] for p in products] == [NUTELLA["code"]]
    assert len(off.calls) == 3  # two 503s, then success


def test_throttle_spaces_requests_and_refuses_long_queues():
    async def scenario():
        throttle = Throttle(min_interval=0.0, max_wait=1.0)
        await throttle.acquire()
        await throttle.acquire()  # zero interval: no waiting

        strict = Throttle(min_interval=30.0, max_wait=1.0)
        await strict.acquire()
        with pytest.raises(UpstreamBusy):
            await strict.acquire()

    asyncio.run(scenario())


def test_stale_cache_is_served_when_open_food_facts_is_down(tmp_path, off, monkeypatch):
    async def no_sleep(_):
        return None

    monkeypatch.setattr(openfoodfacts.asyncio, "sleep", no_sleep)
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'stale.db'}",
        off_base_url="https://off.test",
        search_min_interval_seconds=0,
        product_min_interval_seconds=0,
        product_ttl_seconds=0,  # every cached entry is immediately "expired"
    )
    app = create_app(settings, transport=httpx.MockTransport(off))
    with TestClient(app) as client:
        assert client.get(f"/api/products/{NUTELLA['code']}").status_code == 200
        off.fail_products = True
        response = client.get(f"/api/products/{NUTELLA['code']}")
        assert response.status_code == 200
        assert response.json()["name"] == "Nutella"


def test_failure_without_any_cached_copy_still_returns_502(tmp_path, off, monkeypatch):
    async def no_sleep(_):
        return None

    monkeypatch.setattr(openfoodfacts.asyncio, "sleep", no_sleep)
    off.fail_products = True
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'cold.db'}",
        off_base_url="https://off.test",
        product_min_interval_seconds=0,
    )
    app = create_app(settings, transport=httpx.MockTransport(off))
    with TestClient(app) as client:
        assert client.get(f"/api/products/{NUTELLA['code']}").status_code == 502
