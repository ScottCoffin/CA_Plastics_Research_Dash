const SITEVERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify";

/**
 * Cloudflare Turnstile server-side check. Fails closed: a missing secret, a network error or any
 * non-success answer returns false.
 */
export async function verifyTurnstile(
  secret: string | undefined,
  token: string,
  remoteIp: string | null,
  expectations?: { hostnames?: string[]; action?: string },
): Promise<boolean> {
  if (!secret || !token) return false;
  const form = new FormData();
  form.set("secret", secret);
  form.set("response", token);
  if (remoteIp) form.set("remoteip", remoteIp);
  try {
    const response = await fetch(SITEVERIFY, { method: "POST", body: form });
    if (!response.ok) return false;
    const data = (await response.json()) as { success?: unknown; hostname?: unknown; action?: unknown };
    const hostnames = expectations?.hostnames;
    const action = expectations?.action;
    return data.success === true
      && (hostnames === undefined || (typeof data.hostname === "string" && hostnames.includes(data.hostname)))
      && (action === undefined || data.action === action);
  } catch {
    return false;
  }
}
