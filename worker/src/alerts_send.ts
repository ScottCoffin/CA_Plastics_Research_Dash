import type { Preferences } from "./alerts";
import { issueAlertToken } from "./alerts";
import { alertMailMapping } from "./alerts_webhook";
import { isPilotReader } from "./alerts_pilot";
import { COUNTRY_CONTINENT, CONTINENTS, normalizePlace, placeLabel } from "./alerts_places";
import { b64url } from "./crypto";
import { alertsAreOpen, requireSecret, type Env } from "./env";
import { chooseSender, type EmailSender, MailHttpError } from "./mail";
import { mailBudget, mailBudgetReservation } from "./mail_budget";
import { brandedHtml, escapeHtml, listUnsubscribeHeaders } from "./templates";

/**
 * ALERTS-GLOBAL slice 3: matching, rendering and sending of the weekly digest
 * (docs/ALERTS_GLOBAL_DESIGN.md section 4 steps 4-5 and section 7).
 */

const HOUR_MS = 60 * 60 * 1000;
const DAY_MS = 24 * HOUR_MS;
export const DISPLAY_LIMIT = 40;
export const HTML_BUDGET_BYTES = 80 * 1024;
export const TEXT_BUDGET_BYTES = 20 * 1024;
// Three readers per tick keeps D1 statements under the free plan limit of 50.
const BATCH_SIZE = 3;
const LEASE_MS = 5 * 60 * 1000;
const RETRY_WINDOW_MS = DAY_MS;
const RETRY_BACKOFF_MS = 10 * 60 * 1000;
const MAX_ATTEMPTS = 8;
const UNSUBSCRIBE_TTL_MS = 400 * DAY_MS;
const MANAGE_TTL_MS = 7 * DAY_MS;
const encoder = new TextEncoder();

// ---- matching (pure) ----

export interface WorkRecord {
  id: string;
  title: string;
  publishedAt: number | null;
  sourceId: string | null;
  sourceName?: string | null;
  authorNames?: string[];
  excerpt: string | null;
  abstractState: "unavailable" | "complete" | "truncated";
  url: string | null;
  /** Source two-year mean citedness; null when the source or metric is unknown. */
  citedness: number | null;
  topics: ReadonlySet<string>;
  places: ReadonlySet<string>;
  authors: ReadonlySet<string>;
  institutions: ReadonlySet<string>;
}

export interface MatchedWork {
  work: WorkRecord;
  reasons: string[];
  /** Places this work counts in (empty for a work that matched only through follows). */
  countedPlaces: string[];
  viaRule: boolean;
}

export interface MatchResult {
  /** Ranked newest first, work ID as tie-break. */
  works: MatchedWork[];
  total: number;
  perPlace: { key: string; label: string; count: number }[];
  overlapWorks: number;
  followOnly: number;
}

/**
 * Design section 2: "In one rule, a work must have all selected topics and match any selected place." "All topics"
 * allows works with no topic tags. A followed author or institution qualifies independently of the rules.
 * Journal screens then apply: explicit exclusions drop a work; a threshold drops a work only when its source metric
 * is known and below the minimum (equal passes, unknown stays).
 */
export function matchWorks(prefs: Preferences, works: readonly WorkRecord[]): MatchResult {
  const excluded = new Set(prefs.journal.excludeSources.map((s) => s.toUpperCase()));
  const minimum = prefs.journal.minCitedness;
  const authors = new Set(prefs.follows.authors.map((a) => a.toUpperCase()));
  const institutions = new Set(prefs.follows.institutions.map((i) => i.toUpperCase()));
  const rules = prefs.rules.map((r) => ({ allTopics: r.allTopics, topics: r.topics, places: r.places.map(normalizePlace) }));

  const matched: MatchedWork[] = [];
  for (const work of works) {
    const counted = new Set<string>();
    const reasons: string[] = [];
    let viaRule = false;
    for (const rule of rules) {
      const topicsOk = rule.allTopics || (rule.topics.length > 0 && rule.topics.every((t) => work.topics.has(t)));
      if (!topicsOk) continue;
      const hit = rule.places.filter((p) => work.places.has(p));
      if (hit.length === 0) continue;
      viaRule = true;
      for (const p of hit) counted.add(p);
      const reason = `Matches your topics in ${hit.map(placeLabel).join(", ")}`;
      if (!reasons.includes(reason)) reasons.push(reason);
    }
    const followedAuthor = [...work.authors].some((a) => authors.has(a));
    const followedInstitution = [...work.institutions].some((i) => institutions.has(i));
    if (followedAuthor) reasons.push("By an author you follow");
    if (followedInstitution) reasons.push("From an institution you follow");
    if (!viaRule && !followedAuthor && !followedInstitution) continue;
    if (work.sourceId !== null && excluded.has(work.sourceId.toUpperCase())) continue;
    if (minimum !== null && work.citedness !== null && work.citedness < minimum) continue;
    matched.push({ work, reasons, countedPlaces: [...counted], viaRule });
  }

  matched.sort((a, b) => {
    const da = a.work.publishedAt ?? Number.NEGATIVE_INFINITY;
    const db = b.work.publishedAt ?? Number.NEGATIVE_INFINITY;
    if (da !== db) return db - da;
    return a.work.id < b.work.id ? -1 : a.work.id > b.work.id ? 1 : 0;
  });

  const counts = new Map<string, number>();
  let overlapWorks = 0;
  let followOnly = 0;
  for (const m of matched) {
    if (!m.viaRule) followOnly += 1;
    if (m.countedPlaces.length > 1) overlapWorks += 1;
    for (const p of m.countedPlaces) counts.set(p, (counts.get(p) ?? 0) + 1);
  }
  const perPlace = [...counts.entries()]
    .map(([key, count]) => ({ key, label: placeLabel(key), count }))
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label));
  return { works: matched, total: matched.length, perPlace, overlapWorks, followOnly };
}

