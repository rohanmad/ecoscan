import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { ApiError, api, type AlternativesResponse } from "../api";
import { EcoBadge } from "../components/EcoBadge";
import { ProductThumb } from "../components/ProductThumb";
import { novaLabel, nutriLabel, scoreLabel, similarityLabel } from "../format";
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
      <section className="card">
        <p className="muted">Looking up {code}…</p>
      </section>
    );
  }

  if (state.status === "error") {
    const notFound = state.message.toLowerCase().includes("no product");
    return (
      <section className="card">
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

  const { product, alternatives, note, category, attribution } = state.data;
  const inBasket = basket.contains(product.code);
  const nutri = nutriLabel(product.nutri_grade);
  const nova = novaLabel(product.nova_group);

  return (
    <div className="stack">
      <section className="card product-hero">
        <ProductThumb name={product.name} imageUrl={product.image_url} />
        <div className="product-info">
          <p className="eyebrow">{category ?? "Grocery product"}</p>
          <h1>{product.name || "Unnamed product"}</h1>
          <p className="muted">
            {[product.brand, product.quantity].filter(Boolean).join(" · ") || "No brand listed"}
          </p>
          <div className="badges">
            <EcoBadge score={product.eco.score} grade={product.eco.grade} size="large" />
            {nutri && <span className="pill">{nutri}</span>}
            {nova && <span className="pill" title={nova}>{nova.split(":")[0]}</span>}
          </div>
          <p className="muted">
            {product.eco.known
              ? `${scoreLabel(product.eco.score)}. Eco-Score is Open Food Facts' 0 to 100 environmental rating, where higher is better.`
              : "Open Food Facts has no Eco-Score for this product, so it can't be compared."}
          </p>
          <div className="actions">
            <button
              type="button"
              className={inBasket ? "secondary" : undefined}
              onClick={() => (inBasket ? basket.remove(product.code) : basket.add(product))}
            >
              {inBasket ? "Remove from basket" : "Add to basket"}
            </button>
          </div>
        </div>
      </section>

      <section className="card">
        <h2>Greener alternatives</h2>
        {alternatives.length > 0 ? (
          <>
            <p className="muted">
              Products from the same category with a higher Eco-Score, best first. The percentage
              shows how many of the product's categories the alternative also has, so you can tell
              a true substitute from a loose match.
            </p>
            <ul className="product-list">
              {alternatives.map((alt) => (
                <li key={alt.code}>
                  <Link to={`/p/${alt.code}`} className="product-row">
                    <ProductThumb name={alt.name} imageUrl={alt.image_url} />
                    <span className="product-meta">
                      <strong>{alt.name || "Unnamed product"}</strong>
                      <span className="muted">
                        {alt.brand ?? "Unknown brand"} · {similarityLabel(alt.similarity)}
                      </span>
                      <span className="gain">+{alt.eco_gain} Eco-Score points</span>
                    </span>
                    <EcoBadge score={alt.eco.score} grade={alt.eco.grade} />
                  </Link>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="muted">{note ?? "No alternatives found."}</p>
        )}
        <p className="fineprint">
          Compared against {state.data.pool_size} products in the category. {attribution}
        </p>
      </section>
    </div>
  );
}
