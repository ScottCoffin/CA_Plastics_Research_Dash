import { ALERTS_CSRF_HEADER, ALERTS_SETTINGS_ORIGIN, handleAlerts, handleAlertsStatus } from "./alerts";
import { handleAlertsFeed } from "./alerts_feed";
import { handleAtom, handleNtfyRegister, purgeExpiredNtfy, runNtfyPublish } from "./alerts_channels";
import { runAlertsPurge } from "./alerts_purge";
import { runAlertSends } from "./alerts_send";
import { handleResendWebhook } from "./alerts_webhook";
import { type Ctx, handleMe, handleSignout, handleStart, handleVerify } from "./auth";
import { runCleanup } from "./cleanup";
import { handleCoauthors } from "./coauthors";
import { alertsAreOpen, type Env } from "./env";
import { handleExport } from "./export";
import { handleCreateInvitation, handleInvite } from "./invitations";
import { json } from "./http";
import { handleGetNotifications, handleSetNotifications, handleUnsubscribe, handleUnsubscribePage } from "./notifications";
import { handlePromoteLead, handleQueue, handleDecide, handleSuspend } from "./moderation";
import { type Fetch, liveFetch } from "./outbound";
import { runReminders } from "./reminders";
import {
  handleOrcidCallback,
  handleOrcidStart,
  handleProfileSave,
  handleSignupClaims,
  handleSignupEmail,
  handleSignupLookup,
} from "./signup";
import { handleReview, handleReviewQueue } from "./group_qa";
import { handleGroupBatch } from "./groups";
import { handleCaseAnswer, handleCaseAnswers, handleMySubmissions, handleSubmit } from "./submissions";

const ALLOWED_METHODS = "GET, POST, OPTIONS";

function corsHeaders(origin: string, credentials: boolean, settings: boolean): Record<string, string> {
  return {
    "Access-Control-Allow-Origin": origin,
    ...(credentials ? { "Access-Control-Allow-Credentials": "true" } : {}),
    "Access-Control-Allow-Methods": ALLOWED_METHODS,
    "Access-Control-Allow-Headers": settings ? `Content-Type, ${ALERTS_CSRF_HEADER}` : "Content-Type",
    "Access-Control-Max-Age": "600",
    Vary: "Origin",
  };
}

/**
 * JSON API. CORS: only ALLOWED_ORIGIN may call, with credentials. Any other Origin header is refused
 * with 403 before routing, so a foreign site cannot start sign-in or read /me.
 * `fetchImpl` carries the outbound calls to ORCID and OpenAlex (tests pass a fake; production uses fetch).
 */
