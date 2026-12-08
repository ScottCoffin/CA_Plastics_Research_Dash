import { SELF, createExecutionContext, env, waitOnExecutionContext } from "cloudflare:test";
import { beforeEach, describe, expect, it } from "vitest";
import { issueAlertToken, LIMITS } from "../src/alerts";
import { keyedHash } from "../src/crypto";
import type { Env } from "../src/env";
import worker, { handle } from "../src/index";
import { mailBudget, mailBudgetReservation } from "../src/mail_budget";
import { mockAlertsTurnstile, settingsSessionHeaders } from "./alerts_fixtures";
import { SITE } from "./helpers";

const ALERTS_TABLES = [
  "alert_deliveries",
  "alert_week_sources",
  "alert_work_keys",
  "alert_works",
  "alert_upload_chunks",
  "alert_weeks",
  "alert_rate_windows",
  "alert_quota",
  "alert_suppressions",
  "alert_tokens",
  "alert_journal_exclusions",
  "alert_journal_filters",
  "alert_follows",
  "alert_rule_places",
  "alert_rule_topics",
  "alert_rules",
  "alert_subscribers",
];
// Child tables that must be empty after erasure (each reaches the subscriber by cascade).
const CHILD_TABLES = [
  "alert_rules",
  "alert_rule_topics",
  "alert_rule_places",
  "alert_follows",
  "alert_journal_filters",
  "alert_journal_exclusions",
  "alert_tokens",
  "alert_deliveries",
  "alert_settings_sessions",
  "alert_mail_messages",
];

beforeEach(async () => {
  for (const table of ALERTS_TABLES) await env.ALERTS_DB.prepare(`DELETE FROM ${table}`).run();
  mockAlertsTurnstile();
});

const RULE = { topics: ["t-microplastics", "t-exposure"], places: ["KE", "NO"] };

