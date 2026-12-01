import { env } from "cloudflare:test";
import { describe, expect, it } from "vitest";
import type { Preferences } from "../src/alerts";
import { matchWorks, runAlertSends, type WorkRecord } from "../src/alerts_send";
import type { Env } from "../src/env";
import type { EmailSender, OutgoingMail } from "../src/mail";
import { clearAlerts, DAY, weekMs, type FeedWork } from "./alerts_fixtures";
import { countD1, type D1Counts } from "./d1_counter";

const WEEK = "2026-11-02";
const BATCH_SIZE = 3;
const TICK_MS = 15 * 60 * 1000;
const READERS = 80;
const WORKS = 450;

class CaptureSender implements EmailSender {
  calls: OutgoingMail[] = [];
  async send(mail: OutgoingMail): Promise<string> {
    this.calls.push(mail);
    return `cohort-${this.calls.length}`;
  }
}

interface ReaderSpec {
  id: string;
  preferences: Preferences;
}

function random(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state * 1664525 + 1013904223) >>> 0;
    return state / 0x100000000;
  };
}

function makeWorks(seed: number): { feed: FeedWork[]; records: WorkRecord[]; sources: { id: string; display_name: string; two_yr_mean_citedness: number }[] } {
  const next = random(seed);
  const topics = Array.from({ length: 12 }, (_, i) => `T${i}`);
  const places = ["KE", "NO", "DE", "US", "CA"];
  const authors = Array.from({ length: 20 }, (_, i) => `A${i}`);
  const institutions = Array.from({ length: 15 }, (_, i) => `I${i}`);
  const sources = Array.from({ length: 12 }, (_, i) => ({ id: `S${i}`, display_name: `Journal ${i}`, two_yr_mean_citedness: i / 2 }));
  const feed: FeedWork[] = [];
  const records: WorkRecord[] = [];
  for (let i = 0; i < WORKS; i++) {
    const workTopics = i < 30 ? [...new Set(["T0", "T1", `T${i % 12}`])] : topics.filter(() => next() < 0.19);
    const workPlaces = i < 30 ? ["KE", "NO"] : places.filter(() => next() < 0.31);
    const workAuthors = i < 30 ? [`A${i % 20}`] : authors.filter(() => next() < 0.08);
    const workInstitutions = i < 30 ? [`I${i % 15}`] : institutions.filter(() => next() < 0.09);
    const sourceId = `S${i % sources.length}`;
    const id = `W${String(i).padStart(4, "0")}`;
    const date = new Date(Date.UTC(2026, 10, 3 + (i % 7))).toISOString().slice(0, 10);
    feed.push({
      id,
      title: `Synthetic research work ${i} ${"x".repeat(i % 15)}`,
      publication_date: date,
      topic_ids: workTopics,
      country_codes: workPlaces,
      author_ids: workAuthors,
      institution_ids: workInstitutions,
      source_id: sourceId,
      url: `https://doi.org/10.1234/${id}`,
      abstract_excerpt: `Deterministic abstract for work ${i}.`,
      abstract_state: "complete",
    });
    records.push({
      id,
      title: `Synthetic research work ${i}`,
      publishedAt: Date.parse(`${date}T00:00:00Z`),
      sourceId,
      excerpt: `Deterministic abstract for work ${i}.`,
      abstractState: "complete",
      url: `https://doi.org/10.1234/${id}`,
      citedness: sources[i % sources.length].two_yr_mean_citedness,
      topics: new Set(workTopics),
      places: new Set(workPlaces),
      authors: new Set(workAuthors),
      institutions: new Set(workInstitutions),
    });
  }
  return { feed, records, sources };
}

function makeReaders(): ReaderSpec[] {
  return Array.from({ length: READERS }, (_, index) => {
    const id = `cohort-${String(index).padStart(3, "0")}`;
    const impossible = index >= 77;
    const rules: Preferences["rules"] = [];
    if (index % 4 === 0) rules.push({ allTopics: false, topics: [impossible ? "MISSING" : "T0"], places: [impossible ? "AQ" : "KE"] });
    else if (index % 4 === 1) rules.push({ allTopics: false, topics: [impossible ? "MISSING" : "T0", impossible ? "MISSING2" : "T1"], places: [impossible ? "AQ" : "NO", "DE"] });
    else if (index % 4 === 2) rules.push({ allTopics: false, topics: [impossible ? "MISSING" : "T0"], places: [impossible ? "AQ" : "KE", "NO"] });
    else rules.push({ allTopics: false, topics: [impossible ? "MISSING" : "T0"], places: [impossible ? "AQ" : "US"] });

    const follows = {
      authors: index % 5 === 0 && !impossible ? [`A${index % 20}`] : [],
      institutions: index % 7 === 0 && !impossible ? [`I${index % 15}`] : [],
    };
    const excludeSources = index % 6 === 0 ? [`S${index % 12}`] : [];
    const minCitedness = index % 5 === 0 ? 2 : index % 5 === 1 ? 4 : null;
    return {
      id,
      preferences: { rules, follows, journal: { excludeSources, minCitedness } },
    };
  });
}

