/** Shared branded, email-safe templates for every HTML email the Worker sends. */

export interface MailLinks {
  /** Notification settings in the workspace (signed in). */
  settingsUrl: string;
  /** One-click unsubscribe from reminders (GET shows a confirmation page, POST turns reminders off). */
  unsubscribeUrl: string;
  /** Link texts for mail that is not about reminders (defaults keep the ambassador wording). */
  settingsLabel?: string;
  unsubscribeLabel?: string;
}

export interface RenderedMail {
  subject: string;
  text: string;
  html: string;
}

const REGION_NAMES: Record<string, string> = { california: "California", norway: "Norway", belgium: "Belgium" };
export const BRAND_LOGO_URL = "https://plastiverse.live/assets/apple-touch-icon.png";

/** Display name of a region slug (falls back to the slug). */
export function regionName(region: string): string {
  return REGION_NAMES[region] ?? region;
}

export function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/** Confirmation page for the one-time links in sign-in and sign-up emails. */
export function verifyLinkHtml(token: string): string {
  // A no-referrer document policy makes browsers send Origin: null on form POSTs.
  // Use the API origin alone for the form, and suppress the logo's referrer entirely.
  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="referrer" content="strict-origin">
  <title>Continue to Plastiverse</title>
  <style>
    body { margin: 0; padding: 24px; background: #FFF8DF; color: #17263D; font: 16px/1.5 system-ui, sans-serif; }
    main { max-width: 480px; margin: 8vh auto 0; background: #FFFFFF; }
    header { display: flex; align-items: center; gap: 12px; padding: 16px 24px; background: #17263D; color: #FFFFFF; }
    form { padding: 24px; }
    button { padding: 12px 20px; border: 0; border-radius: 6px; background: #C53E39; color: #FFFFFF; font: inherit; font-weight: 700; cursor: pointer; }
    button:focus-visible { outline: 2px solid #17263D; outline-offset: 3px; }
  </style>
</head>
<body>
  <main>
    <header><img src="${BRAND_LOGO_URL}" referrerpolicy="no-referrer" width="48" height="48" alt=""><strong>Plastiverse Live</strong></header>
    <form method="post" action="/auth/verify">
      <input type="hidden" name="token" value="${escapeHtml(token)}">
      <button type="submit">Continue to Plastiverse</button>
    </form>
  </main>
</body>
</html>`;
}

/** RFC 8058 one-click unsubscribe headers. Only for non-essential mail (never the sign-in link). */
export function listUnsubscribeHeaders(unsubscribeUrl: string): Record<string, string> {
  return {
    "List-Unsubscribe": `<${unsubscribeUrl}>`,
    "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
  };
}

/** Plain-text footer lines shared by every non-essential mail. */
function footer(links: MailLinks): string {
  return (
    `Notification settings: ${links.settingsUrl}\n` +
    `Unsubscribe from reminders (one click): ${links.unsubscribeUrl}`
  );
}

export interface BrandedHtmlOptions {
  preheader: string;
  heading: string;
  bodyHtml: string;
  button?: { label: string; href: string };
  nextSteps?: string;
  links?: MailLinks;
  fullWidth?: boolean;
}

/** Shared table-based shell. Callers must escape any dynamic text included in bodyHtml. */
export function brandedHtml({ preheader, heading, bodyHtml, button, nextSteps, links, fullWidth }: BrandedHtmlOptions): string {
  const outerPadding = fullWidth ? "16px 0" : "28px 12px";
  const tableStyle = fullWidth ? "width:100%;table-layout:fixed" : "max-width:600px";
  const headerPadding = fullWidth ? "18px 16px" : "18px 24px";
  const bodyStyle = fullWidth ? "padding:24px 16px;overflow-wrap:anywhere;word-break:break-word" : "padding:28px";
  const footerPadding = fullWidth ? "20px 16px 24px" : "20px 28px 24px";
  const safeButton = button
    ? `<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:24px 0 8px"><tr><td bgcolor="#C53E39" style="border-radius:6px"><a href="${escapeHtml(button.href)}" style="display:inline-block;padding:13px 20px;color:#FFFFFF;background-color:#C53E39;border-radius:6px;font-family:'Helvetica Neue',Arial,sans-serif;font-size:16px;font-weight:bold;text-decoration:none">${escapeHtml(button.label)}</a></td></tr></table>`
    : "";
  const safeNextSteps = nextSteps
    ? `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:24px 0 0;background-color:#C5EADF;border-radius:6px"><tr><td style="padding:16px 18px;color:#17263D;font-family:'Helvetica Neue',Arial,sans-serif;font-size:15px;line-height:1.5"><strong style="font-size:16px">What's next</strong><br>${escapeHtml(nextSteps)}</td></tr></table>`
    : "";
  const safeFooter = links
    ? `<tr><td style="padding:${footerPadding};color:#436487;font-family:'Helvetica Neue',Arial,sans-serif;font-size:13px;line-height:1.6"><a href="${escapeHtml(links.settingsUrl)}" style="color:#436487;text-decoration:underline">${escapeHtml(links.settingsLabel ?? "Notification settings")}</a><br><a href="${escapeHtml(links.unsubscribeUrl)}" style="color:#436487;text-decoration:underline">${escapeHtml(links.unsubscribeLabel ?? "Unsubscribe from reminders")}</a></td></tr>`
    : "";
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${escapeHtml(heading)}</title></head><body style="margin:0;padding:0;background-color:#FFF8DF;color:#17263D;font-family:'Helvetica Neue',Arial,sans-serif"><span style="display:none;mso-hide:all;font-size:1px;line-height:1px;max-height:0;max-width:0;overflow:hidden;opacity:0;color:transparent">${escapeHtml(preheader)}</span><table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#FFF8DF"><tr><td align="center" style="padding:${outerPadding}"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="${tableStyle}"><tr><td bgcolor="#17263D" style="padding:${headerPadding};background-color:#17263D;color:#FFFFFF"><table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr><td valign="middle" style="padding-right:12px"><img src="https://plastiverse.live/assets/apple-touch-icon.png" width="48" height="48" alt="Plastiverse Live" style="display:block;width:48px;height:48px;border:0"></td><td valign="middle" style="color:#FFFFFF;font-family:'Helvetica Neue',Arial,sans-serif;font-size:20px;font-weight:bold">Plastiverse Live</td></tr></table></td></tr><tr><td style="${bodyStyle};background-color:#FFFFFF;color:#17263D"><h1 style="margin:0 0 20px;color:#17263D;font-family:'Helvetica Neue',Arial,sans-serif;font-size:25px;line-height:1.25">${escapeHtml(heading)}</h1>${bodyHtml}${safeButton}${safeNextSteps}</td></tr>${safeFooter}</table></td></tr></table></body></html>`;
}

/** Escaped paragraphs from unchanged plain text; URLs remain clickable and use the same destination. */
export function toHtml(bodyText: string, options: Omit<BrandedHtmlOptions, "bodyHtml">): string {
  const paragraphs = bodyText.split("\n\n").filter(Boolean).map((paragraph) => {
    const linked = paragraph.split(/(https?:\/\/[^\s]+)/g).map((part) =>
      /^https?:\/\//.test(part)
        ? `<a href="${escapeHtml(part)}" style="color:#436487;text-decoration:underline">${escapeHtml(part)}</a>`
        : escapeHtml(part),
    ).join("");
    return `<p style="margin:0 0 16px;color:#17263D;font-family:'Helvetica Neue',Arial,sans-serif;font-size:16px;line-height:1.6">${linked.replace(/\n/g, "<br>")}</p>`;
  });
  return brandedHtml({ ...options, bodyHtml: paragraphs.join("") });
}

function render(
  subject: string,
  bodyText: string,
  links: MailLinks,
  htmlOptions: Omit<BrandedHtmlOptions, "bodyHtml" | "links">,
): RenderedMail {
  const text = `${bodyText}\n\n${footer(links)}\n`;
  return { subject, text, html: toHtml(bodyText, { ...htmlOptions, links }) };
}

function plural(count: number, word: string): string {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

/** 1. Welcome and thanks, sent once when an ambassador first joins. */
export function welcomeMail(input: { regionName: string; workspaceUrl: string; links: MailLinks }): RenderedMail {
  const body =
    `Thank you for joining the Plastiverse ambassador programme for ${input.regionName}.\n\n` +
    "What happens next: open the workspace to see the review tasks for your region. Each task takes a few minutes. " +
    "An answer counts once a second ambassador gives the same answer.\n\n" +
    `Workspace: ${input.workspaceUrl}\n\n` +
    "Bring colleagues: the workspace lists your co-authors. Each invitation opens in your own email program, " +
    "and the Atlas never stores their addresses.";
  return render("Welcome to the Plastiverse ambassador workspace", body, input.links, {
    preheader: body.split("\n")[0],
    heading: "Welcome to the workspace",
    // No separate "What's next" block: the body's own "What happens next" paragraph says it.
    button: { label: "Open your workspace", href: input.workspaceUrl },
  });
}

/** 3. Fortnightly reminder: only when tasks are open and reminders are on. */
export function reminderMail(input: {
  regionName: string;
  open: number;
  minutes: number;
  confirmed: number;
  total: number;
  nextUrl: string;
  links: MailLinks;
}): RenderedMail {
  const subject = `${plural(input.open, "open task")} in ${input.regionName}`;
  const body =
    `You have ${plural(input.open, "open task")} in the ${input.regionName} workspace, about ${plural(input.minutes, "minute")} in total.\n\n` +
    `Region progress: ${input.confirmed} of ${input.total} ${input.regionName} cases have a confirmed answer.\n\n` +
    `Next task: ${input.nextUrl}\n\n` +
    "You get one reminder every two weeks while tasks are open. After three reminders without an answer, " +
    "reminders pause until you sign in again.";
  return render(subject, body, input.links, {
    preheader: body.split("\n")[0],
    heading: `Your ${input.regionName} tasks are ready`,
    button: { label: "Open your next task", href: input.nextUrl },
    nextSteps: `Review the open tasks in your ${input.regionName} workspace when you have a few minutes.`,
  });
}

/** HTML companion for essential one-time sign-in and confirmation emails. */
export function transactionalMailHtml(input: {
  text: string;
  heading: string;
  preheader: string;
  buttonLabel: string;
  mainUrl: string;
}): string {
  return toHtml(input.text, {
    heading: input.heading,
    preheader: input.preheader,
    button: { label: input.buttonLabel, href: input.mainUrl },
  });
}

/**
 * Invitation text for the ambassador's own email program (mailto, no recipient). The Atlas sends nothing and stores
 * no address: the ambassador adds the co-author's address.
 */
export function invitationText(inviteUrl: string): { subject: string; body: string } {
  return {
    subject: "Join me in the Plastiverse ambassador programme",
    body:
      "I am an ambassador for the Plastiverse Atlas of plastics research. Your research is in its corpus, " +
      "and I think you would be a good ambassador too. Joining takes a few minutes with your institutional email:\n\n" +
      `${inviteUrl}\n\n` +
      "The link is a personal invitation from me.",
  };
}

/** mailto: href with subject and body, no recipient. */
export function mailtoHref(subject: string, body: string): string {
  return `mailto:?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
}
