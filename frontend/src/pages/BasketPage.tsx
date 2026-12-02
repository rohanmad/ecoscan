import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { api, type Alternative } from "../api";
import { EcoBadge } from "../components/EcoBadge";
import { ProductThumb } from "../components/ProductThumb";
import { ScoreMeter } from "../components/ScoreMeter";
import { summarizeBasket } from "../basket";
import { pluralize } from "../format";
import { useBasket } from "../useBasket";

type TopPick =
  | { status: "loading" }
  | { status: "none" }
  | { status: "found"; alt: Alternative }
  | { status: "error" };

export function BasketPage() {
  const { items, remove, replace } = useBasket();
  const [picks, setPicks] = useState<Record<string, TopPick>>({});

  // Fetch each item's top swap one at a time, so we stay polite to Open Food Facts.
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
  const lift =
    summary.averageScore !== null && summary.averageAfterSwaps !== null
      ? Math.round((summary.averageAfterSwaps - summary.averageScore) * 10) / 10
      : 0;

  if (items.length === 0) {
    return (
      <section className="card empty-state">
        <p className="kicker">Basket</p>
        <h1 className="display-sm">Your basket is empty</h1>
        <p className="muted">
          Save products from any lookup to see your average Eco-Score and apply greener swaps with
          one click.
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
        <div className="section-head">
          <h1>Your basket</h1>
          <span className="muted">{pluralize(summary.itemCount, "item")}</span>
        </div>

        <div className="stats">
          <Stat
            label="Current average"
            value={summary.averageScore === null ? "–" : `${summary.averageScore}/100`}
          />
          <Stat
            label="With top swaps"
            value={summary.averageAfterSwaps === null ? "–" : `${summary.averageAfterSwaps}/100`}
            accent={lift > 0 ? `+${lift} pts` : undefined}
          />
          <Stat
            label="Swappable items"
            value={`${summary.swappableCount} / ${summary.scoredCount}`}
          />
        </div>

        {summary.averageAfterSwaps !== null && (
          <ScoreMeter score={summary.averageAfterSwaps} compareTo={summary.averageScore} />
        )}

        <p className="muted score-caption">
          {summary.scoredCount === 0
            ? "None of these products has an Eco-Score yet."
            : lift > 0
              ? `Swapping ${pluralize(summary.swappableCount, "item")} to the top pick would raise your average Eco-Score by ${lift} points (projection).`
              : "Every scored item in your basket is already near the top of its category."}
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
                <div className="basket-actions">
                  {pick?.status === "found" && (
                    <button
                      type="button"
                      className="small"
                      onClick={() => replace(item.code, pick.alt)}
                    >
                      Swap
                    </button>
                  )}
                  <button
                    type="button"
                    className="secondary small"
                    onClick={() => remove(item.code)}
                  >
                    Remove
                  </button>
                </div>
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
      Top swap: {pick.alt.name} (+{pick.alt.eco_gain} pts)
    </span>
  );
}

function Stat({ label, value, accent }: { label: string; value: string; accent?: string }) {
  return (
    <div className="stat">
      <span className="stat-label">{label}</span>
      <span className="stat-value">
        {value}
        {accent && <span className="stat-accent">{accent}</span>}
      </span>
    </div>
  );
}
