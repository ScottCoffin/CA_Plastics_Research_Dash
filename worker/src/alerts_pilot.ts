import type { Env } from "./env";

/** Pilot membership uses a separate key and the same normalized address as the enrolment lookup. */
export async function isPilotReader(env: Env, email: string): Promise<boolean> {
  if (!env.ALERTS_PILOT_KEY || !env.ALERTS_PILOT_ALLOWLIST) return false;
  const encoder = new TextEncoder();
  const key = await crypto.subtle.importKey(
    "raw", encoder.encode(env.ALERTS_PILOT_KEY), { name: "HMAC", hash: "SHA-256" }, false, ["sign"],
  );
  const digest = new Uint8Array(await crypto.subtle.sign("HMAC", key, encoder.encode(email)));
  const hash = Array.from(digest, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return env.ALERTS_PILOT_ALLOWLIST.split(",").some((entry) => entry.trim() === hash);
}
