import { env } from "cloudflare:test";
import { beforeEach, expect, it } from "vitest";
import { verifyTurnstile } from "../src/turnstile";
import { alertRequest, clearAlerts, rowCount, signupBody } from "./alerts_fixtures";

beforeEach(clearAlerts);

function siteverify(answer: unknown, status = 200): void {
  globalThis.fetch = async () => Response.json(answer, { status });
}

it("still supports the ambassador call without hostname or action expectations", async () => {
  siteverify({ success: true });
  expect(await verifyTurnstile(env.TURNSTILE_SECRET, "token", null)).toBe(true);
  expect(await verifyTurnstile(env.TURNSTILE_SECRET, "token", null, { action: "alerts_subscribe" })).toBe(false);
  expect(await verifyTurnstile(env.TURNSTILE_SECRET, "token", null, { hostnames: ["plastiverse.live"] })).toBe(false);
});

it.each([
  { success: false, hostname: "plastiverse.live", action: "alerts_subscribe" },
  { success: true, hostname: "other.example.org", action: "alerts_subscribe" },
  { success: true, hostname: "plastiverse.live", action: "alerts_recover" },
  { success: true, hostname: "plastiverse.live" },
  { success: true, action: "alerts_subscribe" },
])("rejects signup unless success, hostname and action all match", async (answer) => {
  siteverify(answer);
  const response = await alertRequest("/alerts/subscribe", signupBody("reader@example.org"), { ALERTS_TURNSTILE_HOSTNAMES: undefined });
  expect(response.status).toBe(403);
  expect(await response.json()).toEqual({ ok: false, error: "bot_check_failed" });
  expect(await rowCount("alert_subscribers")).toBe(0);
  expect(await rowCount("alert_rate_windows")).toBe(0);
});

it("accepts a configured hostname and enforces the recovery action independently", async () => {
  const hostnames = { ALERTS_TURNSTILE_HOSTNAMES: "plastiverse.live, preview.example.org " };
  const email = "reader@example.org";
  const recover = () => alertRequest("/alerts/recover", { email, turnstileToken: "token" }, hostnames);
  siteverify({ success: true, hostname: "preview.example.org", action: "alerts_subscribe" });
  expect((await alertRequest("/alerts/subscribe", signupBody(email), hostnames)).status).toBe(200);
  const wrongAction = await recover();
  expect(wrongAction.status).toBe(403);
  expect(await wrongAction.json()).toEqual({ ok: false, error: "bot_check_failed" });
  siteverify({ success: true, hostname: "wrong.example.org", action: "alerts_recover" });
  expect((await recover()).status).toBe(403);
  siteverify({ success: true, hostname: "preview.example.org", action: "alerts_recover" });
  expect((await recover()).status).toBe(200);
  expect(await rowCount("outbox", env.DB)).toBe(1);
});
