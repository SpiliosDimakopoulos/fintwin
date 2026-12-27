import { describe, expect, it } from "vitest";
import { focusStart, hoverForKey, readoutText } from "./FanChart";

// 3 reported quarters followed by 4 simulated ones: n = 7, first forecast index nh = 3.
const NH = 3;
const N = 7;

describe("hoverForKey (keyboard navigation)", () => {
  it("starts from the first forecast step when nothing is hovered yet", () => {
    expect(hoverForKey("ArrowLeft", null, NH, N)).toBe(2);
    expect(hoverForKey("ArrowRight", null, NH, N)).toBe(4);
  });

  it("moves one step per arrow press from the current index", () => {
    expect(hoverForKey("ArrowRight", 1, NH, N)).toBe(2);
    expect(hoverForKey("ArrowLeft", 5, NH, N)).toBe(4);
  });

  it("clamps at both ends of the series", () => {
    expect(hoverForKey("ArrowLeft", 0, NH, N)).toBe(0);
    expect(hoverForKey("ArrowRight", N - 1, NH, N)).toBe(N - 1);
  });

  it("Home and End jump to the ends", () => {
    expect(hoverForKey("Home", 4, NH, N)).toBe(0);
    expect(hoverForKey("End", 1, NH, N)).toBe(N - 1);
  });

  it("Escape clears the hover (null)", () => {
    expect(hoverForKey("Escape", 4, NH, N)).toBeNull();
  });

  it("returns undefined for keys it does not handle", () => {
    expect(hoverForKey("Enter", 4, NH, N)).toBeUndefined();
    expect(hoverForKey("a", null, NH, N)).toBeUndefined();
  });
});

describe("focusStart", () => {
  it("starts at the first forecast step", () => {
    expect(focusStart(NH, N)).toBe(NH);
  });

  it("clamps to the last index when there is no forecast", () => {
    expect(focusStart(N, N)).toBe(N - 1);
  });
});

describe("readoutText (aria-live region)", () => {
  const labels = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"];

  it("is empty when nothing is hovered", () => {
    expect(readoutText(labels, null, NH, [])).toBe("");
  });

  it("reports a reported (historical) step", () => {
    expect(readoutText(labels, 1, NH, [["Reported", "$2.0"]])).toBe("Q2: Reported $2.0");
  });

  it("marks simulated steps and joins rows with semicolons", () => {
    const rows: [string, string, string?][] = [
      ["Base median", "$5.0"],
      ["  90% range", "$4.0 – $6.0"],
    ];
    expect(readoutText(labels, 4, NH, rows)).toBe("Q5 · simulated: Base median $5.0; 90% range $4.0 – $6.0");
  });
});