// ---- rendering ----

export interface DigestInput {
  match: MatchResult;
  /** Saved rule selections used to explain the exact topic-combination × place totals. */
  preferences?: Pick<Preferences, "rules">;
  weekStart: number;
  siteOrigin: string;
  settingsUrl: string;
  unsubscribeUrl: string;
}

export interface RenderedDigest {
  subject: string;
  text: string;
  html: string;
  shown: string[];
}

const isoDate = (ms: number): string => new Date(ms).toISOString().slice(0, 10);
const papers = (n: number): string => `${n} ${n === 1 ? "paper" : "papers"}`;
const openAlexUrl = (id: string): string => `https://openalex.org/${id}`;
const bytes = (s: string): number => encoder.encode(s).length;

function shorten(excerpt: string, maxChars: number): { text: string; cut: boolean } {
  const clean = excerpt.replace(/\s+/g, " ").trim();
  const chars = Array.from(clean);
  if (chars.length <= maxChars) return { text: clean, cut: false };
  const visibleLimit = Math.max(0, maxChars - 1); // Reserve one character for the ellipsis.
  const slice = chars.slice(0, visibleLimit).join("");
  const at = slice.lastIndexOf(" ");
  const body = (at > 40 ? slice.slice(0, at) : slice).trimEnd();
  return { text: `${body}…`, cut: true };
}

const TOPIC_LABELS: Readonly<Record<string, string>> = {
  occurrence_and_monitoring: "Occurrence and monitoring",
  analytical_methods: "Analytical methods",
  fate_transport_and_sorption: "Fate, transport and sorption",
  wastewater_and_treatment: "Wastewater and treatment",
  ecotoxicology_and_trophic_transfer: "Ecotoxicology and trophic transfer",
  soil_and_agriculture: "Soil and agriculture",
  human_exposure_and_health_risk: "Human exposure and health risk",
  air: "Air",
  risk_assessment: "Risk assessment",
  plastisphere: "Plastisphere",
  plastic_associated_chemicals: "Plastic-associated chemicals",
  lca_and_sustainability: "Life-cycle and sustainability",
  waste_management_and_recycling: "Waste management and recycling",
  waste_trade_and_global_flows: "Waste trade and global flows",
  policy_law_and_governance: "Policy, law and governance",
  behaviour_and_perception: "Behaviour and perception",
  justice_colonialism_and_power: "Justice, colonialism and power",
  litter_and_trash: "Litter and trash",
  bioplastics_and_alternatives: "Bioplastics and alternatives",
  safe_and_sustainable_by_design: "Safe and sustainable by design",
  culture_media_and_discourse: "Culture, media and discourse",
};

