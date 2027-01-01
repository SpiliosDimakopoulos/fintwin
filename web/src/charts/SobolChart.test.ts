import { describe, expect, it } from "vitest";
import { sobolHoverForKey } from "./SobolChart";

describe("Sobol chart keyboard navigation", () => {
  it("starts at the first row on ArrowDown", () => {
    expect(sobolHoverForKey("ArrowDown", null, 3)).toBe(0);
  });

  it("starts at the last row on ArrowUp", () => {
    expect(sobolHoverForKey("ArrowUp", null, 3)).toBe(2);
  });

  it("moves between rows", () => {
    expect(sobolHoverForKey("ArrowDown", 0, 3)).toBe(1);
    expect(sobolHoverForKey("ArrowUp", 2, 3)).toBe(1);
  });

  it("wraps around both ends", () => {
    expect(sobolHoverForKey("ArrowDown", 2, 3)).toBe(0);
    expect(sobolHoverForKey("ArrowUp", 0, 3)).toBe(2);
  });

  it("ignores unrelated keys and empty charts", () => {
    expect(sobolHoverForKey("Tab", 0, 3)).toBeUndefined();
    expect(sobolHoverForKey("ArrowDown", null, 0)).toBeUndefined();
  });
});
