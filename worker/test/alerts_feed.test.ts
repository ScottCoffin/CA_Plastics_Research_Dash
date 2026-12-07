import { env } from "cloudflare:test";
import { beforeEach, describe, expect, it } from "vitest";
import { COUNTRY_CONTINENT, placeKeysFor } from "../src/alerts_places";
import { runAlertSends } from "../src/alerts_send";
import type { Env } from "../src/env";
import { BUILD, clearAlerts, publishWeek, sendTime, upload, work } from "./alerts_fixtures";

beforeEach(clearAlerts);

const WEEK = "2026-11-02";
const db = (): D1Database => env.ALERTS_DB;

async function n(table: string): Promise<number> {
  return (await db().prepare(`SELECT COUNT(*) AS n FROM ${table}`).first<{ n: number }>())?.n ?? 0;
}

describe("place keys", () => {
  it("maps every ISO 3166-1 alpha-2 code to one continent", () => {
    const codes = Object.keys(COUNTRY_CONTINENT);
    expect(codes.length).toBeGreaterThanOrEqual(249);
    expect(new Set(codes).size).toBe(codes.length);
    expect(codes.every((c) => /^[A-Z]{2}$/.test(c))).toBe(true);
    for (const c of ["US", "KE", "NO", "AU", "BR", "AQ", "XK", "GB", "CN", "ZA", "NZ", "AR"]) expect(COUNTRY_CONTINENT[c]).toBeDefined();
    expect(COUNTRY_CONTINENT.KE).toBe("africa");
    expect(COUNTRY_CONTINENT.AR).toBe("south-america");
  });

  it("gives a work world, countries, continents and region slugs", () => {
    expect(new Set(placeKeysFor(["ke", "NO", "zz"], ["California"]))).toEqual(
      new Set(["world", "KE", "africa", "NO", "europe", "ZZ", "california"]),
    );
    expect(placeKeysFor([], [])).toEqual(["world"]);
  });
});

