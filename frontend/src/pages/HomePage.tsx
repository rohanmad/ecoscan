import { type FormEvent, Suspense, lazy, useState } from "react";
import { useNavigate } from "react-router";
import { ApiError, api, isBarcode, type Product } from "../api";
import { EcoBadge } from "../components/EcoBadge";
import { ProductThumb } from "../components/ProductThumb";

// The camera library is large, so it loads only when someone opens the scanner.
const Scanner = lazy(() =>
  import("../components/Scanner").then((module) => ({ default: module.Scanner })),
);

export function HomePage() {
  const navigate = useNavigate();
  const [barcode, setBarcode] = useState("");
  const [query, setQuery] = useState("");
  const [scanning, setScanning] = useState(false);
  const [results, setResults] = useState<Product[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function openBarcode(code: string) {
    setError(null);
    const trimmed = code.trim();
    if (!isBarcode(trimmed)) {
      setError("That doesn't look like a product barcode. Barcodes are 8 to 14 digits.");
      return;
    }
    setScanning(false);
    navigate(`/p/${trimmed}`);
  }

  function submitBarcode(event: FormEvent) {
    event.preventDefault();
    openBarcode(barcode);
  }

  async function submitSearch(event: FormEvent) {
    event.preventDefault();
    const term = query.trim();
    if (term.length < 2) {
      setError("Type at least two characters to search.");
      return;
    }
    setError(null);
    setBusy(true);
    try {
      const response = await api.search(term);
      setResults(response.results);
    } catch (err) {
      setResults(null);
      setError(describe(err));
    } finally {
      setBusy(false);
    }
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
      <section className="card hero">
        <h1>Find a greener swap</h1>
        <p className="lead">
          Scan a grocery barcode to see its Eco-Score, then compare it with similar products
          that have a lower environmental impact.
        </p>
        <div className="actions">
          <button type="button" onClick={() => setScanning(true)}>
            Scan with camera
          </button>
        </div>

        <form className="inline-form" onSubmit={submitBarcode}>
          <label htmlFor="barcode">Or type a barcode</label>
          <div className="row">
            <input
              id="barcode"
              inputMode="numeric"
              placeholder="e.g. 3017620422003"
              value={barcode}
              onChange={(e) => setBarcode(e.target.value)}
            />
            <button type="submit" className="secondary">
              Look up
            </button>
          </div>
        </form>
      </section>

      <section className="card">
        <form className="inline-form" onSubmit={submitSearch}>
          <label htmlFor="search">Search by product name</label>
          <div className="row">
            <input
              id="search"
              placeholder="e.g. oat milk, peanut butter"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <button type="submit" className="secondary" disabled={busy}>
              {busy ? "Searching…" : "Search"}
            </button>
          </div>
        </form>

        {error && <p className="error">{error}</p>}

        {results && results.length === 0 && (
          <p className="muted">No products matched. Try a simpler name or a barcode.</p>
        )}

        {results && results.length > 0 && (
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
                    <span className="muted">{product.brand ?? "Unknown brand"}</span>
                  </span>
                  <EcoBadge score={product.eco.score} grade={product.eco.grade} />
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <p className="fineprint">Product data comes from Open Food Facts.</p>
    </div>
  );
}

function describe(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  return "Something went wrong. Please try again.";
}
