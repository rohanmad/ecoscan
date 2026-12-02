import { describe, expect, it } from "vitest";
import {
  addToBasket,
  parseBasket,
  removeFromBasket,
  replaceInBasket,
  summarizeBasket,
  toBasketItem,
  type BasketItem,
} from "./basket";
import type { Product } from "./api";

const product = (code: string, score: number | null, name = `P${code}`): Product => ({
  code,
  name,
  brand: "Brand",
  category: null,
  image_url: null,
  quantity: null,
  eco: { known: score !== null, grade: score === null ? null : "c", score },
  nutri_grade: null,
  nova_group: null,
});

const item = (code: string, score: number | null): BasketItem => toBasketItem(product(code, score), 1);

describe("basket storage", () => {
  it("adds items once and keeps newest first", () => {
    let items = addToBasket([], item("1", 40));
    items = addToBasket(items, item("2", 50));
    items = addToBasket(items, item("1", 40));
    expect(items.map((i) => i.code)).toEqual(["2", "1"]);
  });

  it("removes by code", () => {
    const items = removeFromBasket([item("1", 40), item("2", 50)], "1");
    expect(items.map((i) => i.code)).toEqual(["2"]);
  });

  it("replaces an item in place without duplicating", () => {
    const items = replaceInBasket([item("1", 12), item("2", 60)], "1", item("3", 67));
    expect(items.map((i) => i.code)).toEqual(["3", "2"]);
  });

  it("parses valid JSON and ignores corrupt or foreign data", () => {
    expect(parseBasket(null)).toEqual([]);
    expect(parseBasket("not json")).toEqual([]);
    expect(parseBasket('{"a":1}')).toEqual([]);
    const good = JSON.stringify([item("1", 40)]);
    expect(parseBasket(good)).toHaveLength(1);
    expect(parseBasket(JSON.stringify([{ nope: true }]))).toEqual([]);
  });

  it("stores unknown Eco-Scores as null", () => {
    expect(item("1", null).eco_score).toBeNull();
  });
});

describe("summarizeBasket", () => {
  it("averages known scores and projects the effect of top swaps", () => {
    const items = [item("1", 40), item("2", 60), item("3", null)];
    const summary = summarizeBasket(items, { "1": 20, "2": 0 });
    expect(summary.itemCount).toBe(3);
    expect(summary.scoredCount).toBe(2);
    expect(summary.averageScore).toBe(50);
    // 40 + 20 = 60 and 60 + 0 = 60, so the projected average is 60.
    expect(summary.averageAfterSwaps).toBe(60);
    expect(summary.swappableCount).toBe(1);
  });

  it("returns nulls when nothing has a score", () => {
    const summary = summarizeBasket([item("1", null)], {});
    expect(summary.averageScore).toBeNull();
    expect(summary.averageAfterSwaps).toBeNull();
    expect(summary.swappableCount).toBe(0);
  });

  it("handles an empty basket", () => {
    const summary = summarizeBasket([], {});
    expect(summary).toMatchObject({ itemCount: 0, scoredCount: 0, averageScore: null });
  });
});