async function seedCohort(readers: ReaderSpec[], feed: FeedWork[], sources: { id: string; display_name: string; two_yr_mean_citedness: number }[]): Promise<void> {
  const db = env.ALERTS_DB;
  const weekStart = weekMs(WEEK);
  await db.prepare("INSERT INTO alert_weeks (week_start, build_id, checksum, expected_works, expected_keys, expected_sources, expected_chunks, state, created_at, ready_at, query_version, taxonomy_version, feed_status) VALUES (?1, 'cohort-seed-12345678', 'cohort-checksum', ?2, 0, ?3, 1, 'ready', 0, 0, 'q1', 'tx1', 'complete')").bind(weekStart, feed.length, sources.length).run();
  for (const source of sources) await db.prepare("INSERT INTO alert_week_sources (week_start, source_id, name, type, two_yr_mean_citedness) VALUES (?1, ?2, ?3, 'journal', ?4)").bind(weekStart, source.id, source.display_name, source.two_yr_mean_citedness).run();
  for (const item of feed) {
    const date = item.publication_date as string;
    await db.prepare("INSERT INTO alert_works (week_start, work_id, title, published_at, source_id, source_type, abstract_excerpt, abstract_state, url) VALUES (?1, ?2, ?3, ?4, ?5, 'journal', ?6, 'complete', ?7)")
      .bind(weekStart, item.id, item.title, Date.parse(`${date}T00:00:00Z`), item.source_id ?? null, item.abstract_excerpt ?? null, item.url ?? null).run();
    const keys = [
      ...(item.topic_ids ?? []).map((value) => ["topic", value] as const),
      ...(item.country_codes ?? []).map((value) => ["place", value] as const),
      ...(item.author_ids ?? []).map((value) => ["author", value] as const),
      ...(item.institution_ids ?? []).map((value) => ["institution", value] as const),
    ];
    if (keys.length) await db.batch(keys.map(([kind, value]) => db.prepare("INSERT INTO alert_work_keys (week_start, work_id, kind, value) VALUES (?1, ?2, ?3, ?4)").bind(weekStart, item.id, kind, value)));
  }
  for (const reader of readers) {
    await db.prepare("INSERT INTO alert_subscribers (id, email_hash, email, state, consent_version, consented_at, preference_revision, created_at, updated_at) VALUES (?1, ?2, ?3, 'active', 'v', ?4, 1, 0, 0)")
      .bind(reader.id, `hash-${reader.id}`, `${reader.id}@example.org`, Date.UTC(2026, 0, 1)).run();
    for (const [position, rule] of reader.preferences.rules.entries()) {
      const ruleId = `${reader.id}-r${position}`;
      await db.prepare("INSERT INTO alert_rules (id, subscriber_id, position, all_topics) VALUES (?1, ?2, ?3, 0)").bind(ruleId, reader.id, position).run();
      for (const topic of rule.topics) await db.prepare("INSERT INTO alert_rule_topics (rule_id, topic_id) VALUES (?1, ?2)").bind(ruleId, topic).run();
      for (const place of rule.places) await db.prepare("INSERT INTO alert_rule_places (rule_id, place_key) VALUES (?1, ?2)").bind(ruleId, place).run();
    }
    for (const [kind, ids] of [["author", reader.preferences.follows.authors], ["institution", reader.preferences.follows.institutions]] as const) {
      for (const followed of ids) await db.prepare("INSERT INTO alert_follows (subscriber_id, kind, entity_id) VALUES (?1, ?2, ?3)").bind(reader.id, kind, followed).run();
    }
    await db.prepare("INSERT INTO alert_journal_filters (subscriber_id, min_two_yr_mean_citedness) VALUES (?1, ?2)").bind(reader.id, reader.preferences.journal.minCitedness).run();
    for (const excluded of reader.preferences.journal.excludeSources) await db.prepare("INSERT INTO alert_journal_exclusions (subscriber_id, source_id) VALUES (?1, ?2)").bind(reader.id, excluded).run();
  }
}

