# EcoSwap

Scan a grocery barcode, see its environmental rating (the Open Food Facts **Eco-Score**), and compare it with **similar products that score higher**.

![Product page with alternatives](docs/product-page.png)

EcoSwap is a full-stack app built on real, public product data. It runs locally with one command, and every product detail comes from Open Food Facts.

## What it does

- **Barcode lookup.** Type a barcode, or scan one with the phone camera (EAN-8/13, UPC-A/E).
- **Product name search.** Find products without a barcode.
- **Eco & Health scoring.** Computes a transparent 5-pillar Sustainability Score (carbon intensity, packaging circularity, ingredient footprint, certifications, processing energy) and a 4-pillar Health Score (per-100g nutrition, NOVA processing, additives/E-numbers, ingredient quality), with full weighted breakdowns on every product page.
- **Greener alternatives.** Ranks higher-scoring products from the same kind of food, showing Eco gain, Health Score, and category match percentage for each.
- **Top Rated leaderboard.** Browse the highest-scoring groceries overall or by category, filtered by **Eco**, **Health**, or **Both**.
- **Basket.** Add products to a basket, see your average Eco-Score and projected lift, and apply one-click swaps.

## How alternatives are chosen

1. **Find a comparison pool.** Use the most specific English category Open Food Facts lists for the product, such as "Confectionary based spreads" for Nutella, and fall back to a broader category if the pool is small.
2. **Require a real substitute.** An alternative must share at least half of the product's specific categories. Without this check, honey and jam showed up as "alternatives" to Nutella, because they share a broad category.
3. **Require a meaningful gain.** The alternative must score at least 10 Eco-Score points higher.
4. **Rank.** Sort by Eco-Score, then Nutri-Score, then name. Duplicate listings of the same product are collapsed.

Similarity measures category overlap only. It does not measure taste, price, or nutrition. The app shows the number so you can judge the match yourself.

## Results

Measured by `backend/scripts/evaluate.py` on 60 products sampled at random (fixed seed 42, 12 per category) from five categories: sweet spreads, peanut butters, oat milks, yogurts, and pasta. The cold pass started with an empty cache. The warm pass repeated the same products against the populated cache. Full run output is in `backend/scripts/results/`.

| Metric | Cold (empty cache) | Warm (cached) |
| --- | --- | --- |
| Requests that returned data | 56 / 60 (93.3%) | 60 / 60 (100%) |
| Products with an Eco-Score | 91.1% | 91.7% |
| Scored products with at least one greener, similar alternative | 88.2% | 87.3% |
| Median Eco-Score gain of the top alternative | +25 | +24.5 |
| Latency p50 / p95 | 3.0 s / 22.9 s | 1.9 ms / 5.9 ms |

The cold failures are Open Food Facts returning HTTP 503 after the app's retries ran out. They are the upstream service's availability, not a bug in EcoSwap. Once a product or category has been fetched, the app serves the last known data even if the upstream is down.

## Architecture

```
React (Vite + TypeScript)  ──/api──▶  FastAPI  ──▶  Open Food Facts API
  camera scanner (html5-qrcode)        │             (throttled, retried)
  basket in localStorage               ▼
                                 SQLite cache
                                 (TTL, stale fallback)
```

- **Backend (`backend/`).** FastAPI with a pure domain layer (`app/domain.py`) for normalization and ranking, so the logic is tested without network or database access. Open Food Facts calls are throttled to a configurable rate, retried with exponential backoff, and cached with a TTL. If the upstream fails, the last cached copy is served.
- **Frontend (`frontend/`).** React 19, React Router, and a lazy-loaded camera scanner, which keeps the main bundle at about 88 kB gzipped. The basket is stored in `localStorage`, so there are no accounts.
- **Deployment.** `docker-compose.yml` runs the API and an nginx server that serves the built app and proxies `/api`.

## Run it locally

Backend (Python 3.12+ and [uv](https://docs.astral.sh/uv/)):

```bash
cd backend
cp .env.example .env          # set ECOSWAP_USER_AGENT to include a contact
uv sync
uv run uvicorn app.main:create_app --factory --port 8000
```

Frontend (Node 22+):

```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173, proxies /api to :8000
```

With Docker: `docker compose up --build`, then open http://localhost:8080. (The Docker files are written but not yet verified by a build; the local setup above is the tested path.)

## API

| Method and path | Returns |
| --- | --- |
| `GET /api/products/{barcode}` | One product: name, brand, Eco-Score, Nutri-Score, NOVA, image |
| `GET /api/products/{barcode}/alternatives?limit=5` | The product, its comparison category, ranked alternatives, and a note when there are none |
| `GET /api/search?q=oat%20milk&limit=12` | Matching products via Open Food Facts Search-a-licious |
| `GET /api/top-rated?sort=both&category=en:oat-milks` | Top-rated groceries ranked by `eco`, `health`, or `both` |
| `GET /api/health` | Liveness |

Errors: `404` unknown barcode, `422` malformed barcode, `502` Open Food Facts unavailable with no cached copy, `503` with `Retry-After` when our own request queue is full.

## Testing and CI

- **Backend (38 tests).** Unit tests for the 5-pillar Eco Score, 4-pillar Health Score, normalization, category selection, similarity, and brand-diverse ranking. API tests run against a fake Open Food Facts transport, covering caching, negative caching, throttling, retries, stale fallback, top-rated ranking, and error responses.
- **Frontend (11 tests).** Basket storage, in-place swap and projection math, and formatting helpers.
- **CI.** `.github/workflows/ci.yml` runs lint, format check, tests, typecheck, and build for both halves on every push.

## Limitations

- **Eco-Score is an estimate.** It is Open Food Facts' score, calculated from product data such as ingredients, packaging, and origin. It is not a measured lifecycle analysis of the product. Products without enough data show "no Eco-Score" and are never compared.
- **Similarity is category overlap.** It does not capture taste, price, availability, or nutrition. A higher-scoring alternative can be less healthy or more expensive.
- **Coverage depends on Open Food Facts.** Products are only as complete as the community database, and coverage varies a lot by country.
- **Category choice is a heuristic.** Open Food Facts category tags are not a strict hierarchy, so the app tries the most specific English tag first and falls back once. This occasionally produces a broader or narrower pool than ideal.
- **Upstream rate limits.** Open Food Facts asks API users to keep request rates modest. The app throttles search to one request every 6 seconds by default and caches heavily. Cold lookups are slow as a result.
- **Camera scanning** uses the browser camera API and `html5-qrcode`. Typed barcodes are the tested path in this repo.

## Data and attribution

Product data comes from [Open Food Facts](https://world.openfoodfacts.org), licensed under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/). Product images are subject to their own licenses on Open Food Facts. Attribution appears in the alternatives and search API responses and in the app footer. Please keep it if you reuse the data.

## License

MIT. See [LICENSE](LICENSE).