function postRequest(path: string, body: unknown, ip = "203.0.113.1", headers = {}): Request {
  return new Request(`${SITE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "CF-Connecting-IP": ip, Origin: SITE, ...headers },
    body: JSON.stringify(body),
  });
}

async function post(path: string, body: unknown, ip?: string, headers = {}): Promise<Response> {
  const ctx = createExecutionContext();
  const response = await worker.fetch(postRequest(path, body, ip, headers), env, ctx);
  await waitOnExecutionContext(ctx);
  return response;
}

function subscribe(email: string, extra: Record<string, unknown> = {}, ip?: string): Promise<Response> {
  return post(
    "/alerts/subscribe",
    { email, consent: true, turnstileToken: "good-token", rules: [RULE], ...extra },
    ip,
  );
}

async function count(table: string, db: D1Database = env.ALERTS_DB): Promise<number> {
  const row = await db.prepare(`SELECT COUNT(*) AS n FROM ${table}`).first<{ n: number }>();
  return row?.n ?? 0;
}

async function snapshot(): Promise<string> {
  const parts: unknown[] = [];
  for (const table of ["alert_subscribers", "alert_tokens", "alert_suppressions", "alert_quota", "alert_rules"]) {
    parts.push((await env.ALERTS_DB.prepare(`SELECT * FROM ${table} ORDER BY 1, 2`).all()).results);
  }
  return JSON.stringify(parts);
}

/** Newest token mailed to the (test) outbox for this address, or null when nothing was mailed. */
async function mailedToken(email: string): Promise<string | null> {
  const row = await env.DB.prepare("SELECT body FROM outbox WHERE to_address = ?1 ORDER BY id DESC LIMIT 1")
    .bind(email)
    .first<{ body: string }>();
  return row?.body.match(/token=([A-Za-z0-9_-]{43})/)?.[1] ?? null;
}

async function mailCount(): Promise<number> {
  return count("outbox", env.DB);
}

async function emailHash(email: string): Promise<string> {
  return keyedHash(String(env.ALERTS_HASH_KEY), "alerts-email", email);
}

async function activate(email: string, extra: Record<string, unknown> = {}, ip?: string): Promise<string> {
  expect((await subscribe(email, extra, ip)).status).toBe(200);
  const token = await mailedToken(email);
  expect(token).not.toBeNull();
  const res = await post("/alerts/confirm", { token });
  expect(res.status).toBe(200);
  return (await env.ALERTS_DB.prepare("SELECT id FROM alert_subscribers WHERE email_hash = ?1").bind(await emailHash(email)).first<{ id: string }>())!
    .id;
}

async function manageToken(email: string, ip = "203.0.113.9"): Promise<string> {
  const res = await post("/alerts/recover", { email, turnstileToken: "recover-token" }, ip);
  expect(res.status).toBe(200);
  const token = await mailedToken(email);
  expect(token).not.toBeNull();
  return token!;
}

async function unsubscribeToken(subscriberId: string): Promise<string> {
  const { token, statement } = await issueAlertToken(env.ALERTS_DB, subscriberId, "unsubscribe", Date.now(), 365 * 86400000);
  await statement.run();
  return token;
}

describe("alerts: opt-in flow", () => {
  it("subscribe, confirm, recover, read, replace and unsubscribe end to end", async () => {
    const email = "reader@example.org";
    const res = await subscribe(email, {
      follows: { authors: ["https://openalex.org/A5001"], institutions: ["I42"] },
      journal: { excludeSources: ["S1"], minCitedness: 1.0 },
    });
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ ok: true, status: "check_inbox" });
    const pending = await env.ALERTS_DB.prepare("SELECT state, consented_at, preference_revision FROM alert_subscribers").first<{
      state: string;
      consented_at: number | null;
      preference_revision: number;
    }>();
    expect(pending).toEqual({ state: "pending", consented_at: null, preference_revision: 1 });
    expect(await mailCount()).toBe(1);

    // Tokens are stored only as hashes.
    const confirmToken = (await mailedToken(email))!;
    const stored = await env.ALERTS_DB.prepare("SELECT token_hash, purpose FROM alert_tokens").all<{ token_hash: string; purpose: string }>();
    expect(stored.results).toHaveLength(1);
    expect(stored.results[0].token_hash).not.toContain(confirmToken);
    expect(stored.results[0].purpose).toBe("confirm");

    const confirmed = await post("/alerts/confirm", { token: confirmToken });
    expect(confirmed.status).toBe(200);
    const active = await env.ALERTS_DB.prepare("SELECT state, consent_version, consented_at FROM alert_subscribers").first<{
      state: string;
      consent_version: string;
      consented_at: number;
    }>();
    expect(active?.state).toBe("active");
    expect(active?.consent_version).toBeTruthy();
    expect(active?.consented_at).toBeGreaterThan(0);

    // Recovery mails a manage link; settings read, then replace atomically and bump the revision.
    const manage = await manageToken(email);
    const read = await post("/alerts/settings/preview", { token: manage });
    expect(read.status).toBe(200);
    const headers = await settingsSessionHeaders(read);
    const readBody = (await read.json()) as { preferences: { rules: unknown[]; follows: { authors: string[] }; journal: { minCitedness: number } } };
    expect(readBody.preferences.rules).toHaveLength(1);
    expect(readBody.preferences.follows.authors).toEqual(["A5001"]);
    expect(readBody.preferences.journal.minCitedness).toBe(1);

    const saved = await post("/alerts/settings", {
      rules: [{ topics: "all", places: ["world"] }],
      follows: { authors: [], institutions: [] },
      journal: { excludeSources: [], minCitedness: null },
    }, undefined, headers);
    expect(saved.status).toBe(200);
    expect(await saved.json()).toEqual({ ok: true, preferenceRevision: 2 });
    expect(await count("alert_follows")).toBe(0);
    expect(await count("alert_journal_exclusions")).toBe(0);
    const rule = await env.ALERTS_DB.prepare("SELECT all_topics FROM alert_rules").first<{ all_topics: number }>();
    expect(rule?.all_topics).toBe(1);
    expect(await count("alert_rule_topics")).toBe(0);

    // The email link is spent; the settings session can save again.
    expect((await post("/alerts/settings", { token: manage, rules: [RULE] })).status).toBe(401);
    expect((await post("/alerts/settings/preview", { token: manage })).status).toBe(400);
    expect((await post("/alerts/settings", { rules: [RULE] }, undefined, headers)).status).toBe(200);

    // One-click unsubscribe (RFC 8058 form body, token in the query) erases everything.
    const id = (await env.ALERTS_DB.prepare("SELECT id FROM alert_subscribers").first<{ id: string }>())!.id;
    const unsub = await unsubscribeToken(id);
    const one = await SELF.fetch(`${SITE}/alerts/unsubscribe?token=${unsub}`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: "List-Unsubscribe=One-Click",
    });
    expect(one.status).toBe(200);
    expect(await count("alert_subscribers")).toBe(0);
  });

  it("answers a failed bot check with 403 and stores nothing", async () => {
    const { network } = await import("./helpers");
    network.turnstileSuccess = false;
    const res = await subscribe("bot@example.org");
    expect(res.status).toBe(403);
    expect(await count("alert_subscribers")).toBe(0);
    expect(await mailCount()).toBe(0);
  });

  it("requires explicit consent and at least one choice", async () => {
    expect((await subscribe("a@example.org", { consent: false })).status).toBe(400);
    expect((await subscribe("a@example.org", { rules: [] })).status).toBe(400);
    expect(await count("alert_subscribers")).toBe(0);
  });
});

describe("alerts: duplicates and races", () => {
  it("emails active readers a working manage link without changing their choices and preserves the generic response", async () => {
    const email = "active@example.org";
    await activate(email);
    // Activation used the first address attempt; make the three duplicate attempts easy to observe.
    await env.ALERTS_DB.prepare("DELETE FROM alert_rate_windows WHERE bucket = ?1").bind(
      `addr:${await emailHash(email)}:${Math.floor(Date.now() / 86400000)}`,
    ).run();
    const activeId = (await env.ALERTS_DB.prepare("SELECT id FROM alert_subscribers WHERE email_hash = ?1")
      .bind(await emailHash(email)).first<{ id: string }>())!.id;
    const prefsBefore = {
      rules: (await env.ALERTS_DB.prepare("SELECT position, all_topics FROM alert_rules WHERE subscriber_id = ?1 ORDER BY position").bind(activeId).all()).results,
      topics: (await env.ALERTS_DB.prepare("SELECT t.topic_id FROM alert_rule_topics t JOIN alert_rules r ON r.id = t.rule_id WHERE r.subscriber_id = ?1 ORDER BY t.topic_id").bind(activeId).all()).results,
      places: (await env.ALERTS_DB.prepare("SELECT p.place_key FROM alert_rule_places p JOIN alert_rules r ON r.id = p.rule_id WHERE r.subscriber_id = ?1 ORDER BY p.place_key").bind(activeId).all()).results,
    };
    const first = await subscribe(email, { rules: [{ topics: "all", places: ["world"] }, RULE] }, "203.0.113.21");
    const unknown = await subscribe("unknown@example.org", {}, "203.0.113.22");
    expect(first.status).toBe(unknown.status);
    expect(await first.text()).toBe(await unknown.text());
    expect(await mailCount()).toBe(3); // activation, active-address notice, unknown-address confirmation
    const mailed = await env.DB.prepare("SELECT subject FROM outbox WHERE to_address = ?1 ORDER BY id DESC LIMIT 1")
      .bind(email).first<string>("subject");
    expect(mailed).toBe("You're already subscribed to Plastiverse research updates");
    const token = (await mailedToken(email))!;
    const settings = await post("/alerts/settings/preview", { token });
    expect(settings.status).toBe(200);
    expect((await settings.json<{ preferences: { rules: unknown[] } }>()).preferences.rules).toHaveLength(1);
    expect({
      rules: (await env.ALERTS_DB.prepare("SELECT position, all_topics FROM alert_rules WHERE subscriber_id = ?1 ORDER BY position").bind(activeId).all()).results,
      topics: (await env.ALERTS_DB.prepare("SELECT t.topic_id FROM alert_rule_topics t JOIN alert_rules r ON r.id = t.rule_id WHERE r.subscriber_id = ?1 ORDER BY t.topic_id").bind(activeId).all()).results,
      places: (await env.ALERTS_DB.prepare("SELECT p.place_key FROM alert_rule_places p JOIN alert_rules r ON r.id = p.rule_id WHERE r.subscriber_id = ?1 ORDER BY p.place_key").bind(activeId).all()).results,
    }).toEqual(prefsBefore);
    expect(await count("alert_subscribers")).toBe(2);
    expect(await count("alert_rules")).toBe(2);

    const second = await subscribe(email, {}, "203.0.113.23");
    expect(second.status).toBe(200);
    expect(await mailCount()).toBe(4);
    const third = await subscribe(email, {}, "203.0.113.24");
    expect(third.status).toBe(200);
    expect(await mailCount()).toBe(4);
  });

  it("resends a link for a pending address without a second subscriber", async () => {
    await subscribe("pending@example.org");
    const res = await subscribe("pending@example.org");
    expect(await res.json()).toEqual({ ok: true, status: "check_inbox" });
    expect(await count("alert_subscribers")).toBe(1);
    expect(await count("alert_rules")).toBe(1);
  });

  it("two concurrent subscribes leave exactly one row", async () => {
    const [a, b] = await Promise.all([subscribe("race@example.org"), subscribe("race@example.org")]);
    expect(a.status).toBe(200);
    expect(b.status).toBe(200);
    expect(await count("alert_subscribers")).toBe(1);
    expect(await count("alert_rules")).toBe(1);
  });
});

describe("alerts: tokens", () => {
  it("rejects an expired confirmation link and leaves the reader pending", async () => {
    await subscribe("late@example.org");
    const token = (await mailedToken("late@example.org"))!;
    await env.ALERTS_DB.prepare("UPDATE alert_tokens SET expires_at = 1").run();
    expect((await post("/alerts/confirm", { token })).status).toBe(400);
    const row = await env.ALERTS_DB.prepare("SELECT state FROM alert_subscribers").first<{ state: string }>();
    expect(row?.state).toBe("pending");
  });

  it("accepts a confirmation link only once", async () => {
    await subscribe("once@example.org");
    const token = (await mailedToken("once@example.org"))!;
    expect((await post("/alerts/confirm", { token })).status).toBe(200);
    expect((await post("/alerts/confirm", { token })).status).toBe(400);
  });

  it("previews from the body, retires legacy GETs and changes nothing on previews or scanner GETs", async () => {
    await subscribe("scan@example.org");
    const token = (await mailedToken("scan@example.org"))!;
    const before = await snapshot();
    const preview = await post("/alerts/confirm/preview", { token });
    expect(preview.status).toBe(200);
    expect(await preview.json()).toMatchObject({ ok: true, valid: true });
    for (const path of ["/alerts/confirm", "/alerts/settings"]) {
      expect((await SELF.fetch(`${SITE}${path}?token=${token}`)).status).toBe(410);
      expect((await SELF.fetch(`${SITE}${path}/preview?token=${token}`)).status).toBe(405);
    }
    expect(await (await post(`/alerts/confirm/preview?token=${token}`, {})).json()).toMatchObject({ valid: false });
    expect((await post(`/alerts/confirm?token=${token}`, {})).status).toBe(400);
    await SELF.fetch(`${SITE}/alerts/unsubscribe?token=${token}`);
    expect(await snapshot()).toBe(before);
    const row = await env.ALERTS_DB.prepare("SELECT state FROM alert_subscribers").first<{ state: string }>();
    expect(row?.state).toBe("pending");
  });

  it("exchanges only body tokens and refuses token-only settings saves", async () => {
    const email = "settings@example.org";
    await activate(email);
    const token = await manageToken(email);
    const before = await snapshot();
    expect((await post(`/alerts/settings/preview?token=${token}`, {})).status).toBe(400);
    expect((await post(`/alerts/settings?token=${token}`, { rules: [RULE] })).status).toBe(401);
    expect(await snapshot()).toBe(before);
    expect((await post("/alerts/settings/preview", { token })).status).toBe(200);
  });

  it("answers recovery the same for known and unknown addresses", async () => {
    await activate("known@example.org");
    const mails = await mailCount();
    const known = await post("/alerts/recover", { email: "known@example.org", turnstileToken: "recover-token" }, "198.51.100.1");
    const unknown = await post("/alerts/recover", { email: "nobody@example.org", turnstileToken: "recover-token" }, "198.51.100.2");
    expect(known.status).toBe(200);
    expect(await known.text()).toBe(await unknown.text());
    expect(await mailCount()).toBe(mails + 1);
    expect(await mailedToken("nobody@example.org")).toBeNull();
  });
});

describe("alerts: background mail", () => {
  it.each(["subscribe", "recover"])("returns from %s before address work and reserves quota before calling Resend", async (action) => {
    const email = "invite@example.org";
    if (action === "recover") await activate(email);
    const path = `/alerts/${action}`;
    const status = action === "subscribe" ? "check_inbox" : "check_inbox_if_subscribed";
    const body = (address: string) => action === "subscribe"
      ? { email: address, consent: true, turnstileToken: "good-token", rules: [RULE] }
      : { email: address, turnstileToken: "recover-token" };
    const config = {
      ...env, MAIL_MODE: "resend", RESEND_API_KEY: "test-resend", ALERTS_OPEN: "pilot",
      ALERTS_PILOT_ALLOWLIST: "2a8a2240933ffdc514add64860ddfff4014ad2c077431e32d5ff402b158256ab",
    };
    const initialUsed = await env.ALERTS_DB.prepare("SELECT used FROM alert_quota").first<number>("used") ?? 0;
    let markStarted!: () => void;
    const started = new Promise<void>((resolve) => { markStarted = resolve; });
    let finishSend!: (response: Response) => void;
    const provider = new Promise<Response>((resolve) => { finishSend = resolve; });
    const previousFetch = globalThis.fetch;
    const sends: string[][] = [];
    globalThis.fetch = async (input, init) => {
      if (input !== "https://api.resend.com/emails") return previousFetch(input, init);
      sends.push(JSON.parse(String(init?.body)).to);
      markStarted();
      return provider;
    };
    const eligibleCtx = createExecutionContext();
    const otherCtx = createExecutionContext();
    const eligible = worker.fetch(postRequest(path, body(email)), config, eligibleCtx);
    try {
      const first = await Promise.race([eligible, started]);
      expect(first).toBeInstanceOf(Response);
      expect(sends).toEqual([]);
      expect(await env.ALERTS_DB.prepare("SELECT used FROM alert_quota").first("used") ?? 0).toBe(initialUsed);
      await started;
      expect(await env.ALERTS_DB.prepare("SELECT used FROM alert_quota").first("used")).toBe(initialUsed + 1);
      const other = await worker.fetch(postRequest(path, body("unknown@example.org")), config, otherCtx);
      for (const response of [await eligible, other]) {
        expect(response.status).toBe(200);
        expect(await response.json()).toEqual({ ok: true, status });
      }
    } finally {
      finishSend(Response.json({ id: "test-provider-id" }));
      await eligible;
      await waitOnExecutionContext(eligibleCtx);
      await waitOnExecutionContext(otherCtx);
      globalThis.fetch = previousFetch;
    }
    expect(sends).toEqual([[email]]);
    const message = await env.ALERTS_DB.prepare(
      "SELECT s.email FROM alert_mail_messages m JOIN alert_subscribers s ON s.id = m.subscriber_id WHERE m.provider_hash = ?1",
    ).bind(await keyedHash(env.ALERTS_HASH_KEY!, "alerts-resend-id", "test-provider-id")).first("email");
    expect(message).toBe(email);
  });
});

describe("alerts: quota, rate limits and suppression", () => {
  it("defaults to 20 transactional mails per day and reopens the next day", async () => {
    const config = { ...env, ALERTS_MAIL_DAILY_CEILING: undefined };
    const now = Date.UTC(2026, 11, 1);
    const reserve = async (at: number) =>
      (await mailBudgetReservation(env.ALERTS_DB, at, mailBudget(config, at, "recovery")).run()).meta.changes > 0;
    const results = await Promise.all(Array.from({ length: 21 }, () => reserve(now)));
    expect(results.filter(Boolean)).toHaveLength(20);
    expect(await reserve(now + 86400000)).toBe(true);
  });

  it("refuses new mail once the daily quota ceiling is reached", async () => {
    const small = { ...env, ALERTS_MAIL_DAILY_CEILING: "2", ALERTS_INTAKE_RESERVE: "0" } as unknown as Env;
    const call = (email: string, ip: string): Promise<Response> =>
      handle(
        new Request(`${SITE}/alerts/subscribe`, {
          method: "POST",
          headers: { "Content-Type": "application/json", "CF-Connecting-IP": ip },
          body: JSON.stringify({ email, consent: true, turnstileToken: "good-token", rules: [RULE] }),
        }),
        small,
      );
    expect((await call("q1@example.org", "192.0.2.1")).status).toBe(200);
    expect((await call("q2@example.org", "192.0.2.2")).status).toBe(200);
    const refused = await call("q3@example.org", "192.0.2.3");
    expect(refused.status).toBe(200);
    expect(await refused.json()).toEqual({ ok: true, status: "check_inbox" });
    expect(await mailCount()).toBe(2);
    expect(await count("alert_subscribers")).toBe(2);
    const quota = await env.ALERTS_DB.prepare("SELECT used FROM alert_quota").first<{ used: number }>();
    expect(quota?.used).toBe(2);
  });

  it("limits requests per address per day", async () => {
    expect((await subscribe("many@example.org", {}, "192.0.2.11")).status).toBe(200);
    expect((await subscribe("many@example.org", {}, "192.0.2.12")).status).toBe(200);
    expect((await subscribe("many@example.org", {}, "192.0.2.13")).status).toBe(200);
    expect(await mailCount()).toBe(2);
  });

  it("limits requests per client", async () => {
    for (let i = 0; i < 5; i++) expect((await subscribe(`c${i}@example.org`, {}, "192.0.2.50")).status).toBe(200);
    expect((await subscribe("c9@example.org", {}, "192.0.2.50")).status).toBe(200);
    expect(await mailCount()).toBe(5);
  });

  it("sends no mail to a suppressed address", async () => {
    const email = "bounced@example.org";
    await env.ALERTS_DB.prepare(
      "INSERT INTO alert_suppressions (address_hash, reason, created_at, expires_at) VALUES (?1, 'hard_bounce', ?2, ?3)",
    )
      .bind(await emailHash(email), Date.now(), Date.now() + 86400000)
      .run();
    const res = await subscribe(email);
    expect(await res.json()).toEqual({ ok: true, status: "check_inbox" });
    expect(await mailCount()).toBe(0);
    expect(await count("alert_subscribers")).toBe(0);
    const rec = await post("/alerts/recover", { email, turnstileToken: "recover-token" }, "198.51.100.7");
    expect(rec.status).toBe(200);
    expect(await mailCount()).toBe(0);
  });

  it("sends no duplicate-subscription mail to a suppressed active address", async () => {
    const email = "suppressed-active@example.org";
    await activate(email);
    await env.ALERTS_DB.prepare(
      "INSERT INTO alert_suppressions (address_hash, reason, created_at, expires_at) VALUES (?1, 'hard_bounce', ?2, ?3)",
    ).bind(await emailHash(email), Date.now(), Date.now() + 86400000).run();
    const before = await mailCount();
    const res = await subscribe(email, {}, "192.0.2.8");
    expect(res.status).toBe(200);
    expect(await mailCount()).toBe(before);
    expect(await count("alert_subscribers")).toBe(1);
  });
});

describe("alerts: erasure", () => {
  it("unsubscribe erases the subscriber and every child row, keeping only a keyed suppression", async () => {
    const email = "erase@example.org";
    const id = await activate(email, {
      rules: [RULE, { topics: "all", places: ["world"] }],
      follows: { authors: ["A1", "A2"], institutions: ["I1"] },
      journal: { excludeSources: ["S1", "S2"], minCitedness: 2.5 },
    });
    const unsub = await unsubscribeToken(id);
    await env.ALERTS_DB.prepare(
      "INSERT INTO alert_deliveries (subscriber_id, week_start, state, preference_revision) VALUES (?1, 1, 'pending', 1)",
    )
      .bind(id)
      .run();
    const manage = await issueAlertToken(env.ALERTS_DB, id, "manage", Date.now(), 60_000);
    await manage.statement.run();
    expect((await post("/alerts/settings/preview", { token: manage.token })).status).toBe(200);
    await env.ALERTS_DB.prepare("INSERT INTO alert_mail_messages VALUES ('test-id', ?1, 1)").bind(id).run();
    for (const table of CHILD_TABLES) expect(await count(table), table).toBeGreaterThan(0);

    const res = await post(`/alerts/unsubscribe?token=${unsub}`, {});
    expect(res.status).toBe(200);
    expect(await count("alert_subscribers")).toBe(0);
    for (const table of CHILD_TABLES) expect(await count(table), table).toBe(0);

    const sup = await env.ALERTS_DB.prepare("SELECT * FROM alert_suppressions").all<Record<string, unknown>>();
    expect(sup.results).toHaveLength(1);
    expect(sup.results[0].reason).toBe("unsubscribe");
    expect(sup.results[0].address_hash).toBe(await emailHash(email));
    expect(JSON.stringify(sup.results)).not.toContain(email);

    // Safe to repeat, and a later opt-in is a new enrollment that clears the voluntary record.
    expect((await post(`/alerts/unsubscribe?token=${unsub}`, {})).status).toBe(200);
    const newId = await activate(email, {}, "192.0.2.77");
    expect(newId).not.toBe(id);
    expect(await count("alert_suppressions")).toBe(0);
  });
});

describe("alerts: unsubscribe from settings", () => {
  it("a live manage token erases the subscriber; an expired one does not", async () => {
    const email = "settings-stop@example.org";
    await activate(email, {}, "198.51.100.41");
    const manage = await manageToken(email, "198.51.100.42");
    const res = await post(`/alerts/unsubscribe?token=${manage}`, {});
    expect(res.status).toBe(200);
    expect(await count("alert_subscribers")).toBe(0);

    const other = "settings-late@example.org";
    const id = await activate(other, {}, "198.51.100.43");
    const { token, statement } = await issueAlertToken(env.ALERTS_DB, id, "manage", Date.now() - 2 * 3600000, 3600000);
    await statement.run();
    expect((await post(`/alerts/unsubscribe?token=${token}`, {})).status).toBe(200);
    expect(await count("alert_subscribers")).toBe(1);
  });
});

describe("alerts: limits", () => {
  const rule = (n: number): { topics: string[]; places: string[] } => ({ topics: [`t${n}`], places: ["world"] });

  it("rejects a 6th rule, 4th topic, 11th place, 11th follow and 21st exclusion with 400", async () => {
    const cases: [string, Record<string, unknown>][] = [
      ["too_many_rules", { rules: Array.from({ length: LIMITS.rules + 1 }, (_, i) => rule(i)) }],
      ["too_many_topics", { rules: [{ topics: ["a", "b", "c", "d"], places: ["world"] }] }],
      ["too_many_places", { rules: [{ topics: ["a"], places: Array.from({ length: 11 }, (_, i) => `P${i}`) }] }],
      ["too_many_follows", { follows: { authors: Array.from({ length: 11 }, (_, i) => `A${i + 1}`) } }],
      ["too_many_follows", { follows: { institutions: Array.from({ length: 11 }, (_, i) => `I${i + 1}`) } }],
      ["too_many_exclusions", { journal: { excludeSources: Array.from({ length: 21 }, (_, i) => `S${i + 1}`) } }],
    ];
    let n = 0;
    for (const [error, extra] of cases) {
      const res = await subscribe(`lim${n++}@example.org`, extra);
      expect(res.status, error).toBe(400);
      expect(await res.json()).toMatchObject({ error });
    }
    expect(await count("alert_subscribers")).toBe(0);
  });

  it("accepts exactly the maximum", async () => {
    const res = await subscribe("max@example.org", {
      rules: Array.from({ length: 5 }, (_, i) => ({ topics: ["a", "b", `c${i}`], places: Array.from({ length: 10 }, (_, p) => `P${p}`) })),
      follows: {
        authors: Array.from({ length: 10 }, (_, i) => `A${i + 1}`),
        institutions: Array.from({ length: 10 }, (_, i) => `I${i + 1}`),
      },
      journal: { excludeSources: Array.from({ length: 20 }, (_, i) => `S${i + 1}`), minCitedness: 1 },
    });
    expect(res.status).toBe(200);
    expect(await count("alert_rules")).toBe(5);
    expect(await count("alert_journal_exclusions")).toBe(20);
  });

  it("enforces the same limits on settings saves and keeps the old choices", async () => {
    await activate("limits@example.org");
    const manage = await manageToken("limits@example.org");
    const headers = await settingsSessionHeaders(await post("/alerts/settings/preview", { token: manage }));
    const res = await post("/alerts/settings", {
      rules: Array.from({ length: 6 }, (_, i) => rule(i)),
    }, undefined, headers);
    expect(res.status).toBe(400);
    expect(await count("alert_rules")).toBe(1);
    expect((await post("/alerts/settings", { rules: [RULE] }, undefined, headers)).status).toBe(200);
  });
});

describe("alerts: closed without ALERTS_DB", () => {
  it("answers 503 alerts_not_open on every /alerts route and leaves other routes alone", async () => {
    const closed = { ...env, ALERTS_DB: undefined } as unknown as Env;
    for (const [method, path] of [
      ["POST", "/alerts/subscribe"],
      ["GET", "/alerts/confirm?token=x"],
      ["POST", "/alerts/confirm/preview"],
      ["POST", "/alerts/confirm"],
      ["POST", "/alerts/recover"],
      ["GET", "/alerts/settings?token=x"],
      ["POST", "/alerts/settings/preview"],
      ["POST", "/alerts/settings"],
      ["POST", "/alerts/unsubscribe"],
      ["GET", "/alerts/anything"],
    ]) {
      const res = await handle(new Request(`${SITE}${path}`, { method, headers: { Origin: SITE } }), closed);
      expect(res.status, path).toBe(503);
      expect(await res.json()).toMatchObject({ error: "alerts_not_open" });
    }
    const other = await handle(new Request(`${SITE}/me`), closed);
    expect(other.status).toBe(401);
  });

  it("stays closed with the database bound until ALERTS_OPEN is true", async () => {
    for (const flag of [undefined, "false", "TRUE"]) {
      const shut = { ...env, ALERTS_OPEN: flag } as unknown as Env;
      const res = await handle(new Request(`${SITE}/alerts/subscribe`, { method: "POST" }), shut);
      expect(res.status, String(flag)).toBe(503);
    }
  });

  it("answers 404 for an unknown alerts path when open", async () => {
    expect((await SELF.fetch(`${SITE}/alerts/nope`)).status).toBe(404);
  });
});