function bytes(value: string): number {
  return new TextEncoder().encode(value).length;
}

describe("research update cohort measurement", () => {
  it("measures D1 use across an 80-reader cohort", async () => {
    await clearAlerts();
    const readers = makeReaders();
    const { feed, records, sources } = makeWorks(0x5eed1234);
    await seedCohort(readers, feed, sources);

    const expected = new Set(readers.filter((reader) => matchWorks(reader.preferences, records).total > 0).map((reader) => reader.id));
    const sender = new CaptureSender();
    const envCopy = { ...env, ALERTS_OPEN: "true" } as unknown as Env;
    const ticks: { due: number; statements: number; batchCalls: number; readersSent: number; wallMs: number; maxHtmlBytes: number; maxTextBytes: number }[] = [];
    let now = Date.UTC(2026, 10, 9, 14, 5);
    while (true) {
      const counts: D1Counts = { statements: 0, batchCalls: 0 };
      envCopy.ALERTS_DB = countD1(env.ALERTS_DB, counts);
      const before = sender.calls.length;
      const start = performance.now();
      const summary = await runAlertSends(envCopy, now, sender);
      const wallMs = performance.now() - start;
      const sent = sender.calls.slice(before);
      ticks.push({
        due: summary.due,
        statements: counts.statements,
        batchCalls: counts.batchCalls,
        readersSent: summary.sent,
        wallMs,
        maxHtmlBytes: Math.max(0, ...sent.map((mail) => bytes(mail.html ?? ""))),
        maxTextBytes: Math.max(0, ...sent.map((mail) => bytes(mail.text))),
      });
      expect(summary.sent).toBe(sent.length);
      expect(counts.statements).toBeLessThanOrEqual(50);
      if (summary.due === 0) break;
      now += TICK_MS;
      expect(ticks.length).toBeLessThanOrEqual(READERS + 1);
    }

    const sentIds = sender.calls.map((mail) => mail.to.slice(0, -"@example.org".length));
    expect(sentIds.length).toBe(expected.size);
    expect(new Set(sentIds).size).toBe(sentIds.length);
    expect(new Set(sentIds)).toEqual(expected);
    const workTicks = ticks.filter((tick) => tick.due > 0);
    expect(workTicks.length).toBeGreaterThanOrEqual(Math.ceil(expected.size / BATCH_SIZE));
    expect(workTicks.length).toBeLessThanOrEqual(Math.ceil(expected.size / BATCH_SIZE) + 1);

    const replayCounts: D1Counts = { statements: 0, batchCalls: 0 };
    const replayEnv = { ...env, ALERTS_OPEN: "true", ALERTS_DB: countD1(env.ALERTS_DB, replayCounts) } as unknown as Env;
    const replay = await runAlertSends(replayEnv, now + TICK_MS, sender);
    expect(replay.sent).toBe(0);
    expect(replayCounts.statements).toBeLessThanOrEqual(50);
    expect(sender.calls).toHaveLength(expected.size);

    const totalStatements = ticks.reduce((sum, tick) => sum + tick.statements, 0);
    const maxBytes = Math.max(0, ...ticks.flatMap((tick) => [tick.maxHtmlBytes, tick.maxTextBytes]));
    const wallMs = Math.round(ticks.reduce((sum, tick) => sum + tick.wallMs, 0));
    const summary = {
      ticks: workTicks.length,
      invocationsIncludingEmptyProbe: ticks.length,
      maxStatements: Math.max(...ticks.map((tick) => tick.statements)),
      meanStatements: Number((totalStatements / ticks.length).toFixed(2)),
      maxBatchCalls: Math.max(...ticks.map((tick) => tick.batchCalls)),
      meanBatchCalls: Number((ticks.reduce((sum, tick) => sum + tick.batchCalls, 0) / ticks.length).toFixed(2)),
      readersSent: sender.calls.length,
      replayStatements: replayCounts.statements,
      maxHtmlBytes: Math.max(...ticks.map((tick) => tick.maxHtmlBytes)),
      maxTextBytes: Math.max(...ticks.map((tick) => tick.maxTextBytes)),
      maxBytes,
      wallMs,
    };
    console.log(`COHORT_SUMMARY ${JSON.stringify(summary)}`);
  }, 30000);
});
