import { type FormEvent, Suspense, lazy, useState } from "react";
import { useNavigate } from "react-router";
import { ApiError, api, isBarcode, type Product } from "../api";
import { EcoBadge } from "../components/EcoBadge";
import { ProductThumb } from "../components/ProductThumb";

// The camera library is large, so it loads only when someone opens the scanner.
const Scanner = lazy(() =>
  import("../components/Scanner").then((module) => ({ default: module.Scanner })),
);

const QUICK_PICKS = [
  { label: "Nutella", kind: "barcode" as const, value: "3017620422003" },
  { label: "Oat milk", kind: "search" as const, value: "oat milk" },
  { label: "Peanut butter", kind: "search" as const, value: "peanut butter" },
  { label: "Greek yogurt", kind: "search" as const, value: "greek yogurt" },
];

export function HomePage() {
  const navigate = useNavigate();
  const [input, setInput] = useState("");
  const [scanning, setScanning] = useState(false);
  const [results, setResults] = useState<Product[] | null>(null);
  const [lastQuery, setLastQuery] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function openBarcode(code: string) {
    setError(null);
    const trimmed = code.trim();
    if (!isBarcode(trimmed)) {
      setError("Barcodes are 8 to 14 digits.");
      return;
    }
    setScanning(false);
    navigate(`/p/${trimmed}`);
  }

  async function runSearch(term: string) {
    const clean = term.trim();
    if (clean.length < 2) {
      setError("Type a product name (2+ characters) or an 8–14 digit barcode.");
      return;
    }
    if (isBarcode(clean)) {
      openBarcode(clean);
      return;
    }
    setError(null);
    setBusy(true);
    setLastQuery(clean);
    try {
      const response = await api.search(clean);
      setResults(response.results);
    } catch (err) {
      setResults(null);
      setError(describe(err));
    } finally {
      setBusy(false);
    }
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void runSearch(input);
  }

  function handleQuickPick(pick: (typeof QUICK_PICKS)[number]) {
    if (pick.kind === "barcode") {
      openBarcode(pick.value);
      return;
    }
    setInput(pick.value);
    void runSearch(pick.value);
  }

  if (scanning) {
    return (
      <section className="card">
        <h1>Scan a barcode</h1>
        <Suspense fallback={<p className="muted">Loading camera…</p>}>
          <Scanner onDetected={openBarcode} onCancel={() => setScanning(false)} />
        </Suspense>
      </section>
    );
  }

  return (
    <div className="stack">
      <section className="hero-panel">
        <p className="kicker">Open Food Facts · Live Eco-Scores</p>
        <h1 className="display">Better groceries, one scan away.</h1>
        <p className="lead">
          Look up any packaged food by name or barcode to see its environmental impact and
          discover similar swaps that score higher.
        </p>

        <form className="search-box" onSubmit={handleSubmit}>
          <label htmlFor="lookup" className="sr-only">
            Product name or barcode
          </label>
          <div className="search-field">
            <svg
              className="search-icon"
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              aria-hidden="true"
            >
              <circle cx="11" cy="11" r="7" stroke="currentColor" strokeWidth="2" />
              <path
                d="M20 20l-3.5-3.5"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
              />
            </svg>
            <input
              id="lookup"
              placeholder="Search a product or barcode (e.g. Nutella, oat milk)"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              autoComplete="off"
            />
          </div>
          <div className="search-actions">
            <button type="submit" disabled={busy}>
              {busy ? "Searching…" : isBarcode(input) ? "Look up" : "Search"}
            </button>
            <button
              type="button"
              className="secondary icon-button"
              onClick={() => setScanning(true)}
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M4 7V5a1 1 0 011-1h2M20 7V5a1 1 0 00-1-1h-2M4 17v2a1 1 0 001 1h2M20 17v2a1 1 0 01-1 1h-2M7 9v6M11 9v6M15 9v6M17 9v6"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                />
              </svg>
              Scan
            </button>
          </div>
        </form>

        <div className="quick-picks" aria-label="Try an example">
          <span className="quick-label">Try:</span>
          {QUICK_PICKS.map((pick) => (
            <button
              key={pick.label}
              type="button"
              className="chip-button"
              onClick={() => handleQuickPick(pick)}
            >
              {pick.label}
            </button>
          ))}
        </div>

        {error && <p className="error-banner">{error}</p>}
      </section>

      {results && (
        <section className="card">
          <div className="section-head">
            <h2>
              {results.length > 0
                ? `Results for “${lastQuery}”`
                : `No matches for “${lastQuery}”`}
            </h2>
            {results.length > 0 && <span className="muted">{results.length} found</span>}
          </div>

          {results.length === 0 ? (
            <p className="muted">Try a shorter name, a brand, or the barcode on the package.</p>
          ) : (
            <ul className="product-list">
              {results.map((product) => (
                <li key={product.code}>
                  <button
                    type="button"
                    className="product-row"
                    onClick={() => navigate(`/p/${product.code}`)}
                  >
                    <ProductThumb name={product.name} imageUrl={product.image_url} />
                    <span className="product-meta">
                      <strong>{product.name || "Unnamed product"}</strong>
                      <span className="muted">
                        {[product.brand, product.quantity].filter(Boolean).join(" · ") ||
                          "Unknown brand"}
                      </span>
                    </span>
                    <EcoBadge score={product.eco.score} grade={product.eco.grade} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}

function describe(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  return "Something went wrong. Please try again.";
}