function topicLabel(topic: string): string {
  return TOPIC_LABELS[topic] ?? topic.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function topicPlaceSummary(input: DigestInput): string[] {
  const rules = input.preferences?.rules;
  if (!rules?.length) return [];
  const counts = new Map<string, { topics: string; place: string; count: number }>();
  for (const rule of rules) {
    const topicIds = rule.allTopics ? [] : [...rule.topics].sort();
    const topicKey = rule.allTopics ? "*" : topicIds.join("\u001f");
    const topics = rule.allTopics ? "All topics" : topicIds.map(topicLabel).join(" + ");
    for (const rawPlace of rule.places) {
      const place = normalizePlace(rawPlace);
      const key = `${topicKey}\u001e${place}`;
      if (!counts.has(key)) counts.set(key, { topics, place, count: 0 });
    }
  }
  for (const matched of input.match.works) {
    const countedPairs = new Set<string>();
    for (const rule of rules) {
      const topicIds = rule.allTopics ? [] : [...rule.topics].sort();
      if (!rule.allTopics && !topicIds.every((topic) => matched.work.topics.has(topic))) continue;
      for (const rawPlace of rule.places) {
        const place = normalizePlace(rawPlace);
        if (!matched.countedPlaces.includes(place)) continue;
        const key = `${rule.allTopics ? "*" : topicIds.join("\u001f")}\u001e${place}`;
        if (countedPairs.has(key)) continue;
        countedPairs.add(key);
        const count = counts.get(key);
        if (count) count.count += 1;
      }
    }
  }
  return [...counts.values()].map(({ topics, place, count }) => `${topics} · ${placeLabel(place)}: ${papers(count)}`);
}

function broadRuleSummary(input: DigestInput): string[] {
  const rules = input.preferences?.rules.filter((rule) =>
    rule.allTopics || rule.places.some((place) => {
      const key = normalizePlace(place);
      return key === "world" || Object.hasOwn(CONTINENTS, key);
    }),
  ) ?? [];
  if (!rules.length) return [];

  const counts = new Map<string, { topic: string; country: string; count: number }>();
  let representedWorks = 0;
  let pairedWorks = 0;
  for (const matched of input.match.works) {
    const broadHits = rules.filter((rule) => {
      const topicHit = rule.allTopics || rule.topics.every((topic) => matched.work.topics.has(topic));
      const placeHit = rule.places.some((place) => matched.countedPlaces.includes(normalizePlace(place)));
      return topicHit && placeHit;
    });
    if (!broadHits.length) continue;
    representedWorks += 1;
    const topics = [...matched.work.topics];
    const countries = new Set([...matched.work.places]
      .map((place) => place.trim().toUpperCase())
      .filter((place) => /^[A-Z]{2}$/.test(place) && Object.hasOwn(COUNTRY_CONTINENT, place)));
    if (topics.length && countries.size) pairedWorks += 1;
    for (const topic of topics) {
      for (const country of countries) {
        const key = `${topic}\u001f${country}`;
        const pair = counts.get(key);
        if (pair) pair.count += 1;
        else counts.set(key, { topic, country, count: 1 });
      }
    }
  }
  if (!representedWorks) return [];

  const topPairs = [...counts.values()]
    .sort((a, b) => b.count - a.count || a.topic.localeCompare(b.topic) || a.country.localeCompare(b.country))
    .slice(0, 6);
  const lines = topPairs.length
    ? [`Actual tagged topics × affiliation countries (top ${topPairs.length}):`, ...topPairs.map(({ topic, country, count }) => `• ${topicLabel(topic)} · ${placeLabel(country)}: ${papers(count)}`)]
    : [];
  if (topPairs.length) lines.push("A paper can appear in more than one pair.");
  if (pairedWorks < representedWorks) lines.push("Papers without a topic tag or known country code are omitted from this breakdown.");
  return lines;
}

interface DigestSummary {
  subject: string;
  date: string;
  lines: string[];
}

function buildDigestSummary(input: DigestInput): DigestSummary {
  const { match } = input;
  const date = isoDate(input.weekStart);
  const subject = `New plastics research for your updates: ${papers(match.total)} (week of ${date})`;
  const summaryLines: string[] = [`${papers(match.total)} published in the week of ${date} match your updates.`];
  if (input.preferences?.rules.length) {
    if (match.perPlace.length > 0) {
      summaryLines.push(`By place: ${match.perPlace.map((p) => `${p.label} ${p.count}`).join(", ")}.`);
    }
    const intersections = topicPlaceSummary(input);
    if (intersections.length) summaryLines.push(`By topic and place:\n${intersections.map((line) => `• ${line}`).join("\n")}`);
  } else if (match.perPlace.length > 0) {
    summaryLines.push(`By place: ${match.perPlace.map((p) => `${p.label} ${p.count}`).join(", ")}.`);
  }
  const broad = broadRuleSummary(input);
  if (broad.length) summaryLines.push(broad.join("\n"));
  if (match.overlapWorks > 0) {
    summaryLines.push(
      `${papers(match.overlapWorks)} ${match.overlapWorks === 1 ? "involves" : "involve"} more than one of your places, so each place counts them and the place totals can add up to more than ${match.total}.`,
    );
  }
  if (match.followOnly > 0) summaryLines.push(`${papers(match.followOnly)} matched only through authors or institutions you follow.`);
  return { subject, date, lines: summaryLines };
}

interface PaperFragment {
  text: string;
  html: string;
  textBytes: number;
  htmlBytes: number;
}

const DIGEST_PARA_STYLE = "margin:0 0 14px;font-family:'Helvetica Neue',Arial,sans-serif;font-size:15px;line-height:1.55;color:#17263D";

function renderPaperFragment(m: MatchedWork, index: number, maxExcerpt: number): PaperFragment {
  const w = m.work;
  const authorNames = w.authorNames?.filter(Boolean) ?? [];
  const authors = authorNames.length > 5 ? `${authorNames.slice(0, 5).join(", ")}, et al.` : authorNames.join(", ");
  const tags = [...w.topics].slice(0, 5).map(topicLabel);
  const meta = [authors || null, w.sourceName?.trim() || null, w.publishedAt !== null ? `Published ${isoDate(w.publishedAt)}` : null, ...m.reasons].filter(Boolean).join(" | ");
  const workUrl = openAlexUrl(w.id);
  let excerptText = "";
  let readMore: string | null = null;
  if (w.excerpt !== null && w.abstractState !== "unavailable") {
    const cut = shorten(w.excerpt, maxExcerpt);
    excerptText = cut.text;
    if (w.abstractState === "truncated" || cut.cut) readMore = w.url ?? workUrl;
  }
  const lines = [`${index + 1}. ${w.title}`, `   ${meta}`];
  if (tags.length) lines.push(`   Tags: ${tags.join(", ")}`);
  if (excerptText) lines.push(`   “${excerptText}”`);
  if (readMore) lines.push(`   Read more: ${readMore}`);
  lines.push(`   OpenAlex: ${workUrl}`);
  const text = lines.join("\n");
  const style = "font-family:'Helvetica Neue',Arial,sans-serif;color:#17263D";
  const html =
    `<div style="margin:0 0 20px;${style}"><a href="${escapeHtml(workUrl)}" style="color:#17263D;font-size:17px;font-weight:bold;text-decoration:underline">${escapeHtml(w.title)}</a>` +
    `<div style="margin:4px 0 0;color:#436487;font-size:13px;line-height:1.5">${escapeHtml(meta)}</div>` +
    (tags.length ? `<div style="margin:5px 0 0;color:#436487;font-size:12px;line-height:1.45"><strong>Tags:</strong> ${escapeHtml(tags.join(", "))}</div>` : "") +
    (excerptText ? `<div style="margin:8px 0 0;font-size:15px;line-height:1.55">“${escapeHtml(excerptText)}”${readMore ? ` <a href="${escapeHtml(readMore)}" style="color:#436487;text-decoration:underline">Read more</a>` : ""}</div>` : "") +
    `</div>`;
  return { text, html, textBytes: bytes(text), htmlBytes: bytes(html) };
}

interface DigestFrame {
  textPrefix: string;
  textSuffix: string;
  htmlPrefix: string;
  htmlSuffix: string;
  textBaseBytes: number;
  htmlBaseBytes: number;
}

interface DigestStatic {
  summaryTextPrefix: string;
  summaryTextBytes: number;
  summaryHtml: string;
  summaryHtmlBytes: number;
  textSuffix: string;
  textSuffixBytes: number;
  htmlSuffix: string;
  htmlSuffixBytes: number;
  htmlShellBytes: number;
}

function brandedDigest(input: DigestInput, summary: DigestSummary, bodyHtml: string): string {
  return brandedHtml({
    preheader: summary.lines[0] ?? summary.subject,
    heading: "Your weekly research updates",
    bodyHtml,
    links: {
      settingsUrl: input.settingsUrl,
      unsubscribeUrl: input.unsubscribeUrl,
      settingsLabel: "Change what you follow",
      unsubscribeLabel: "Stop these updates",
    },
    fullWidth: true,
  });
}

function buildDigestStatic(input: DigestInput, summary: DigestSummary): DigestStatic {
  const summaryHtml = summary.lines.map((line, index) =>
    `<p style="${DIGEST_PARA_STYLE}${index === 0 ? ";font-size:16px;font-weight:bold" : ""}">${escapeHtml(line).replace(/\n/g, "<br>")}</p>`,
  ).join("");
  const summaryTextPrefix = `${summary.lines.join("\n\n")}\n\n`;
  const textSuffix = `\n\nExplore more research: ${input.siteOrigin}/\n\nSettings: ${input.settingsUrl}\nUnsubscribe (one click): ${input.unsubscribeUrl}\n`;
  const htmlSuffix = `<p style="${DIGEST_PARA_STYLE}"><a href="${escapeHtml(`${input.siteOrigin}/`)}" style="color:#436487;text-decoration:underline">Explore more research</a></p>`;
  const marker = "__DIGEST_BODY_SIZE_MARKER__";
  const htmlShellBytes = bytes(brandedDigest(input, summary, marker)) - bytes(marker);
  return {
    summaryTextPrefix,
    summaryTextBytes: bytes(summaryTextPrefix),
    summaryHtml,
    summaryHtmlBytes: bytes(summaryHtml),
    textSuffix,
    textSuffixBytes: bytes(textSuffix),
    htmlSuffix,
    htmlSuffixBytes: bytes(htmlSuffix),
    htmlShellBytes,
  };
}

function buildDigestFrame(input: DigestInput, show: number, common: DigestStatic): DigestFrame {
  const shownCount = show ? `Showing the ${show} newest of ${input.match.total}.` : `Showing 0 of ${input.match.total} papers.`;
  const countParagraph = `<p style="${DIGEST_PARA_STYLE}">${escapeHtml(shownCount)}</p>`;
  const countText = `${shownCount}\n\n`;
  const textPrefix = common.summaryTextPrefix + countText;
  const htmlPrefix = common.summaryHtml + countParagraph;
  return {
    textPrefix,
    textSuffix: common.textSuffix,
    htmlPrefix,
    htmlSuffix: common.htmlSuffix,
    textBaseBytes: common.summaryTextBytes + bytes(countText) + common.textSuffixBytes,
    htmlBaseBytes: common.htmlShellBytes + common.summaryHtmlBytes + bytes(countParagraph) + common.htmlSuffixBytes,
  };
}

function renderFragments(input: DigestInput, summary: DigestSummary, frame: DigestFrame, fragments: readonly PaperFragment[], show: number): RenderedDigest {
  const selected = fragments.slice(0, show);
  return {
    subject: summary.subject,
    text: frame.textPrefix + selected.map((fragment) => fragment.text).join("\n\n") + frame.textSuffix,
    html: brandedDigest(input, summary, frame.htmlPrefix + selected.map((fragment) => fragment.html).join("") + frame.htmlSuffix),
    shown: input.match.works.slice(0, show).map((matched) => matched.work.id),
  };
}

interface FittingPrefix {
  fragments: PaperFragment[];
  count: number;
  frame: DigestFrame;
}

function renderFittingPrefix(input: DigestInput, common: DigestStatic, limit: number, maxExcerpt: number): FittingPrefix {
  const fragments: PaperFragment[] = [];
  let textBytes = 0;
  let htmlBytes = 0;
  let frame = buildDigestFrame(input, 0, common);
  for (let index = 0; index < limit; index += 1) {
    const fragment = renderPaperFragment(input.match.works[index], index, maxExcerpt);
    const count = index + 1;
    const candidateFrame = buildDigestFrame(input, count, common);
    const candidateTextBytes = textBytes + fragment.textBytes + (count > 1 ? 2 : 0);
    const candidateHtmlBytes = htmlBytes + fragment.htmlBytes;
    if (candidateFrame.textBaseBytes + candidateTextBytes > TEXT_BUDGET_BYTES ||
        candidateFrame.htmlBaseBytes + candidateHtmlBytes > HTML_BUDGET_BYTES) break;
    fragments.push(fragment);
    textBytes = candidateTextBytes;
    htmlBytes = candidateHtmlBytes;
    frame = candidateFrame;
  }
  return { fragments, count: fragments.length, frame };
}

/**
 * Up to 40 works. If the render exceeds the design budget (80 KiB HTML, 20 KiB text) shorten excerpts at word
 * boundaries, then show fewer works with the same total and the explore link.
 */
export function renderDigest(input: DigestInput): RenderedDigest {
  const summary = buildDigestSummary(input);
  const requested = Math.min(DISPLAY_LIMIT, input.match.works.length);
  const common = buildDigestStatic(input, summary);
  const standard = renderFittingPrefix(input, common, requested, 175);
  if (standard.count === requested) {
    const out = renderFragments(input, summary, standard.frame, standard.fragments, standard.count);
    if (bytes(out.text) <= TEXT_BUDGET_BYTES && bytes(out.html) <= HTML_BUDGET_BYTES) return out;
  }

  // Try shorter previews only when needed. Since clipping can add Read more links, retain whichever tier fits more.
  const shorter = renderFittingPrefix(input, common, requested, 120);
  const best = shorter.count > standard.count ? shorter : standard;
  if (best.count > 0) {
    const out = renderFragments(input, summary, best.frame, best.fragments, best.count);
    if (bytes(out.text) <= TEXT_BUDGET_BYTES && bytes(out.html) <= HTML_BUDGET_BYTES) return out;
  }

  // A verbose summary can leave no room for a paper. Keep exact topic/place totals and the required footer.
  if (standard.frame.textBaseBytes <= TEXT_BUDGET_BYTES && standard.frame.htmlBaseBytes <= HTML_BUDGET_BYTES) {
    return renderFragments(input, summary, standard.frame, [], 0);
  }

  const compactLines = summary.lines.filter((line, index) => index === 0 || line.startsWith("By topic and place:\n"));
  compactLines.push("Additional summary details were omitted to fit this email.");
  const compact = { ...summary, lines: compactLines };
  const compactCommon = buildDigestStatic(input, compact);
  const compactFrame = buildDigestFrame(input, 0, compactCommon);
  if (compactFrame.textBaseBytes <= TEXT_BUDGET_BYTES && compactFrame.htmlBaseBytes <= HTML_BUDGET_BYTES) {
    return renderFragments(input, compact, compactFrame, [], 0);
  }
  const bare = { ...summary, lines: [summary.lines[0] ?? `${papers(input.match.total)} match your updates.`, "Detailed topic and place counts were omitted to fit this email."] };
  const bareCommon = buildDigestStatic(input, bare);
  const bareFrame = buildDigestFrame(input, 0, bareCommon);
  const out = renderFragments(input, bare, bareFrame, [], 0);
  if (bytes(out.text) > TEXT_BUDGET_BYTES || bytes(out.html) > HTML_BUDGET_BYTES) {
    throw new Error("digest summary and required links exceed the configured mail size budgets");
  }
  return out;
}

// ---- sending ----

export interface SendSummary {
  open: boolean;
  week: string | null;
  due: number;
  sent: number;
  skipped: number;
  failed: number;
  released: number;
  ceilingReached: boolean;
  /** Attempts unresolved after the 24 hour retry window: owner review. */
  overdue: number;
}

interface DeliveryState {
  attempts: number;
  payload: string | null;
  preference_revision: number;
  sub_state: string | null;
  sub_revision: number | null;
  email: string | null;
}

interface FrozenMail {
  subject: string;
  text: string;
  html: string;
  headers: Record<string, string>;
}

async function retryKey(env: Env): Promise<CryptoKey> {
  const secret = encoder.encode(requireSecret(env.ALERTS_HASH_KEY, "ALERTS_HASH_KEY"));
  const material = await crypto.subtle.importKey("raw", secret, "HKDF", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({
    name: "HKDF", hash: "SHA-256", salt: new Uint8Array(0),
    info: encoder.encode("plastiverse:alerts:digest-retry:aes-gcm:v1"),
  }, material, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
}

function decodeBase64url(value: string): Uint8Array<ArrayBuffer> {
  return Uint8Array.from(atob(value.replace(/-/g, "+").replace(/_/g, "/")), (char) => char.charCodeAt(0));
}

async function freezeMail(key: CryptoKey, mail: FrozenMail, context: Uint8Array<ArrayBuffer>): Promise<string> {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const sealed = await crypto.subtle.encrypt(
    { name: "AES-GCM", iv, additionalData: context }, key, encoder.encode(JSON.stringify(mail)),
  );
  return `v1.${b64url(iv)}.${b64url(new Uint8Array(sealed))}`;
}

async function thawMail(key: CryptoKey, payload: string, context: Uint8Array<ArrayBuffer>): Promise<FrozenMail> {
  const [version, iv, sealed] = payload.split(".");
  if (version !== "v1" || !iv || !sealed) throw new Error("invalid retry payload");
  const body = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: decodeBase64url(iv), additionalData: context }, key, decodeBase64url(sealed),
  );
  return JSON.parse(new TextDecoder().decode(body)) as FrozenMail;
}

async function loadPreferences(db: D1Database, subscriberId: string): Promise<Preferences> {
  const rules = await db
    .prepare(
      "SELECT r.all_topics AS all_topics, " +
        "(SELECT json_group_array(topic_id) FROM alert_rule_topics WHERE rule_id = r.id) AS topics, " +
        "(SELECT json_group_array(place_key) FROM alert_rule_places WHERE rule_id = r.id) AS places " +
        "FROM alert_rules r WHERE r.subscriber_id = ?1 ORDER BY r.position",
    )
    .bind(subscriberId)
    .all<{ all_topics: number; topics: string; places: string }>();
  const rest = await db
    .prepare(
      "SELECT 'f' AS k, kind AS a, entity_id AS b FROM alert_follows WHERE subscriber_id = ?1 " +
        "UNION ALL SELECT 'x', source_id, NULL FROM alert_journal_exclusions WHERE subscriber_id = ?1 " +
        "UNION ALL SELECT 'm', NULL, min_two_yr_mean_citedness FROM alert_journal_filters WHERE subscriber_id = ?1",
    )
    .bind(subscriberId)
    .all<{ k: string; a: string | null; b: string | number | null }>();
  const prefs: Preferences = {
    rules: rules.results.map((r) => ({
      allTopics: r.all_topics === 1,
      topics: JSON.parse(r.topics) as string[],
      places: JSON.parse(r.places) as string[],
    })),
    follows: { authors: [], institutions: [] },
    journal: { excludeSources: [], minCitedness: null },
  };
  for (const row of rest.results) {
    if (row.k === "f" && row.a === "author") prefs.follows.authors.push(String(row.b));
    else if (row.k === "f" && row.a === "institution") prefs.follows.institutions.push(String(row.b));
    else if (row.k === "x" && row.a !== null) prefs.journal.excludeSources.push(row.a);
    else if (row.k === "m" && typeof row.b === "number") prefs.journal.minCitedness = row.b;
  }
  return prefs;
}

/** One indexed lookup of every week work that could match (by place or follow), keys and source metric included. */
export async function loadCandidates(
  db: D1Database,
  weekStart: number,
  prefs: Preferences,
  limit?: number,
  options?: { topicPrefilter?: boolean },
): Promise<WorkRecord[]> {
  const places = [...new Set(prefs.rules.flatMap((r) => r.places.map(normalizePlace)))];
  const authors = [...new Set(prefs.follows.authors.map((a) => a.toUpperCase()))];
  const institutions = [...new Set(prefs.follows.institutions.map((i) => i.toUpperCase()))];
  const binds: (string | number)[] = [weekStart];
  const clauses: string[] = [];
  let placeClauseIndex = -1;
  for (const [kind, values] of [
    ["place", places],
    ["author", authors],
    ["institution", institutions],
  ] as const) {
    if (values.length === 0) continue;
    binds.push(JSON.stringify(values));
    clauses.push(`(kind = '${kind}' AND value IN (SELECT value FROM json_each(?${binds.length})))`);
    if (kind === "place") placeClauseIndex = clauses.length - 1;
  }
  if (options?.topicPrefilter && placeClauseIndex >= 0 && !prefs.rules.some((rule) => rule.allTopics)) {
    const topics = [...new Set(prefs.rules.flatMap((rule) => rule.topics))];
    binds.push(JSON.stringify(topics));
    clauses[placeClauseIndex] = `${clauses[placeClauseIndex].slice(0, -1)} AND work_id IN (` +
      `SELECT work_id FROM alert_work_keys WHERE week_start = ?1 AND kind = 'topic' AND value IN (SELECT value FROM json_each(?${binds.length})))` +
      ")";
  }
  if (clauses.length === 0) return [];
  const result = await db
    .prepare(
      "SELECT w.work_id AS id, w.title AS title, w.published_at AS published_at, w.source_id AS source_id, w.abstract_excerpt AS excerpt, " +
        "w.abstract_state AS state, w.url AS url, s.two_yr_mean_citedness AS citedness, s.name AS source_name, w.author_names_json, " +
        "(SELECT json_group_array(k.kind || ':' || k.value) FROM alert_work_keys k WHERE k.week_start = w.week_start AND k.work_id = w.work_id) AS keys " +
        "FROM alert_works w LEFT JOIN alert_week_sources s ON s.week_start = w.week_start AND s.source_id = w.source_id " +
        `WHERE w.week_start = ?1 AND w.work_id IN (SELECT work_id FROM alert_work_keys WHERE week_start = ?1 AND (${clauses.join(" OR ")})) ` +
        (limit === undefined ? "" : `LIMIT ${Math.max(1, Math.floor(limit))}`),
    )
    .bind(...binds)
    .all<{
      id: string;
      title: string;
      published_at: number | null;
      source_id: string | null;
      source_name: string | null;
      author_names_json: string;
      excerpt: string | null;
      state: "unavailable" | "complete" | "truncated";
      url: string | null;
      citedness: number | null;
      keys: string;
    }>();
  return result.results.map((r) => {
    const sets: Record<string, Set<string>> = { topic: new Set(), place: new Set(), author: new Set(), institution: new Set() };
    for (const key of JSON.parse(r.keys) as string[]) {
      const at = key.indexOf(":");
      sets[key.slice(0, at)]?.add(key.slice(at + 1));
    }
    return {
      id: r.id,
      title: r.title,
      publishedAt: r.published_at,
      sourceId: r.source_id,
      sourceName: r.source_name,
      authorNames: JSON.parse(r.author_names_json) as string[],
      excerpt: r.excerpt,
      abstractState: r.state,
      url: r.url,
      citedness: r.citedness,
      topics: sets.topic,
      places: sets.place,
      authors: sets.author,
      institutions: sets.institution,
    };
  });
}

const OWNS_CLAIM = "subscriber_id = ?1 AND week_start = ?2 AND state = 'claimed' AND claim_expires_at = ?3";
const ACTIVE_REVISION = "EXISTS (SELECT 1 FROM alert_subscribers WHERE id = ?1 AND state = 'active' AND preference_revision = ?4)";
const CLAIM_RELEASE =
  "UPDATE alert_deliveries SET state = CASE WHEN attempts > 0 THEN 'failed' ELSE 'pending' END, claim_expires_at = NULL " +
  `WHERE ${OWNS_CLAIM}`;

type Step = "sent" | "failed" | "skipped" | "busy" | "released" | "ceiling";

async function deliverOne(
  env: Env,
  db: D1Database,
  sender: EmailSender,
  encryptionKey: CryptoKey,
  weekStart: number,
  sub: { id: string; revision: number },
  now: number,
  clock: () => number,
): Promise<Step> {
  const lease = now + LEASE_MS;
  const claim = await db
    .prepare(
      "INSERT INTO alert_deliveries (subscriber_id, week_start, state, claim_expires_at, preference_revision, work_ids) SELECT id, ?2, 'claimed', ?3, ?4, '[]' FROM alert_subscribers WHERE id = ?1 AND state = 'active' " +
        "ON CONFLICT (subscriber_id, week_start) DO UPDATE SET state = 'claimed', claim_expires_at = ?3 WHERE " +
        "alert_deliveries.state = 'pending' " +
        "OR (alert_deliveries.state = 'failed' AND alert_deliveries.first_attempt_at > ?5 AND alert_deliveries.last_attempt_at <= ?6 AND alert_deliveries.attempts < ?7) " +
        "OR (alert_deliveries.state = 'claimed' AND alert_deliveries.claim_expires_at < ?8 AND (alert_deliveries.first_attempt_at IS NULL OR alert_deliveries.first_attempt_at > ?5))",
    )
    .bind(sub.id, weekStart, lease, sub.revision, now - RETRY_WINDOW_MS, now - RETRY_BACKOFF_MS, MAX_ATTEMPTS, now)
    .run();
  if (claim.meta.changes !== 1) return "busy";

  const row = await db
    .prepare(
      "SELECT d.attempts AS attempts, d.payload AS payload, d.preference_revision AS preference_revision, " +
        "s.state AS sub_state, s.preference_revision AS sub_revision, s.email AS email " +
        "FROM alert_deliveries d LEFT JOIN alert_subscribers s ON s.id = d.subscriber_id " +
        "WHERE d.subscriber_id = ?1 AND d.week_start = ?2 AND d.state = 'claimed' AND d.claim_expires_at = ?3",
    )
    .bind(sub.id, weekStart, lease)
    .first<DeliveryState>();
  const skip = async (): Promise<Step> => {
    await db
      .prepare(`UPDATE alert_deliveries SET state = 'skipped', claim_expires_at = NULL, payload = NULL, work_ids = '[]' WHERE ${OWNS_CLAIM}`)
      .bind(sub.id, weekStart, lease)
      .run();
    return "skipped";
  };
  if (row === null || row.sub_state !== "active" || row.sub_revision === null || row.email === null) return skip();

  const revision = row.sub_revision;
  const context = new Uint8Array(encoder.encode(JSON.stringify([sub.id, weekStart, revision])));
  let mail: FrozenMail;
  if (row.payload !== null && revision === row.preference_revision) {
    mail = await thawMail(encryptionKey, row.payload, context);
  } else {
    // A provider retry must use the same body. Never retry with stale choices.
    if (row.attempts > 0) return skip();
    const prefs = await loadPreferences(db, sub.id);
    const match = matchWorks(prefs, await loadCandidates(db, weekStart, prefs));
    if (match.total === 0) return skip();
    const unsub = await issueAlertToken(db, sub.id, "unsubscribe", now, UNSUBSCRIBE_TTL_MS);
    const manage = await issueAlertToken(db, sub.id, "manage", now, MANAGE_TTL_MS);
    await db.batch([unsub.statement, manage.statement]);
    const digest = renderDigest({
      match,
      preferences: prefs,
      weekStart,
      siteOrigin: env.SITE_ORIGIN,
      settingsUrl: `${env.SITE_ORIGIN}/updates/manage#token=${manage.token}`,
      unsubscribeUrl: `${env.SITE_ORIGIN}/updates/unsubscribe#token=${unsub.token}`,
    });
    mail = {
      subject: digest.subject,
      text: digest.text,
      html: digest.html,
      headers: listUnsubscribeHeaders(`${env.PUBLIC_API_URL}/alerts/unsubscribe?token=${unsub.token}`),
    };
    const frozen = await db
      .prepare(
        `UPDATE alert_deliveries SET payload = ?5, work_ids = ?6, preference_revision = ?4 WHERE ${OWNS_CLAIM} AND ${ACTIVE_REVISION}`,
      )
      .bind(sub.id, weekStart, lease, revision, await freezeMail(encryptionKey, mail, context), JSON.stringify(digest.shown))
      .run();
    if (frozen.meta.changes !== 1) {
      await db.prepare(CLAIM_RELEASE).bind(sub.id, weekStart, lease).run();
      return "released";
    }
  }

  const key = `alerts-${isoDate(weekStart)}-${sub.id}`;
  const sentAt = clock();
  const [budget, authorized] = await db.batch([
    mailBudgetReservation(db, sentAt, mailBudget(env, sentAt, "digest")),
    // changes() is the reservation's row count on this D1 transaction.
    db.prepare(
      "UPDATE alert_deliveries SET attempts = attempts + 1, last_attempt_at = ?5, first_attempt_at = COALESCE(first_attempt_at, ?5) " +
        `WHERE changes() > 0 AND ${OWNS_CLAIM} AND preference_revision = ?4 AND ${ACTIVE_REVISION}`,
    ).bind(sub.id, weekStart, lease, revision, sentAt),
  ]);
  if (!budget.meta.changes) {
    await db.prepare(CLAIM_RELEASE).bind(sub.id, weekStart, lease).run();
    return "ceiling";
  }
  if (authorized.meta.changes !== 1) return skip();
  try {
    const providerId = await sender.send({
      to: row.email,
      subject: mail.subject,
      text: mail.text,
      html: mail.html,
      headers: mail.headers,
      idempotencyKey: key,
    });
    const accepted = db.prepare(
      "UPDATE alert_deliveries SET state = 'sent', outcome = 'accepted', sent_at = ?4, provider_id = ?5, claim_expires_at = NULL, payload = NULL " +
        `WHERE ${OWNS_CLAIM}`,
    ).bind(sub.id, weekStart, lease, sentAt, typeof providerId === "string" ? providerId : null);
    if (typeof providerId === "string") {
      const mapping = await alertMailMapping(db, env, providerId, sub.id, sentAt, clock());
      await db.batch([accepted, ...mapping]);
    } else {
      await accepted.run();
    }
    return "sent";
  } catch (err) {
    // A provider refusal is "failed"; anything without a clear answer (network, timeout) is "uncertain". Both retry
    // with the same key inside 24 hours. Class only in the log: never the address, body or link.
    const outcome = err instanceof MailHttpError ? "failed" : "uncertain";
    console.error("alerts digest send failed", err instanceof Error ? err.name : "unknown", outcome);
    await db
      .prepare(`UPDATE alert_deliveries SET state = 'failed', outcome = ?4, claim_expires_at = NULL WHERE ${OWNS_CLAIM}`)
      .bind(sub.id, weekStart, lease, outcome)
      .run();
    return "failed";
  }
}

/**
 * One cron tick (every 15 minutes) when reader routes are open. Picks the latest ready week, then at most
 * three eligible active readers who confirmed before that week's processing start (Monday 13:00 UTC after the week).
 * `sender` is injectable for tests; production uses the configured mail sender.
 */
export async function runAlertSends(env: Env, now: number, sender?: EmailSender, clock = () => now): Promise<SendSummary> {
  const summary: SendSummary = { open: false, week: null, due: 0, sent: 0, skipped: 0, failed: 0, released: 0, ceilingReached: false, overdue: 0 };
  const db = env.ALERTS_DB;
  if (db === undefined || !alertsAreOpen(env)) return summary;
  summary.open = true;

  const week = await db
    .prepare("SELECT week_start FROM alert_weeks WHERE state = 'ready' ORDER BY week_start DESC LIMIT 1")
    .first<{ week_start: number }>();
  if (week === null) return summary;
  const weekStart = week.week_start;
  summary.week = isoDate(weekStart);
  const processingStart = weekStart + 7 * DAY_MS + 13 * HOUR_MS;
  // Sends begin Monday 14:00 UTC and stop before the next window opens (bounded replay).
  if (now < processingStart + HOUR_MS || now >= processingStart + 7 * DAY_MS + HOUR_MS) return summary;

  const pilot = env.ALERTS_OPEN === "pilot";
  const due = await db
    .prepare(
      "SELECT s.id AS id, s.preference_revision AS revision, s.email AS email FROM alert_subscribers s " +
        "LEFT JOIN alert_deliveries d ON d.subscriber_id = s.id AND d.week_start = ?1 " +
        "WHERE s.state = 'active' AND s.consented_at <= ?2 AND (d.subscriber_id IS NULL OR d.state = 'pending' " +
        "OR (d.state = 'failed' AND d.first_attempt_at > ?3 AND d.last_attempt_at <= ?4 AND d.attempts < ?5) " +
        "OR (d.state = 'claimed' AND d.claim_expires_at < ?6 AND (d.first_attempt_at IS NULL OR d.first_attempt_at > ?3))) " +
        "ORDER BY s.id LIMIT ?7",
    )
    .bind(weekStart, processingStart, now - RETRY_WINDOW_MS, now - RETRY_BACKOFF_MS, MAX_ATTEMPTS, now, pilot ? -1 : BATCH_SIZE)
    .all<{ id: string; revision: number; email: string }>();
  let batch = due.results;
  if (pilot) {
    // Filter the whole due cohort before taking the batch so excluded readers cannot block the queue.
    batch = [];
    for (const sub of due.results) {
      if (await isPilotReader(env, sub.email)) batch.push(sub);
      if (batch.length === BATCH_SIZE) break;
    }
  }
  summary.due = batch.length;

  const mailer = sender ?? chooseSender(env, "reserved");
  const encryptionKey = batch.length > 0 ? await retryKey(env) : null;
  for (const sub of batch) {
    let step: Step;
    try {
      step = await deliverOne(env, db, mailer, encryptionKey!, weekStart, sub, now, clock);
    } catch (err) {
      console.error("alerts delivery error", err instanceof Error ? err.name : "unknown");
      continue;
    }
    if (step === "sent") summary.sent += 1;
    else if (step === "skipped") summary.skipped += 1;
    else if (step === "failed") summary.failed += 1;
    else if (step === "released") summary.released += 1;
    else if (step === "ceiling") {
      summary.ceilingReached = true;
      break;
    }
  }

  const overdue = await db
    .prepare("SELECT COUNT(*) AS n FROM alert_deliveries WHERE week_start = ?1 AND state IN ('failed', 'claimed') AND first_attempt_at <= ?2")
    .bind(weekStart, now - RETRY_WINDOW_MS)
    .first<{ n: number }>();
  summary.overdue = overdue?.n ?? 0;
  return summary;
}
