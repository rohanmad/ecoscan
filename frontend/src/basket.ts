import type { Product } from "./api";

/**
 * The basket lives in localStorage, so it needs no account and no server state.
 * The math here is pure so it can be unit tested.
 */

export const BASKET_KEY = "ecoswap.basket.v1";

export type BasketItem = {
  code: string;
  name: string;
  brand: string | null;
  image_url: string | null;
  eco_score: number | null;
  eco_grade: string | null;
  added_at: number;
};

export function toBasketItem(product: Product, now = Date.now()): BasketItem {
  return {
    code: product.code,
    name: product.name,
    brand: product.brand,
    image_url: product.image_url,
    eco_score: product.eco.known ? product.eco.score : null,
    eco_grade: product.eco.grade,
    added_at: now,
  };
}

export function addToBasket(items: BasketItem[], item: BasketItem): BasketItem[] {
  if (items.some((existing) => existing.code === item.code)) return items;
  return [item, ...items];
}

export function removeFromBasket(items: BasketItem[], code: string): BasketItem[] {
  return items.filter((item) => item.code !== code);
}

export function replaceInBasket(
  items: BasketItem[],
  oldCode: string,
  replacement: BasketItem,
): BasketItem[] {
  const withoutDuplicate = items.filter(
    (item) => item.code !== replacement.code || item.code === oldCode,
  );
  return withoutDuplicate.map((item) => (item.code === oldCode ? replacement : item));
}

export function parseBasket(raw: string | null): BasketItem[] {
  if (!raw) return [];
  try {
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(isBasketItem);
  } catch {
    return [];
  }
}

function isBasketItem(value: unknown): value is BasketItem {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.code === "string" &&
    typeof v.name === "string" &&
    (typeof v.eco_score === "number" || v.eco_score === null) &&
    typeof v.added_at === "number"
  );
}

export type BasketSummary = {
  itemCount: number;
  /** Items that have a known Eco-Score. Only these can be averaged. */
  scoredCount: number;
  averageScore: number | null;
  /** Average score if every item with a suggested swap switched to its top pick. */
  averageAfterSwaps: number | null;
  swappableCount: number;
};

/**
 * `topGainByCode` maps a basket item code to the Eco-Score gain of its best suggested swap.
 * Items without a suggestion are left as they are in the projection.
 */
export function summarizeBasket(
  items: BasketItem[],
  topGainByCode: Record<string, number | undefined>,
): BasketSummary {
  const scored = items.filter((item) => item.eco_score !== null);
  const scores = scored.map((item) => item.eco_score as number);
  const gains = scored.map((item) => topGainByCode[item.code] ?? 0);
  const swappable = scored.filter((item) => (topGainByCode[item.code] ?? 0) > 0);

  const average = (values: number[]) =>
    values.length === 0 ? null : values.reduce((sum, v) => sum + v, 0) / values.length;

  const before = average(scores);
  const afterValues = scores.map((score, i) => score + gains[i]);

  return {
    itemCount: items.length,
    scoredCount: scored.length,
    averageScore: before === null ? null : round1(before),
    averageAfterSwaps: average(afterValues) === null ? null : round1(average(afterValues) as number),
    swappableCount: swappable.length,
  };
}

function round1(value: number): number {
  return Math.round(value * 10) / 10;
}
