// Worker API constants shared by the sign-up pages (ambassador_signup.js) and the research-updates pages (updates.js).
// Kept in a module of its own so a page that only needs these three values does not pull in the ambassador modules.

/** The one API base. Every Worker call goes through apiUrl() and api() below. */
export const API_BASE = "https://api.plastiverse.live";
/** Turnstile site key (public). While it is PENDING-OWNER no Turnstile script loads and email is disabled. */
export const TURNSTILE_SITE_KEY = "0x4AAAAAAGSpAKBkj-_OosMX";
export const TURNSTILE_SCRIPT = "https://challenges.cloudflare.com/turnstile/v0/api.js";
