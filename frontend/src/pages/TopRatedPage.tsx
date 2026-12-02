import { useEffect, useState } from "react";
import { Link } from "react-router";
import { ApiError, api, type Product } from "../api";
import { EcoBadge } from "../components/EcoBadge";
import { ProductThumb } from "../components/ProductThumb";
import { ScoreMeter } from "../components/ScoreMeter";
import { nutriLabel } from "../format";

const CATEGORIES = [
  { label: "All categories", tag: "" },
  { label: "Oat milks", tag: "en:oat-milks" },
  { label: "Yogurts", tag: "en:yogurts" },
  { label: "Pasta", tag: "en:pasta" },
  { label: "Breads", tag: "en:breads" },
  { label: "Cereals", tag: "en:breakfast-cereals" },
  { label: "Peanut butters", tag: "en:peanut-butters" },
  { label: "Sweet spreads", tag: "en:sweet-spreads" },
];

type State =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; items: Product[] };

export function TopRatedPage() {
  const [category, setCategory] = useState("");
  const [state, setState] = useState<State>({ status: "loading" });

  useEffect(() => {
    let cancelled = false;
    setState({ status: "loading" });
    api
      .topRated(category || undefined, 20)
      .then((res) => {
        if (!cancelled) setState({ status: "ready", items: res.results });
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        const message =
          err instanceof ApiError ? err.message : "Couldn't load top-rated products.";
        setState({ status: "error", message });
      });
    return () => {
      cancelled = true;
    };
  }, [category]);

  return (
    <div className="stack">
      <section className="card">
        <p className="kicker">Leaderboard · Open Food Facts</p>
        <h1 className="display-sm top-title">Highest Eco-Rated Groceries</h1>
        <p className="muted section-sub">
          Popular products with the highest Eco-Scores (A and A+). Click any item to see its full
          score breakdown.
        </p>

        <div className="filter-chips" role="tablist" aria-label="Filter by category">
          {CATEGORIES.map((c) => (
            <button
              key={c.tag || "all"}
              type="button"
              role="tab"
              aria-selected={category === c.tag}
              className={`chip-button ${category === c.tag ? "active" : ""}`}
              onClick={() => setCategory(c.tag)}
            >
              {c.label}
            </button>
          ))}
        </div>
      </section>

      {state.status === "loading" && (
        <section className="card loading-card">
          <div className="pulse-bar" />
          <p className="muted">Loading top eco-rated items…</p>
        </section>
      )}

      {state.status === "error" && (
        <section className="card">
          <p className="error">{state.message}</p>
        </section>
      )}

      {state.status === "ready" && (
        <section className="card">
          {state.items.length === 0 ? (
            <p className="muted">No high-scoring products found in this category yet.</p>
          ) : (
            <ul className="product-list">
              {state.items.map((product, index) => {
                const nutri = nutriLabel(product.nutri_grade);
                return (
                  <li key={product.code}>
                    <Link to={`/p/${product.code}`} className="product-row">
                      <span className="rank-num" aria-hidden="true">
                        {index + 1}
                      </span>
                      <ProductThumb name={product.name} imageUrl={product.image_url} />
                      <span className="product-meta">
                        <strong>{product.name || "Unnamed product"}</strong>
                        <span className="muted">
                          {[product.brand, product.quantity].filter(Boolean).join(" · ") ||
                            "Unknown brand"}
                        </span>
                        <span className="alt-pills">
                          {product.category && (
                            <span className="meta-pill">{product.category}</span>
                          )}
                          {nutri && <span className="meta-pill">{nutri}</span>}
                        </span>
                        <ScoreMeter score={product.eco.score} compact />
                      </span>
                      <EcoBadge score={product.eco.score} grade={product.eco.grade} />
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