export async function handle(
  request: Request,
  env: Env,
  requestNow?: number,
  fetchImpl: Fetch = liveFetch,
  executionCtx?: ExecutionContext,
  clock?: () => number,
): Promise<Response> {
  const url = new URL(request.url);
  const origin = request.headers.get("Origin");
  // The email confirmation form posts from the API itself. Other endpoints keep the site CORS policy.
  const verifyPost = url.pathname === "/auth/verify" && request.method === "POST";
  const alertsRoute = url.pathname.startsWith("/alerts/");
  const publicChannel = url.pathname === "/alerts/atom" || url.pathname === "/alerts/ntfy/register";
  const settings = url.pathname === "/alerts/settings" || url.pathname === "/alerts/settings/preview";
  const allowedOrigin = settings ? ALERTS_SETTINGS_ORIGIN : verifyPost ? new URL(env.PUBLIC_API_URL).origin : env.ALLOWED_ORIGIN;
  const originRequired = settings && (request.method === "POST" || request.method === "OPTIONS");
  if (!publicChannel && (originRequired || origin !== null) && origin !== allowedOrigin) return json({ ok: false, error: "origin_not_allowed" }, 403);
  const withCors = (res: Response): Response => {
    if (publicChannel) return res;
    if (origin !== null) for (const [k, v] of Object.entries(corsHeaders(origin, !alertsRoute || settings, settings))) res.headers.set(k, v);
    return res;
  };

  if (request.method === "OPTIONS" && publicChannel) {
    return new Response(null, { status: 204, headers: {
      "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Max-Age": "600",
    } });
  }
  if (request.method === "OPTIONS") return withCors(new Response(null, { status: 204 }));

  const readClock = clock ?? (requestNow === undefined ? Date.now : () => requestNow);
  const now = requestNow ?? readClock();
  const ctx: Ctx = { now, clock: readClock, fetch: fetchImpl };
  const methodNotAllowed = (): Response => withCors(json({ ok: false, error: "method_not_allowed" }, 405));
  try {
    if (alertsRoute) {
      if (url.pathname === "/alerts/atom") {
        return request.method === "GET" ? withCors(await handleAtom(request, env, now)) : methodNotAllowed();
      }
      if (url.pathname === "/alerts/ntfy/register") {
        return request.method === "POST" ? withCors(await handleNtfyRegister(request, env, now)) : methodNotAllowed();
      }
      if (url.pathname === "/alerts/status") {
        return request.method === "GET" ? withCors(handleAlertsStatus(env)) : methodNotAllowed();
      }
      if (env.ALERTS_DB === undefined) return withCors(json({ ok: false, error: "alerts_not_open" }, 503));
      // The weekly feed upload answers behind its own bearer secret whenever the database is bound, so the pipeline can be
      // tested before launch. It never depends on ALERTS_OPEN.
      if (url.pathname.startsWith("/alerts/feed/")) {
        return withCors(await handleAlertsFeed(request, url, env, env.ALERTS_DB, ctx.now));
      }
      if (url.pathname === "/alerts/webhook/resend") {
        return request.method === "POST"
          ? withCors(await handleResendWebhook(request, env, env.ALERTS_DB, now))
          : methodNotAllowed();
      }
      if (!alertsAreOpen(env)) return withCors(json({ ok: false, error: "alerts_not_open" }, 503));
      const res = await handleAlerts(request, url, env, env.ALERTS_DB, ctx, executionCtx);
      return withCors(res ?? json({ ok: false, error: "not_found" }, 404));
    }
    switch (url.pathname) {
      case "/auth/start":
        if (request.method !== "POST") return methodNotAllowed();
        return withCors(await handleStart(request, env, ctx));
      case "/auth/verify":
        if (request.method !== "GET" && request.method !== "POST") return json({ ok: false, error: "method_not_allowed" }, 405);
        return await handleVerify(url, request, env, ctx);
      case "/orcid/start":
        // Top-level navigation from the site; redirects to ORCID. No CORS.
        if (request.method !== "GET") return json({ ok: false, error: "method_not_allowed" }, 405);
        return handleOrcidStart(url, env, ctx);
      case "/orcid/callback":
        // Top-level redirect back from ORCID. No CORS.
        if (request.method !== "GET") return json({ ok: false, error: "method_not_allowed" }, 405);
        return handleOrcidCallback(url, request, env, ctx);
      case "/signup/profile":
        if (request.method === "GET") return withCors(await handleSignupLookup(request, env, ctx));
        if (request.method === "POST") return withCors(await handleProfileSave(request, env, ctx));
        return methodNotAllowed();
      case "/signup/claims":
        if (request.method !== "POST") return methodNotAllowed();
        return withCors(await handleSignupClaims(request, env, ctx));
      case "/signup/email":
        if (request.method !== "POST") return methodNotAllowed();
        return withCors(await handleSignupEmail(request, env, ctx));
      case "/me":
        if (request.method !== "GET") return methodNotAllowed();
        return withCors(await handleMe(request, env, ctx));
      case "/auth/signout":
        if (request.method !== "POST") return methodNotAllowed();
        return withCors(await handleSignout(request, env, ctx));
      case "/cases/answer":
        if (request.method !== "POST") return methodNotAllowed();
        return withCors(await handleCaseAnswer(request, env, ctx));
      case "/cases/answers":
        if (request.method !== "GET") return methodNotAllowed();
        return withCors(await handleCaseAnswers(request, env, ctx));
      case "/submissions":
        if (request.method !== "POST") return methodNotAllowed();
        return withCors(await handleSubmit(request, env, ctx));
      case "/submissions/mine":
        if (request.method !== "GET") return methodNotAllowed();
        return withCors(await handleMySubmissions(request, env, ctx));
      case "/groups/batch":
        if (request.method !== "GET") return methodNotAllowed();
        return withCors(await handleGroupBatch(request, env, ctx));
      case "/groups/reviews":
        if (request.method === "GET") return withCors(await handleReviewQueue(request, env, ctx));
        if (request.method === "POST") return withCors(await handleReview(request, env, ctx));
        return methodNotAllowed();
      case "/moderation/queue":
        if (request.method !== "GET") return methodNotAllowed();
        return withCors(await handleQueue(request, env, ctx));
      case "/moderation/decide":
        if (request.method !== "POST") return methodNotAllowed();
        return withCors(await handleDecide(request, env, ctx));
      case "/moderation/leads":
        if (request.method !== "POST") return methodNotAllowed();
        return withCors(await handlePromoteLead(request, env, ctx));
      case "/moderation/suspend":
        if (request.method !== "POST") return methodNotAllowed();
        return withCors(await handleSuspend(request, env, ctx));
      case "/me/notifications":
        if (request.method === "GET") return withCors(await handleGetNotifications(request, env, ctx));
        if (request.method === "POST") return withCors(await handleSetNotifications(request, env, ctx));
        return methodNotAllowed();
      case "/me/coauthors":
        if (request.method !== "GET") return methodNotAllowed();
        return withCors(await handleCoauthors(request, env, ctx));
      case "/invitations":
        if (request.method !== "POST") return methodNotAllowed();
        return withCors(await handleCreateInvitation(request, env, ctx));
      case "/invite":
        // Personal invitation link opened by the invitee (top-level GET). Records nothing. No CORS.
        if (request.method !== "GET") return json({ ok: false, error: "method_not_allowed" }, 405);
        return handleInvite(env);
      case "/unsubscribe":
        // Mail links and one-click POST from mail clients (no Origin, no CORS). The GET only shows a page.
        if (request.method === "GET") return handleUnsubscribePage(url, env);
        if (request.method === "POST") return handleUnsubscribe(url, env, ctx.now);
        return json({ ok: false, error: "method_not_allowed" }, 405);
      case "/export/approved":
        // Read-only feed for the PR job (bearer token, server-to-server). No CORS.
        if (request.method !== "GET") return json({ ok: false, error: "method_not_allowed" }, 405);
        return handleExport(request, env, ctx);
      default:
        return withCors(json({ ok: false, error: "not_found" }, 404));
    }
  } catch (err) {
    // Log the error class only; never echo secrets, emails or tokens.
    console.error("request failed", err instanceof Error ? err.name : "unknown");
    return withCors(json({ ok: false, error: "internal" }, 500));
  }
}

