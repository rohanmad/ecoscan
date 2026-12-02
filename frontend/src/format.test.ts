import { describe, expect, it } from "vitest";
import { novaLabel, nutriLabel, scoreLabel, similarityLabel } from "./format";

describe("format helpers", () => {
  it("labels Eco-Score bands", () => {
    expect(scoreLabel(80)).toBe("Very low impact");
    expect(scoreLabel(50)).toBe("Lower impact");
    expect(scoreLabel(30)).toBe("Moderate impact");
    expect(scoreLabel(5)).toBe("High impact");
    expect(scoreLabel(null)).toBe("No Eco-Score");
  });

  it("formats Nutri-Score and NOVA", () => {
    expect(nutriLabel("c")).toBe("Nutri-Score C");
    expect(nutriLabel(null)).toBeNull();
    expect(novaLabel(4)).toContain("ultra-processed");
    expect(novaLabel(9)).toBeNull();
  });

  it("explains similarity as a category match percentage", () => {
    expect(similarityLabel(0.857)).toBe("86% of its categories match");
  });
});
