import type { Env } from "./env";
import { requireSecret } from "./env";
import { mailBudget, MailBudgetError, mailBudgetReservation } from "./mail_budget";

export interface OutgoingMail {
  to: string;
  subject: string;
  text: string;
  /** Optional minimal HTML body (no tracking pixels, no external images). */
  html?: string;
  /** Optional extra headers, e.g. RFC 8058 List-Unsubscribe on non-essential mail. */
  headers?: Record<string, string>;
  /** Provider idempotency key: a repeat within the provider window never sends twice. */
  idempotencyKey?: string;
}

/** A provider answer with a non-success status (as opposed to a network failure, whose outcome is uncertain). */
export class MailHttpError extends Error {
  constructor(readonly status: number) {
    super(`resend responded ${status}`);
    this.name = "MailHttpError";
  }
}

export interface EmailSender {
  /** Resolves with the provider message ID when it gives one. */
  send(mail: OutgoingMail): Promise<string | void>;
}

/** Production sender: Resend HTTP API (free tier, plastiverse.live sender with SPF/DKIM). */
export class ResendSender implements EmailSender {
  constructor(
    private readonly apiKey: string,
    private readonly from: string,
    private readonly fetchImpl: typeof fetch = (...args) => fetch(...args),
  ) {}

  async send(mail: OutgoingMail): Promise<string | void> {
    const response = await this.fetchImpl("https://api.resend.com/emails", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${this.apiKey}`,
        "Content-Type": "application/json",
        ...(mail.idempotencyKey !== undefined ? { "Idempotency-Key": mail.idempotencyKey } : {}),
      },
      body: JSON.stringify({
        from: this.from,
        to: [mail.to],
        subject: mail.subject,
        text: mail.text,
        ...(mail.html !== undefined ? { html: mail.html } : {}),
        ...(mail.headers !== undefined ? { headers: mail.headers } : {}),
      }),
    });
    if (!response.ok) throw new MailHttpError(response.status);
    try {
      const body = (await response.json()) as { id?: unknown };
      if (typeof body.id === "string") return body.id;
    } catch {
      // The provider accepted the message; a missing ID body is not a failure.
    }
  }
}

/** Local dev and tests: stores the message in D1 table `outbox`. Never used in production. */
export class OutboxSender implements EmailSender {
  constructor(private readonly db: D1Database) {}

  async send(mail: OutgoingMail): Promise<void> {
    await this.db
      .prepare("INSERT INTO outbox (created_at, to_address, subject, body, headers) VALUES (?1, ?2, ?3, ?4, ?5)")
      .bind(Date.now(), mail.to, mail.subject, mail.text, mail.headers ? JSON.stringify(mail.headers) : null)
      .run();
  }
}

export function chooseSender(env: Env, kind: "signin" | "transactional" | "background" | "reserved" = "transactional", clock = Date.now): EmailSender {
  if (env.MAIL_MODE === "outbox") return new OutboxSender(env.DB);
  const resend = new ResendSender(requireSecret(env.RESEND_API_KEY, "RESEND_API_KEY"), env.MAIL_FROM);
  // Alerts reserve the shared and class budgets together in their own D1 write.
  if (kind === "reserved") return resend;
  return {
    async send(mail) {
      const db = env.ALERTS_DB;
      const now = clock();
      if (!db || !(await mailBudgetReservation(db, now, mailBudget(env, now, kind)).run()).meta.changes) {
        throw new MailBudgetError();
      }
      return resend.send(mail);
    },
  };
}