export default {
  fetch(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    return handle(request, env, undefined, undefined, ctx);
  },
  /**
   * The every-15-minutes cron: one batch of weekly research-update sends while reader routes are open. Counts only in the log.
   * Cron "17 3 * * *": expired sign-up state and stale pending sign-ups (cleanup), then the fortnightly reminder pass.
   * Logs counts only.
   */
  async scheduled(controller: ScheduledController, env: Env): Promise<void> {
    if (controller.cron === "41 * * * MON,TUE") {
      console.log("ntfy publish", JSON.stringify(await runNtfyPublish(env, Date.now())));
      return;
    }
    if (controller.cron === "*/15 * * * *") {
      console.log("alerts sends", JSON.stringify(await runAlertSends(env, Date.now(), undefined, Date.now)));
      return;
    }
    const counts = await runCleanup(env.DB, Date.now());
    console.log("cleanup", JSON.stringify(counts));
    // Privacy purge runs whenever the alerts database is bound, even while ALERTS_OPEN is "false".
    if (env.ALERTS_DB) {
      try {
        console.log("alerts purge", JSON.stringify(await runAlertsPurge(env.ALERTS_DB, Date.now())));
        await purgeExpiredNtfy(env.ALERTS_DB, Date.now());
      } catch (err) {
        console.error("alerts purge error", err instanceof Error ? err.name : "unknown");
      }
    }
    const reminders = await runReminders(env, Date.now(), liveFetch, Date.now);
    console.log("reminders", JSON.stringify(reminders));
  },
} satisfies ExportedHandler<Env>;
