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

          <div className="badges">
            <EcoBadge score={product.eco.score} grade={product.eco.grade} size="large" />
            {nutri && <span className="pill">{nutri}</span>}
            {nova && (
              <span className="pill" title={nova}>
                {nova.split(":")[0]}
              </span>
            )}
          </div>

          <ScoreMeter score={product.eco.score} />

          <p className="muted score-caption">
            {product.eco.known
              ? `${scoreLabel(product.eco.score)} · Open Food Facts environmental rating (0–100, higher is better).`
              : "Open Food Facts has no Eco-Score for this product yet, so it can't be compared."}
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

      {product.eco.known && product.eco.breakdown && (
        <section className="card">
          <div className="section-head">
            <h2>Why this Eco-Score?</h2>
            {product.eco.breakdown.co2_per_kg !== null && (
              <span className="meta-pill">
                ~{product.eco.breakdown.co2_per_kg} kg CO₂e / kg
              </span>
            )}
          </div>
          <p className="muted section-sub">
            Open Food Facts starts from the Agribalyse lifecycle score for this food type, then
            adds bonuses or penalties for sourcing, packaging, certifications, and threatened
            species.
          </p>
          <ul className="breakdown-list">
            {product.eco.breakdown.base_score !== null && (
              <li className="breakdown-row base-row">
                <span className="breakdown-text">
                  <strong>Lifecycle base (Agribalyse)</strong>
                  {product.eco.breakdown.base_category && (
                    <span className="muted">{product.eco.breakdown.base_category}</span>
                  )}
                </span>
                <span className="pts neutral">{product.eco.breakdown.base_score}</span>
              </li>
            )}
            {product.eco.breakdown.factors.map((factor) => {
              const tone = factor.points > 0 ? "pos" : factor.points < 0 ? "neg" : "neutral";
              const sign = factor.points > 0 ? "+" : "";
              return (
                <li key={factor.label} className="breakdown-row">
                  <span className="breakdown-text">
                    <strong>{factor.label}</strong>
                    {factor.detail && <span className="muted">{factor.detail}</span>}
                  </span>
                  <span className={`pts ${tone}`}>
                    {sign}
                    {factor.points}
                  </span>
                </li>
              );
            })}
            <li className="breakdown-row total-row">
              <span className="breakdown-text">
                <strong>Final Eco-Score</strong>
              </span>
              <span className="pts total">{product.eco.score} / 100</span>
            </li>
          </ul>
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
                          <span className="gain-pill">+{alt.eco_gain} pts</span>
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