describe("feed upload", () => {
  it("answers 401 without the secret, with a wrong one, and when the secret is unset", async () => {
    const body = { week_start: WEEK, build_id: BUILD, kind: "works", chunk: 0, total_chunks: 1, items: [] };
    expect((await upload("/alerts/feed/chunk", body, null)).status).toBe(401);
    expect((await upload("/alerts/feed/chunk", body, "wrong-secret")).status).toBe(401);
    const unset = { ...env, ALERTS_UPLOAD_SECRET: undefined } as unknown as Env;
    expect((await upload("/alerts/feed/chunk", body, "anything", unset)).status).toBe(401);
    expect((await upload("/alerts/feed/publish", {}, null)).status).toBe(401);
    expect(await n("alert_weeks")).toBe(0);
  });

  it("works with the database bound even while ALERTS_OPEN is not true", async () => {
    const shut = { ...env, ALERTS_OPEN: "false" } as unknown as Env;
    const body = { week_start: WEEK, build_id: BUILD, kind: "works", chunk: 0, total_chunks: 1, items: [work("W1")] };
    expect((await upload("/alerts/feed/chunk", body, undefined, shut)).status).toBe(200);
    const none = { ...env, ALERTS_DB: undefined } as unknown as Env;
    expect((await upload("/alerts/feed/chunk", {}, undefined, none)).status).toBe(503);
  });

  it("publishes a week atomically with topic, place, author and institution keys and sources", async () => {
    const res = await publishWeek(
      WEEK,
      [
        work("W1", {
          country_codes: ["KE", "NO"],
          region_ids: ["norway"],
          author_ids: ["https://openalex.org/A5"],
          author_names: ["Ada Lovelace", "Grace Hopper grace@example.org"],
          institution_ids: ["I7"],
          source_id: "S1",
          topic_ids: ["t1", "t2"],
        }),
        work("W2", { country_codes: [] }),
        work("W3", { abstract_excerpt: null }),
      ],
      [{ id: "S1", display_name: "Journal One", issn_l: "1234-5678", two_yr_mean_citedness: 2.5, h_index: 40 }],
    );
    expect(res.status).toBe(200);
    expect(await n("alert_works")).toBe(3);
    const names = await db().prepare("SELECT author_names_json FROM alert_works WHERE work_id = 'W1'").first<{ author_names_json: string }>();
    expect(JSON.parse(names?.author_names_json ?? "null")).toEqual(["Ada Lovelace", "Grace Hopper"]);
    const legacyNames = await db().prepare("SELECT author_names_json FROM alert_works WHERE work_id = 'W2'").first<{ author_names_json: string }>();
    expect(legacyNames?.author_names_json).toBe("[]");
    expect(await n("alert_week_sources")).toBe(1);
    expect(await n("alert_staged_chunks")).toBe(0);
    const keys = await db()
      .prepare("SELECT kind, value FROM alert_work_keys WHERE work_id = 'W1' ORDER BY kind, value")
      .all<{ kind: string; value: string }>();
    expect(keys.results.map((k) => `${k.kind}:${k.value}`)).toEqual(
      expect.arrayContaining([
        "topic:t1",
        "topic:t2",
        "place:world",
        "place:KE",
        "place:NO",
        "place:africa",
        "place:europe",
        "place:norway",
        "author:A5",
        "institution:I7",
      ]),
    );
    const w2 = await db().prepare("SELECT value FROM alert_work_keys WHERE work_id = 'W2' AND kind = 'place'").all<{ value: string }>();
    expect(w2.results.map((r) => r.value)).toEqual(["world"]);
    const w3 = await db().prepare("SELECT abstract_state FROM alert_works WHERE work_id = 'W3'").first<{ abstract_state: string }>();
    expect(w3?.abstract_state).toBe("unavailable");
    const week = await db()
      .prepare("SELECT state, expected_works, expected_sources FROM alert_weeks")
      .first<{ state: string; expected_works: number; expected_sources: number }>();
    expect(week).toEqual({ state: "ready", expected_works: 3, expected_sources: 1 });
  });

  it("stages chunks idempotently and refuses a changed duplicate", async () => {
    const body = { week_start: WEEK, build_id: BUILD, kind: "works", chunk: 0, total_chunks: 2, items: [work("W1")] };
    expect(((await (await upload("/alerts/feed/chunk", body)).json()) as { status: string }).status).toBe("staged");
    expect(((await (await upload("/alerts/feed/chunk", body)).json()) as { status: string }).status).toBe("duplicate");
    expect(await n("alert_staged_chunks")).toBe(1);
    expect((await upload("/alerts/feed/chunk", { ...body, items: [work("W9")] })).status).toBe(409);
  });

  it("resumes chunks staged before author names were added", async () => {
    const body = { week_start: WEEK, build_id: BUILD, kind: "works", chunk: 0, total_chunks: 1, items: [work("W1")] };
    expect((await upload("/alerts/feed/chunk", body)).status).toBe(200);
    const staged = await db().prepare("SELECT rows_json FROM alert_staged_chunks").first<{ rows_json: string }>();
    expect(JSON.parse(staged!.rows_json)[0]).not.toHaveProperty("author_names_json");
    expect(await (await upload("/alerts/feed/chunk", body)).json()).toMatchObject({ status: "duplicate" });
    const manifest = { week_start: WEEK, build_id: BUILD, status: "complete", count: 1, sources_count: 0, query_version: "q", taxonomy_version: "t" };
    expect((await upload("/alerts/feed/publish", manifest)).status).toBe(200);
    expect(await db().prepare("SELECT work_id, author_names_json FROM alert_works").first()).toEqual({ work_id: "W1", author_names_json: "[]" });
  });

  it("refuses to publish when a chunk is missing or counts differ, and publishes nothing", async () => {
    const base = { week_start: WEEK, build_id: BUILD, kind: "works", total_chunks: 2 };
    await upload("/alerts/feed/chunk", { ...base, chunk: 0, items: [work("W1"), work("W2")] });
    const manifest = { week_start: WEEK, build_id: BUILD, status: "complete", count: 4, sources_count: 0, query_version: "q", taxonomy_version: "t" };
    expect((await upload("/alerts/feed/publish", manifest)).status).toBe(409);
    await upload("/alerts/feed/chunk", { ...base, chunk: 1, items: [work("W3"), work("W4")] });
    expect((await upload("/alerts/feed/publish", { ...manifest, count: 5 })).status).toBe(409);
    expect(await n("alert_works")).toBe(0);
    expect((await db().prepare("SELECT state FROM alert_weeks").first<{ state: string }>())?.state).toBe("staged");
    expect((await upload("/alerts/feed/publish", manifest)).status).toBe(200);
    expect(await n("alert_works")).toBe(4);
  });

  it("freezes a ready week: same build is a no-op, a different build is 409", async () => {
    expect((await publishWeek(WEEK, [work("W1")])).status).toBe(200);
    const again = await publishWeek(WEEK, [work("W1")]);
    expect(again.status).toBe(200);
    expect(((await again.json()) as { status: string }).status).toBe("already_published");
    const other = await upload("/alerts/feed/chunk", {
      week_start: WEEK,
      build_id: "build-other-0123456789",
      kind: "works",
      chunk: 0,
      total_chunks: 1,
      items: [work("W2")],
    });
    expect(other.status).toBe(409);
    const otherPublish = await upload("/alerts/feed/publish", {
      week_start: WEEK,
      build_id: "build-other-0123456789",
      status: "complete",
      count: 1,
      sources_count: 0,
      query_version: "q",
      taxonomy_version: "t",
    });
    expect(otherPublish.status).toBe(409);
    expect(await n("alert_works")).toBe(1);
  });

  it("publishes a zero-work week with count 0", async () => {
    const res = await publishWeek(WEEK, [], [], BUILD, "empty");
    expect(res.status).toBe(200);
    const week = await db().prepare("SELECT state, expected_works FROM alert_weeks").first<{ state: string; expected_works: number }>();
    expect(week).toEqual({ state: "ready", expected_works: 0 });
  });

  it("marks a partial or exhausted week failed, logs counts only and sends nothing", async () => {
    for (const status of ["partial", "exhausted"]) {
      await clearAlerts();
      await upload("/alerts/feed/chunk", { week_start: WEEK, build_id: BUILD, kind: "works", chunk: 0, total_chunks: 1, items: [work("W1")] });
      const res = await upload("/alerts/feed/publish", { week_start: WEEK, build_id: BUILD, status, count: 1, sources_count: 0, query_version: "q", taxonomy_version: "t" });
      expect(res.status).toBe(422);
      expect(await n("alert_works")).toBe(0);
      expect(await n("alert_staged_chunks")).toBe(0);
      expect((await db().prepare("SELECT state FROM alert_weeks").first<{ state: string }>())?.state).toBe("failed");
      const summary = await runAlertSends(env as unknown as Env, sendTime(WEEK), {
        send: () => Promise.reject(new Error("must not send")),
      });
      expect(summary.week).toBeNull();
      expect(summary.sent).toBe(0);
    }
  });

  it("rejects malformed uploads", async () => {
    const good = { week_start: WEEK, build_id: BUILD, kind: "works", chunk: 0, total_chunks: 1, items: [work("W1")] };
    expect((await upload("/alerts/feed/chunk", { ...good, week_start: "2026-11-03" })).status).toBe(400);
    expect((await upload("/alerts/feed/chunk", { ...good, kind: "other" })).status).toBe(400);
    expect((await upload("/alerts/feed/chunk", { ...good, chunk: 1 })).status).toBe(400);
    expect((await upload("/alerts/feed/chunk", { ...good, items: Array.from({ length: 201 }, (_, i) => work(`W${i + 1}`)) })).status).toBe(400);
    expect((await upload("/alerts/feed/chunk", { ...good, items: [{ id: "bad" }] })).status).toBe(400);
    expect((await upload("/alerts/feed/chunk", { ...good, items: [work("W1", { author_names: ["A".repeat(101)] })] })).status).toBe(400);
    expect((await upload("/alerts/feed/chunk", { ...good, items: [work("W1", { author_names: Array.from({ length: 21 }, () => "A") })] })).status).toBe(400);
  });
});
