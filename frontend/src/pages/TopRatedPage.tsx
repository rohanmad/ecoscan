import { useEffect, useState } from "react";
import { Link } from "react-router";
import { ApiError, api, type Product } from "../api";
import { EcoBadge } from "../components/EcoBadge";
import { ProductThumb } from "../components/ProductThumb";
import { ScoreMeter } from "../components/ScoreMeter";
import { nutriLabel } from "../format";

type SortMode = "eco" | "health" | "both";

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
  const [sort, setSort] = useState<SortMode>("eco");
  const [state, setState] = useState<State>({ status: "loading" });

  useEffect(() => {
    let cancelled = false;
    setState({ status: "loading" });
    api
      .topRated(category || undefined, sort, 20)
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
  }, [category, sort]);

  return (
    <div className="stack">
      <section className="card">
        <div className="section-head">
          <div>
            <p className="kicker">Leaderboard · Open Food Facts</p>
            <h1 className="display-sm top-title">Top Rated Groceries</h1>
          </div>
          <div className="segmented" role="tablist" aria-label="Rank by">
            <button
              type="button"
              role="tab"
              aria-selected={sort === "eco"}
              className={sort === "eco" ? "active" : ""}
              onClick={() => setSort("eco")}
            >
              Eco
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={sort === "health"}
              className={sort === "health" ? "active" : ""}
              onClick={() => setSort("health")}
            >
              Health
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={sort === "both"}
              className={sort === "both" ? "active" : ""}
              onClick={() => setSort("both")}
            >
              Both
            </button>
          </div>
        </div>

        <p className="muted section-sub">
          {sort === "eco"
            ? "Popular products with the highest Eco-Scores. Click any item to see its full Eco and Health breakdowns."
            : sort === "health"
              ? "Popular products with the highest Health Scores based on nutrition, NOVA processing, and additives."
              : "Best all-around groceries scoring high on both Eco and Health."}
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
          <p className="muted">Loading top-rated items…</p>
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
                const primaryScore =
                  sort === "health" ? (product.health?.score ?? null) : product.eco.score;
                const primaryGrade =
                  sort === "health" ? (product.health?.grade ?? null) : product.eco.grade;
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
                          {sort !== "health" &&
                            product.health?.known &&
                            product.health.score !== null && (
                              <span className="meta-pill">
                                Health {product.health.grade?.toUpperCase() ?? ""} ·{" "}
                                {product.health.score}/100
                              </span>
                            )}
                          {sort === "health" && product.eco.known && product.eco.score !== null && (
                            <span className="meta-pill">
                              Eco {product.eco.grade?.toUpperCase() ?? ""} · {product.eco.score}/100
                            </span>
                          )}
                          {product.category && (
                            <span className="meta-pill">{product.category}</span>
                          )}
                          {nutri && <span className="meta-pill">{nutri}</span>}
                        </span>
                        <ScoreMeter score={primaryScore} compact />
                      </span>
                      <EcoBadge score={primaryScore} grade={primaryGrade} />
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
