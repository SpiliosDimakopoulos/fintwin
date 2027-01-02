import { describe, expect, it } from "vitest";
import { readoutText, rowForKey, type SobolRow } from "./SobolChart";

const row: SobolRow = { knob: "sales_depth", label: "Revenue -30%", range: [0, 0.3], S1: 0.612, ST: 0.745, S1_ci: [0.55, 0.67], ST_ci: [0.701, 0.79] };

describe("rowForKey (keyboard navigation)", () => {
  it("starts at the first row on the first arrow down, and at the last on the first arrow up", () => {
    expect(rowForKey("ArrowDown", null, 5)).toBe(0);
    expect(rowForKey("ArrowUp", null, 5)).toBe(4);
  });

  it("moves one row per arrow press", () => {
    expect(rowForKey("ArrowDown", 1, 5)).toBe(2);
    expect(rowForKey("ArrowUp", 3, 5)).toBe(2);
    expect(rowForKey("ArrowRight", 1, 5)).toBe(2);
    expect(rowForKey("ArrowLeft", 3, 5)).toBe(2);
  });

  it("wraps at both ends, so every row stays reachable", () => {
    expect(rowForKey("ArrowDown", 4, 5)).toBe(0);
    expect(rowForKey("ArrowUp", 0, 5)).toBe(4);
  });

  it("leaves the row alone for a key that is not an arrow", () => {
    expect(rowForKey("Tab", 2, 5)).toBe(2);
    expect(rowForKey("Enter", null, 5)).toBeNull();
  });

  it("has no row to show when the chart is empty", () => {
    expect(rowForKey("ArrowDown", null, 0)).toBeNull();
  });
});

describe("readoutText", () => {
  it("names the exact first-order share, the total and the 90% interval, as the hover line does", () => {
    expect(readoutText(row)).toBe("alone 61% · with interactions 75% (90% CI 70–79%)");
  });
});
