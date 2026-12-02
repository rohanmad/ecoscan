import { useCallback, useEffect, useState } from "react";
import {
  BASKET_KEY,
  type BasketItem,
  addToBasket,
  parseBasket,
  removeFromBasket,
  replaceInBasket,
  toBasketItem,
} from "./basket";
import type { Product } from "./api";

const CHANGE_EVENT = "ecoswap-basket-change";

function read(): BasketItem[] {
  return parseBasket(window.localStorage.getItem(BASKET_KEY));
}

function write(items: BasketItem[]) {
  window.localStorage.setItem(BASKET_KEY, JSON.stringify(items));
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

/** Basket state shared across pages through localStorage. */
export function useBasket() {
  const [items, setItems] = useState<BasketItem[]>(read);

  useEffect(() => {
    const sync = () => setItems(read());
    window.addEventListener(CHANGE_EVENT, sync);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener(CHANGE_EVENT, sync);
      window.removeEventListener("storage", sync);
    };
  }, []);

  const add = useCallback((product: Product) => {
    write(addToBasket(read(), toBasketItem(product)));
  }, []);

  const remove = useCallback((code: string) => {
    write(removeFromBasket(read(), code));
  }, []);

  const replace = useCallback((oldCode: string, replacement: Product) => {
    write(replaceInBasket(read(), oldCode, toBasketItem(replacement)));
  }, []);

  const contains = useCallback(
    (code: string) => items.some((item) => item.code === code),
    [items],
  );

  return { items, add, remove, replace, contains };
}
