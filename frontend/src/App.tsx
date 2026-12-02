import { Link, NavLink, Route, Routes } from "react-router";
import { BasketPage } from "./pages/BasketPage";
import { HomePage } from "./pages/HomePage";
import { ProductPage } from "./pages/ProductPage";
import { useBasket } from "./useBasket";

export function App() {
  const { items } = useBasket();
  return (
    <div className="app">
      <header className="topbar">
        <Link to="/" className="brand">
          <span className="logo" aria-hidden="true" />
          EcoSwap
        </Link>
        <nav>
          <NavLink to="/" end>
            Find
          </NavLink>
          <NavLink to="/basket">Basket ({items.length})</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/p/:code" element={<ProductPage />} />
          <Route path="/basket" element={<BasketPage />} />
          <Route path="*" element={<section className="card"><h1>Page not found</h1><Link to="/">Go home</Link></section>} />
        </Routes>
      </main>
    </div>
  );
}
