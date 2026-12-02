import type { Env } from "./env";

const DAY_MS = 86_400_000;
const PROVIDER_DAILY_LIMIT = 100;
const PROVIDER_MONTHLY_LIMIT = 3000;

type Counter = [kind: string, period: number, ceiling: number];
type MailClass = "signin" | "transactional" | "background" | "digest" | "signup" | "recovery";

export function nonnegativeInteger(value: string | undefined, fallback: number): number {
  const trimmed = value?.trim() ?? "";
  const parsed = Number(trimmed);
  return /^\d+$/.test(trimmed) && Number.isSafeInteger(parsed) ? parsed : fallback;
}

export function mailBudget(env: Env, now: number, kind: MailClass): string {
  const date = new Date(now);
  const day = Math.floor(now / DAY_MS);
  const month = date.getUTCFullYear() * 12 + date.getUTCMonth();
  const background = kind === "background" || kind === "digest";
  const signInDay = nonnegativeInteger(env.MAIL_SIGNIN_DAILY_RESERVE, 5);
  const signInMonth = nonnegativeInteger(env.MAIL_SIGNIN_MONTHLY_RESERVE, 150);
  const dayReserve = background ? Math.max(signInDay, nonnegativeInteger(env.MAIL_TRANSACTIONAL_DAILY_RESERVE, 20)) : signInDay;
  const monthReserve = background ? Math.max(signInMonth, nonnegativeInteger(env.MAIL_TRANSACTIONAL_MONTHLY_RESERVE, 600)) : signInMonth;
  const counters: Counter[] = [
    ["provider_day", day, PROVIDER_DAILY_LIMIT - (kind === "signin" ? 0 : dayReserve)],
    ["provider_month", month, PROVIDER_MONTHLY_LIMIT - (kind === "signin" ? 0 : monthReserve)],
  ];
  if (kind === "digest") {
    counters.push(
      ["send_day", day, nonnegativeInteger(env.ALERTS_SEND_DAILY_CEILING, 80)],
      ["send_month", month, nonnegativeInteger(env.ALERTS_SEND_MONTHLY_CEILING, 2400)],
    );
  }
  if (kind === "signup" || kind === "recovery") {
    const reserve = kind === "signup" ? nonnegativeInteger(env.ALERTS_INTAKE_RESERVE, 10) : 0;
    counters.push(["mail_day", day, nonnegativeInteger(env.ALERTS_MAIL_DAILY_CEILING, 20) - reserve]);
  }
  return JSON.stringify(counters);
}

/** Predicate shared by enrollment and reservation, with the same limits bound inside one D1 batch. */
export function mailBudgetAvailable(limitsParam: string): string {
  return `NOT EXISTS (
    SELECT 1 FROM json_each(${limitsParam}) AS lim LEFT JOIN alert_quota AS q
      ON q.kind = json_extract(lim.value, '$[0]') AND q.period = json_extract(lim.value, '$[1]')
    WHERE COALESCE(q.used, 0) >= json_extract(lim.value, '$[2]')
  )`;
}

/** One write reserves all applicable counters together, or none. Every attempt is charged. */
export function mailBudgetReservation(
  db: D1Database, now: number, limits: string, claim?: { tokenHash: string; id: string },
): D1PreparedStatement {
  return db.prepare(
    "INSERT INTO alert_quota (kind, period, used, updated_at) " +
      "SELECT json_extract(value, '$[0]'), json_extract(value, '$[1]'), 1, ?2 FROM json_each(?1) " +
      `WHERE ${mailBudgetAvailable("?1")} AND (?3 IS NULL OR EXISTS (SELECT 1 FROM alert_tokens WHERE token_hash = ?3 AND mail_claim = ?4)) ` +
      "ON CONFLICT (kind, period) DO UPDATE SET used = used + 1, updated_at = excluded.updated_at",
  ).bind(limits, now, claim?.tokenHash ?? null, claim?.id ?? null);
}

export class MailBudgetError extends Error {
  constructor() {
    super("provider mail budget unavailable");
    this.name = "MailBudgetError";
  }
}
