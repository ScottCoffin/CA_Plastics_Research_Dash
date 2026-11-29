import { SELF, env } from "cloudflare:test";
import { describe, expect, it } from "vitest";
import { api, latestToken, me, previewVerify, signIn, startSignIn, verify } from "./helpers";

const WORKSPACE = "https://plastiverse.live/ambassadors";

describe("/auth/verify (single-use, expiring links)", () => {
  it("previews the link on repeated GETs without using it or creating a session, then redeems by POST", async () => {
    await startSignIn("once@niva.no", "norway");
    const token = await latestToken();
    for (let i = 0; i < 2; i++) {
      const page = await previewVerify(token);
      expect(page.status).toBe(200);
      expect(page.headers.get("Content-Type")).toBe("text/html; charset=utf-8");
      expect(page.headers.get("Cache-Control")).toBe("no-store");
      expect(page.headers.get("Referrer-Policy")).toBe("no-referrer");
      expect(page.headers.get("Content-Security-Policy")).toContain("frame-ancestors 'none'");
      expect(page.headers.get("Set-Cookie")).toBeNull();
      const html = await page.text();
      expect(html).toContain('<form method="post" action="/auth/verify">');
      expect(html).toContain(`name="token" value="${token}"`);
      expect(html).toContain('<button type="submit">Continue to Plastiverse</button>');
      expect(html).not.toContain("<script");
    }
    expect(await env.DB.prepare("SELECT used_at, email FROM magic_links").first()).toEqual({
      used_at: null, email: "once@niva.no",
    });
    expect(await env.DB.prepare("SELECT id_hash FROM sessions").first()).toBeNull();
    expect(await env.DB.prepare("SELECT action FROM audit_log WHERE action = 'auth.verify'").first()).toBeNull();
    const res = await verify(token, env.PUBLIC_API_URL);
    expect(res.status).toBe(302);
    expect(res.headers.get("Location")).toBe(WORKSPACE);
    expect(res.headers.get("Set-Cookie")).toContain("__Host-plastiverse_session=");
    expect(await env.DB.prepare("SELECT used_at, email FROM magic_links").first()).toEqual({
      used_at: expect.any(Number), email: null,
    });
    expect(await env.DB.prepare("SELECT action FROM audit_log WHERE action = 'auth.verify'").first()).not.toBeNull();
  });

  it("refuses a second use of the same link", async () => {
    await startSignIn("single@niva.no", "norway");
    const token = await latestToken();
    const first = await verify(token);
    expect(first.headers.get("Set-Cookie")).not.toBeNull();
    const second = await verify(token);
    expect(second.status).toBe(302);
    expect(second.headers.get("Location")).toBe(`${WORKSPACE}?signin=failed`);
    expect(second.headers.get("Set-Cookie")).toBeNull();
    expect((await previewVerify(token)).headers.get("Location")).toBe(`${WORKSPACE}?signin=failed`);
  });

  it("refuses an expired link on GET and POST", async () => {
    await startSignIn("late@niva.no", "norway");
    const token = await latestToken();
    await env.DB.prepare("UPDATE magic_links SET expires_at = 0").run();
    for (const res of [await previewVerify(token), await verify(token)]) {
      expect(res.status).toBe(302);
      expect(res.headers.get("Location")).toBe(`${WORKSPACE}?signin=failed`);
      expect(res.headers.get("Set-Cookie")).toBeNull();
    }
  });

  it("refuses an unknown or malformed token without leaking which", async () => {
    const res = await previewVerify("x".repeat(43));
    expect(res.headers.get("Location")).toBe(`${WORKSPACE}?signin=failed`);
    const malformed = await previewVerify("short");
    expect(malformed.headers.get("Location")).toBe(`${WORKSPACE}?signin=failed`);
  });

  it.each(["https://evil.example", "https://plastiverse.live", "null"])("rejects a form POST with Origin %s before claiming", async (origin) => {
    await startSignIn("origin@niva.no");
    const token = await latestToken();
    const res = await verify(token, origin);
    expect(res.status).toBe(403);
    expect(res.headers.get("Set-Cookie")).toBeNull();
    expect((await previewVerify(token)).status).toBe(200);
  });

  it("takes the POST token from the form, never the query string", async () => {
    await startSignIn("query@niva.no");
    const token = await latestToken();
    const res = await SELF.fetch(`${env.PUBLIC_API_URL}/auth/verify?token=${token}`, {
      method: "POST", body: new URLSearchParams(), redirect: "manual",
    });
    expect(res.headers.get("Location")).toBe(`${WORKSPACE}?signin=failed`);
    expect((await previewVerify(token)).status).toBe(200);
  });

  it("creates one ambassador per address, even across sign-ins", async () => {
    await signIn("repeat@niva.no", "norway");
    await signIn("repeat@niva.no", "norway");
    const row = await env.DB.prepare("SELECT COUNT(*) AS n FROM ambassadors").first<{ n: number }>();
    expect(row?.n).toBe(1);
  });
});

