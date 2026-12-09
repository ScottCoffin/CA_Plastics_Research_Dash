import { env } from "cloudflare:test";
import { describe, expect, it } from "vitest";
import { memberAccess, PARENT_REGION } from "../src/region_membership";
import { seedAmbassador } from "./helpers";

describe("derived parent membership", () => {
  it("uses only the configured direct child and prefers a direct parent row", async () => {
    expect(PARENT_REGION).toEqual({ california: "united-states" });
    const a = await seedAmbassador({ region: "california" });
    expect(await memberAccess(env.DB, a.id, "united-states")).toEqual({ access: "derived", derivedFrom: "california" });
    await env.DB.prepare("INSERT INTO ambassador_regions VALUES (?1, 'united-states', 'active', ?2)")
      .bind(a.id, Date.now()).run();
    expect(await memberAccess(env.DB, a.id, "united-states")).toEqual({ access: "direct" });
    expect(await memberAccess(env.DB, a.id, "norway")).toBeNull();
  });

  it("rechecks the child row after removal and ignores pending rows", async () => {
    const a = await seedAmbassador({ region: "california" });
    await env.DB.prepare("UPDATE ambassador_regions SET status = 'pending_email' WHERE ambassador_id = ?1")
      .bind(a.id).run();
    expect(await memberAccess(env.DB, a.id, "united-states")).toBeNull();
    await env.DB.prepare("DELETE FROM ambassador_regions WHERE ambassador_id = ?1").bind(a.id).run();
    expect(await memberAccess(env.DB, a.id, "united-states")).toBeNull();
  });
});
