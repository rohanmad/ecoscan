"""Measure EcoSwap on real Open Food Facts products.

It samples products at random from several grocery categories, asks a running EcoSwap API for each
product's alternatives, and reports coverage, match rate, score gains, and latency. Each pass runs
twice: the first pass is cold (empty cache) and the second is warm, so both are reported.

Usage (with the API running on localhost:8000):
    uv run python scripts/evaluate.py --per-category 12
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import statistics
import time
from pathlib import Path
from typing import Any

import httpx

OFF_BASE = "https://world.openfoodfacts.org"
USER_AGENT = "EcoSwap/0.1 (personal project; evaluation script)"
CATEGORIES = [
    "en:sweet-spreads",
    "en:peanut-butters",
    "en:oat-milks",
    "en:yogurts",
    "en:pasta",
]
RESULTS_DIR = Path(__file__).parent / "results"


def sample_products(per_category: int, seed: int) -> list[dict[str, Any]]:
    """Pull one page per category from Open Food Facts and sample from it."""
    rng = random.Random(seed)
    sampled: list[dict[str, Any]] = []
    with httpx.Client(base_url=OFF_BASE, headers={"User-Agent": USER_AGENT}, timeout=60) as off:
        for category in CATEGORIES:
            products: list[dict[str, Any]] = []
            for attempt in range(5):
                response = off.get(
                    "/api/v2/search",
                    params={
                        "categories_tags": category,
                        "fields": "code,product_name",
                        "page_size": 100,
                    },
                )
                if response.status_code == 200:
                    products = response.json().get("products", [])
                    break
                time.sleep(4 * (attempt + 1))
            usable = [p for p in products if p.get("code") and p.get("product_name")]
            picks = rng.sample(usable, min(per_category, len(usable)))
            for product in picks:
                sampled.append(
                    {"code": product["code"], "name": product["product_name"], "category": category}
                )
            print(f"sampled {len(picks)} from {category} (page had {len(products)})")
            time.sleep(6.5)  # stay under the search rate limit
    return sampled


def run_pass(api: httpx.Client, products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for product in products:
        started = time.perf_counter()
        try:
            response = api.get(f"/api/products/{product['code']}/alternatives", params={"limit": 5})
            status = response.status_code
            body = response.json() if status == 200 else {}
        except httpx.HTTPError:
            status, body = 0, {}
        elapsed_ms = (time.perf_counter() - started) * 1000

        alternatives = body.get("alternatives", [])
        top = alternatives[0] if alternatives else None
        rows.append(
            {
                "code": product["code"],
                "name": product["name"],
                "category": product["category"],
                "status": status,
                "latency_ms": round(elapsed_ms, 1),
                "eco_known": bool(body.get("product", {}).get("eco", {}).get("known")),
                "alternative_count": len(alternatives),
                "top_gain": top["eco_gain"] if top else None,
                "top_similarity": top["similarity"] if top else None,
                "pool_size": body.get("pool_size", 0),
            }
        )
        print(f"  {status} {elapsed_ms:7.0f}ms  alts={len(alternatives)}  {product['name'][:40]}")
    return rows


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * (len(ordered) - 1))))
    return round(ordered[index], 1)


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    ok = [r for r in rows if r["status"] == 200]
    scored = [r for r in ok if r["eco_known"]]
    matched = [r for r in scored if r["alternative_count"] > 0]
    gains = [r["top_gain"] for r in matched]
    sims = [r["top_similarity"] for r in matched]
    latencies = [r["latency_ms"] for r in ok]
    return {
        "requests": len(rows),
        "http_200": len(ok),
        "upstream_or_other_errors": len(rows) - len(ok),
        "eco_score_coverage_pct": round(100 * len(scored) / len(ok), 1) if ok else None,
        "products_with_alternative_pct": round(100 * len(matched) / len(scored), 1)
        if scored
        else None,
        "median_alternatives_per_product": statistics.median(r["alternative_count"] for r in scored)
        if scored
        else None,
        "median_top_eco_gain": statistics.median(gains) if gains else None,
        "median_top_similarity_pct": round(100 * statistics.median(sims), 1) if sims else None,
        "latency_p50_ms": percentile(latencies, 50),
        "latency_p95_ms": percentile(latencies, 95),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--per-category", type=int, default=12)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    products = sample_products(args.per_category, args.seed)
    print(f"\nTotal sampled: {len(products)} products across {len(CATEGORIES)} categories\n")

    with httpx.Client(base_url=args.base_url, timeout=180) as api:
        print("Cold pass (empty cache):")
        cold_rows = run_pass(api, products)
        print("\nWarm pass (cache populated):")
        warm_rows = run_pass(api, products)

    report = {
        "run_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "seed": args.seed,
        "per_category": args.per_category,
        "categories": CATEGORIES,
        "cold": summarize(cold_rows),
        "warm": summarize(warm_rows),
        "rows": cold_rows,
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%d-%H%M%S")
    out = RESULTS_DIR / f"eval-{stamp}.json"
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps({"cold": report["cold"], "warm": report["warm"]}, indent=2))
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()
