import { Link, NavLink, Route, Routes } from "react-router";
import { BasketPage } from "./pages/BasketPage";
import { HomePage } from "./pages/HomePage";
import { ProductPage } from "./pages/ProductPage";
import { TopRatedPage } from "./pages/TopRatedPage";
import { useBasket } from "./useBasket";

export function App() {
  const { items } = useBasket();
  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/" className="brand">
            <span className="brand-mark" aria-hidden="true">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
                <path
                  d="M5 19c0-7.5 5.5-13 15-13-1 9-6 13.5-13 13.5"
                  stroke="currentColor"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                <path
                  d="M5 19l8-7"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                />
              </svg>
            </span>
            <span className="brand-name">EcoSwap</span>
          </Link>
          <nav aria-label="Primary">
            <NavLink to="/" end>
              Find
            </NavLink>
            <NavLink to="/top-rated">Top Rated</NavLink>
            <NavLink to="/basket" className="nav-basket">
              Basket
              {items.length > 0 && <span className="count-chip">{items.length}</span>}
            </NavLink>
          </nav>
        </div>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/top-rated" element={<TopRatedPage />} />
          <Route path="/p/:code" element={<ProductPage />} />
          <Route path="/basket" element={<BasketPage />} />
          <Route
            path="*"
            element={
              <section className="card empty-state">
                <h1>Page not found</h1>
                <p className="muted">The page you asked for doesn't exist.</p>
                <Link to="/" className="button-link">
                  Back to EcoSwap
                </Link>
              </section>
            }
          />
        </Routes>
      </main>
      <footer className="site-footer">
        <p>
          Data from{" "}
          <a href="https://world.openfoodfacts.org" target="_blank" rel="noreferrer">
            Open Food Facts
          </a>{" "}
          (ODbL). Eco-Score is an environmental impact estimate from 0 to 100.
        </p>
      </footer>
    </div>
  );
}
