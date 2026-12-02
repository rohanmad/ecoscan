import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { ApiError, api, type AlternativesResponse } from "../api";
import { EcoBadge } from "../components/EcoBadge";
import { ProductThumb } from "../components/ProductThumb";
import { ScoreMeter } from "../components/ScoreMeter";
import { novaLabel, nutriLabel, scoreLabel } from "../format";
import { useBasket } from "../useBasket";

type State =
  | { status: "loading" }
  | { status: "error"; message: string; retryAfter: number | null }
  | { status: "ready"; data: AlternativesResponse };

export function ProductPage() {
  const { code = "" } = useParams();
  const [state, setState] = useState<State>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [scoreTab, setScoreTab] = useState<"eco" | "health">("eco");
  const basket = useBasket();

  useEffect(() => {
    let cancelled = false;
    setState({ status: "loading" });
    api
      .alternatives(code, 5)
      .then((data) => {
        if (!cancelled) setState({ status: "ready", data });
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        if (err instanceof ApiError) {
          setState({ status: "error", message: err.message, retryAfter: err.retryAfter });
        } else {
          setState({ status: "error", message: "Something went wrong.", retryAfter: null });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [code, attempt]);

  if (state.status === "loading") {
    return (
      <section className="card loading-card">
        <div className="pulse-bar" />
        <p className="muted">Looking up barcode {code} and finding swaps…</p>
      </section>
    );
  }

  if (state.status === "error") {
    const notFound = state.message.toLowerCase().includes("no product");
    return (
      <section className="card empty-state">
        <h1>{notFound ? "Product not found" : "Couldn't load this product"}</h1>
        <p className="error">{state.message}</p>
        {state.retryAfter !== null && (
          <p className="muted">Try again in about {state.retryAfter} seconds.</p>
        )}
        <div className="actions">
          {!notFound && (
            <button type="button" onClick={() => setAttempt((n) => n + 1)}>
              Try again
            </button>
          )}
          <Link to="/" className="button-link secondary">
            Back to search
          </Link>
        </div>
      </section>
    );
  }

  const { product, alternatives, note, category } = state.data;
  const inBasket = basket.contains(product.code);
  const nutri = nutriLabel(product.nutri_grade);
  const nova = novaLabel(product.nova_group);

  return (
    <div className="stack">
      <div className="breadcrumb">
        <Link to="/">← Back to search</Link>
        <span className="muted">Barcode {product.code}</span>
      </div>

      <section className="card product-hero">
        <div className="thumb-frame">
          <ProductThumb name={product.name} imageUrl={product.image_url} />
        </div>
        <div className="product-info">
          <p className="eyebrow">{category ?? "Grocery product"}</p>
          <h1 className="product-title">{product.name || "Unnamed product"}</h1>
          <p className="muted">
            {[product.brand, product.quantity].filter(Boolean).join(" · ") || "No brand listed"}
          </p>

          <div className="dual-scores">
            <div className="score-tile">
              <span className="score-tile-label">Eco Score</span>
              <EcoBadge score={product.eco.score} grade={product.eco.grade} size="large" />
              <ScoreMeter score={product.eco.score} compact />
            </div>
            <div className="score-tile">
              <span className="score-tile-label">Health Score</span>
              <EcoBadge
                score={product.health?.score ?? null}
                grade={product.health?.grade ?? null}
                size="large"
              />
              <ScoreMeter score={product.health?.score ?? null} compact />
            </div>
          </div>

          <div className="badges">
            {nutri && <span className="pill">{nutri}</span>}
            {nova && (
              <span className="pill" title={nova}>
                {nova.split(":")[0]}
              </span>
            )}
          </div>

          <p className="muted score-caption">
            {product.eco.known
              ? `${scoreLabel(product.eco.score)} · Both scores are computed on a 0–100 scale from product lifecycle, packaging, nutrition, and ingredient data.`
              : "Not enough environmental data in Open Food Facts to compute an Eco Score for this product."}
          </p>

          <div className="actions">
            <button
              type="button"
              className={inBasket ? "secondary" : undefined}
              onClick={() => (inBasket ? basket.remove(product.code) : basket.add(product))}
            >
              {inBasket ? "Saved in basket" : "Add to basket"}
            </button>
            {inBasket && (
              <Link to="/basket" className="button-link secondary">
                View basket
              </Link>
            )}
          </div>
        </div>
      </section>

      {((product.eco.components && product.eco.components.length > 0) ||
        (product.health?.components && product.health.components.length > 0)) && (
        <section className="card">
          <div className="section-head">
            <h2>Score breakdown</h2>
            <div className="segmented" role="tablist" aria-label="Score breakdown">
              <button
                type="button"
                role="tab"
                aria-selected={scoreTab === "eco"}
                className={scoreTab === "eco" ? "active" : ""}
                onClick={() => setScoreTab("eco")}
              >
                Eco ({product.eco.score ?? "–"})
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={scoreTab === "health"}
                className={scoreTab === "health" ? "active" : ""}
                onClick={() => setScoreTab("health")}
              >
                Health ({product.health?.score ?? "–"})
              </button>
            </div>
          </div>

          {scoreTab === "eco" ? (
            <>
              <p className="muted section-sub">
                Weighted 5-pillar model combining log-scaled carbon intensity (Agribalyse LCA),
                packaging circularity, ingredient footprint, certifications, and processing energy.
              </p>
              {product.eco.metrics?.co2_per_kg != null && (
                <div className="metric-strip">
                  <span className="meta-pill">
                    Carbon: ~{product.eco.metrics.co2_per_kg} kg CO₂e / kg
                  </span>
                </div>
              )}
              <PillarList
                components={product.eco.components ?? []}
                total={product.eco.score}
                label="Eco Score"
              />
            </>
          ) : (
            <>
              <p className="muted section-sub">
                Weighted 4-pillar model combining per-100g nutrition (sugars, saturated fat, salt,
                fiber, protein), NOVA processing level, additives &amp; E-numbers, and ingredient
                quality.
              </p>
              {product.health?.metrics && (
                <div className="metric-strip">
                  {product.health.metrics.sugars_100g != null && (
                    <span className="meta-pill">
                      Sugar: {product.health.metrics.sugars_100g}g / 100g
                    </span>
                  )}
                  {product.health.metrics.saturated_fat_100g != null && (
                    <span className="meta-pill">
                      Sat. fat: {product.health.metrics.saturated_fat_100g}g
                    </span>
                  )}
                  {product.health.metrics.salt_100g != null && (
                    <span className="meta-pill">
                      Salt: {product.health.metrics.salt_100g}g
                    </span>
                  )}
                  {product.health.metrics.fiber_100g != null && (
                    <span className="meta-pill">
                      Fiber: {product.health.metrics.fiber_100g}g
                    </span>
                  )}
                  {product.health.metrics.proteins_100g != null && (
                    <span className="meta-pill">
                      Protein: {product.health.metrics.proteins_100g}g
                    </span>
                  )}
                </div>
              )}
              <PillarList
                components={product.health?.components ?? []}
                total={product.health?.score ?? null}
                label="Health Score"
              />
            </>
          )}
        </section>
      )}

      <section className="card">
        <div className="section-head">
          <h2>Greener alternatives</h2>
          {alternatives.length > 0 && (
            <span className="muted">From {state.data.pool_size} popular items</span>
          )}
        </div>

        {alternatives.length > 0 ? (
          <>
            <p className="muted section-sub">
              Similar products in this category that score at least 10 Eco-Score points higher.
            </p>
            <ul className="product-list">
              {alternatives.map((alt, index) => {
                const altNutri = nutriLabel(alt.nutri_grade);
                return (
                  <li key={alt.code}>
                    <Link
                      to={`/p/${alt.code}`}
                      className={`product-row alt-row ${index === 0 ? "top-pick" : ""}`}
                    >
                      <ProductThumb name={alt.name} imageUrl={alt.image_url} />
                      <span className="product-meta">
                        <span className="alt-title-line">
                          <strong>{alt.name || "Unnamed product"}</strong>
                          {index === 0 && <span className="best-tag">Best swap</span>}
                        </span>
                        <span className="muted">
                          {[alt.brand, alt.quantity].filter(Boolean).join(" · ") || "Unknown brand"}
                        </span>
                        <span className="alt-pills">
                          <span className="gain-pill">+{alt.eco_gain} Eco</span>
                          {alt.health?.known && alt.health.score !== null && (
                            <span className="meta-pill">
                              Health {alt.health.grade?.toUpperCase() ?? ""} · {alt.health.score}/100
                            </span>
                          )}
                          <span className="meta-pill">
                            {Math.round(alt.similarity * 100)}% category match
                          </span>
                          {altNutri && <span className="meta-pill">{altNutri}</span>}
                        </span>
                        <ScoreMeter
                          score={alt.eco.score}
                          compareTo={product.eco.score}
                          compact
                        />
                      </span>
                      <EcoBadge score={alt.eco.score} grade={alt.eco.grade} />
                    </Link>
                  </li>
                );
              })}
            </ul>
          </>
        ) : (
          <p className="muted">{note ?? "No alternatives found."}</p>
        )}
      </section>
    </div>
  );
}

function PillarList({
  components,
  total,
  label,
}: {
  components: NonNullable<AlternativesResponse["product"]["eco"]["components"]>;
  total: number | null;
  label: string;
}) {
  if (components.length === 0) {
    return <p className="muted">Not enough product data to compute a {label} breakdown.</p>;
  }
  return (
    <ul className="breakdown-list">
      {components.map((c) => {
        const tone = c.score >= 65 ? "pos" : c.score < 40 ? "neg" : "neutral";
        return (
          <li key={c.name} className="breakdown-row">
            <span className="breakdown-text">
              <strong>
                {c.name} <span className="weight-tag">{Math.round(c.weight * 100)}%</span>
              </strong>
              <span className="muted">{c.detail}</span>
            </span>
            <span className="pillar-right">
              <span className={`pts ${tone}`}>{c.score}/100</span>
              <span className="muted contrib">+{c.weighted}</span>
            </span>
          </li>
        );
      })}
      <li className="breakdown-row total-row">
        <span className="breakdown-text">
          <strong>Weighted {label}</strong>
        </span>
        <span className="pts total">{total ?? "–"} / 100</span>
      </li>
    </ul>
  );
}