describe("session cookie", () => {
  it("has HttpOnly, Secure, SameSite=Lax, Path=/, a 30-day Max-Age and the __Host- prefix", async () => {
    await startSignIn("flags@niva.no", "norway");
    const res = await verify(await latestToken());
    const cookie = res.headers.get("Set-Cookie") ?? "";
    expect(cookie).toMatch(/^__Host-plastiverse_session=[A-Za-z0-9_-]{43}\.[A-Za-z0-9_-]{43};/);
    expect(cookie).toContain("Path=/");
    expect(cookie).toContain("Max-Age=2592000");
    expect(cookie).toContain("HttpOnly");
    expect(cookie).toContain("Secure");
    expect(cookie).toContain("SameSite=Lax");
    expect(cookie).not.toContain("Domain=");
  });

  it("is accepted by /me, which returns a masked email only", async () => {
    const cookie = await signIn("profile@niva.no", "norway");
    const res = await me(cookie);
    expect(res.status).toBe(200);
    const text = await res.text();
    expect(text).toContain('"email_masked":"p***@niva.no"');
    expect(text).not.toContain("profile@niva.no");
    expect(JSON.parse(text).ambassador.needs_profile).toBe(true);
  });

  it("rejects a tampered signature", async () => {
    const cookie = await signIn("tamper@niva.no", "norway");
    const [id, sig] = cookie.split("=")[1].split(".");
    // Change the first signature character: the last base64url character of a 32-byte MAC carries 2 unused bits, so
    // swapping A and B there can decode to the same bytes and the test would pass a valid signature by chance.
    const first = sig[0] === "A" ? "Q" : "A";
    const forged = `__Host-plastiverse_session=${id}.${first}${sig.slice(1)}`;
    expect((await me(forged)).status).toBe(401);
  });

  it("rejects a cookie with a different session id under the old signature", async () => {
    const cookie = await signIn("swap@niva.no", "norway");
    const [, sig] = cookie.split("=")[1].split(".");
    const forged = `__Host-plastiverse_session=${"A".repeat(43)}.${sig}`;
    expect((await me(forged)).status).toBe(401);
  });

  it("rejects a cookie signed with another key", async () => {
    const { signSessionId } = await import("../src/crypto");
    const foreign = await signSessionId("some-other-key", "A".repeat(43));
    expect((await me(`__Host-plastiverse_session=${foreign}`)).status).toBe(401);
  });

  it("stops working when the server-side session expires", async () => {
    const cookie = await signIn("expiry@niva.no", "norway");
    await env.DB.prepare("UPDATE sessions SET expires_at = 0").run();
    expect((await me(cookie)).status).toBe(401);
  });

  it("stores only hashes of session ids", async () => {
    const cookie = await signIn("hashes@niva.no", "norway");
    const sessionId = cookie.split("=")[1].split(".")[0];
    const row = await env.DB.prepare("SELECT COUNT(*) AS n FROM sessions WHERE id_hash = ?1")
      .bind(sessionId)
      .first<{ n: number }>();
    expect(row?.n).toBe(0);
  });
});

describe("POST /auth/signout", () => {
  it("deletes the session and clears the cookie", async () => {
    const cookie = await signIn("leave@niva.no", "norway");
    expect((await me(cookie)).status).toBe(200);
    const out = await api(`/auth/signout`, { method: "POST", headers: { Cookie: cookie } });
    expect(out.status).toBe(200);
    expect(out.headers.get("Set-Cookie")).toContain("Max-Age=0");
    expect((await me(cookie)).status).toBe(401);
  });

  it("is idempotent without a session", async () => {
    const out = await api(`/auth/signout`, { method: "POST" });
    expect(out.status).toBe(200);
  });
});

describe("GET /me without a session", () => {
  it("returns 401", async () => {
    const res = await me();
    expect(res.status).toBe(401);
  });
});
