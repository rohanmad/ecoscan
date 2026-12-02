import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { api, type Alternative } from "../api";
import { EcoBadge } from "../components/EcoBadge";
import { ProductThumb } from "../components/ProductThumb";
import { summarizeBasket } from "../basket";
import { pluralize } from "../format";
import { useBasket } from "../useBasket";

type TopPick = { status: "loading" } | { status: "none" } | { status: "found"; alt: Alternative } | { status: "error" };

export function BasketPage() {
  const { items, remove } = useBasket();
  const [picks, setPicks] = useState<Record<string, TopPick>>({});

  // Fetch each item's top swap one at a time, so we stay gentle on the free Open Food Facts API.
  const codesKey = items.map((item) => item.code).join(",");
  useEffect(() => {
    let cancelled = false;
    const codes = codesKey ? codesKey.split(",") : [];
    (async () => {
      for (const code of codes) {
        if (cancelled) return;
        setPicks((prev) => (prev[code] ? prev : { ...prev, [code]: { status: "loading" } }));
        try {
          const response = await api.alternatives(code, 1);
          const alt = response.alternatives[0];
          if (!cancelled) {
            setPicks((prev) => ({
              ...prev,
              [code]: alt ? { status: "found", alt } : { status: "none" },
            }));
          }
        } catch {
          if (!cancelled) setPicks((prev) => ({ ...prev, [code]: { status: "error" } }));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [codesKey]);

  const topGainByCode = useMemo(() => {
    const gains: Record<string, number> = {};
    for (const [code, pick] of Object.entries(picks)) {
      if (pick.status === "found") gains[code] = pick.alt.eco_gain;
    }
    return gains;
  }, [picks]);

  const summary = summarizeBasket(items, topGainByCode);

  if (items.length === 0) {
    return (
      <section className="card">
        <h1>Your basket is empty</h1>
        <p className="muted">
          Add products from a product page to see your average Eco-Score and the swaps that would
          improve it.
        </p>
        <Link to="/" className="button-link">
          Find a product
        </Link>
      </section>
    );
  }

  return (
    <div className="stack">
      <section className="card">
        <h1>Your basket</h1>
        <div className="stats">
          <Stat label="Items" value={String(summary.itemCount)} />
          <Stat
            label="Average Eco-Score"
            value={summary.averageScore === null ? "–" : `${summary.averageScore}/100`}
          />
          <Stat
            label="If you made every swap"
            value={
              summary.averageAfterSwaps === null
                ? "–"
                : `${summary.averageAfterSwaps}/100`
            }
          />
        </div>
        <p className="muted">
          {summary.scoredCount === 0
            ? "None of these products has an Eco-Score yet."
            : `${pluralize(summary.swappableCount, "item")} of ${pluralize(
                summary.scoredCount,
                "scored item",
              )} ${summary.swappableCount === 1 ? "has" : "have"} a greener swap. The second figure assumes you switch each of those to its top pick. It is a projection, not a measured result.`}
        </p>
      </section>

      <section className="card">
        <ul className="product-list">
          {items.map((item) => {
            const pick = picks[item.code];
            return (
              <li key={item.code} className="basket-row">
                <Link to={`/p/${item.code}`} className="product-row">
                  <ProductThumb name={item.name} imageUrl={item.image_url} />
                  <span className="product-meta">
                    <strong>{item.name || "Unnamed product"}</strong>
                    <span className="muted">{item.brand ?? "Unknown brand"}</span>
                    <PickLine pick={pick} />
                  </span>
                  <EcoBadge score={item.eco_score} grade={item.eco_grade} />
                </Link>
                <button type="button" className="secondary small" onClick={() => remove(item.code)}>
                  Remove
                </button>
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}

function PickLine({ pick }: { pick: TopPick | undefined }) {
  if (!pick || pick.status === "loading") return <span className="muted">Finding a swap…</span>;
  if (pick.status === "error") return <span className="muted">Couldn't load a swap right now.</span>;
  if (pick.status === "none") return <span className="muted">No greener swap found.</span>;
  return (
    <span className="gain">
      Top swap: {pick.alt.name} (+{pick.alt.eco_gain})
    </span>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="stat">
      <span className="stat-value">{value}</span>
      <span className="stat-label">{label}</span>
    </div>
  );
}
