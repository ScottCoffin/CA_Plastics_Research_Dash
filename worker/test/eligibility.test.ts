import { describe, expect, it } from "vitest";
import { isRegion, REGIONS } from "../src/eligibility";

describe("generated ambassador regions", () => {
  it("accepts generated regions beyond the original three and rejects unknown slugs", () => {
    expect(REGIONS[0]).toBe("california");
    expect(isRegion("thailand")).toBe(true);
    expect(isRegion("atlantis")).toBe(false);
  });
});
