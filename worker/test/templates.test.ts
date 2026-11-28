import { describe, expect, it } from "vitest";
import { reminderMail, transactionalMailHtml, welcomeMail } from "../src/templates";

const links = {
  settingsUrl: "https://plastiverse.live/ambassadors#notifications",
  unsubscribeUrl: "https://api.plastiverse.live/unsubscribe?t=token&next=1",
};

function expectBranded(html: string, mainUrl: string, hasPreferenceLinks: boolean): void {
  expect(html).toContain('src="https://plastiverse.live/assets/apple-touch-icon.png"');
  const images = html.match(/<img\b[^>]*>/gi) ?? [];
  expect(images).toHaveLength(1);
  expect(images[0]).toContain('src="https://plastiverse.live/assets/apple-touch-icon.png"');
  expect(html).not.toMatch(/<style\b|<script\b|<link\b/i);
  expect(html).toContain("role=\"presentation\"");
  expect(html).toContain("max-width:600px");
  expect(html).toContain(`href="${mainUrl.replace(/&/g, "&amp;")}"`);
  if (hasPreferenceLinks) {
    expect(html).toContain('href="https://plastiverse.live/ambassadors#notifications"');
    expect(html).toContain('href="https://api.plastiverse.live/unsubscribe?t=token&amp;next=1"');
  }
}

describe("branded ambassador email templates", () => {
  it("brands welcome and reminder while preserving their exact plain-text alternatives", () => {
    const malicious = "<script>alert('x')</script> & Norway";
    const workspaceUrl = "https://plastiverse.live/ambassadors";
    const welcome = welcomeMail({ regionName: malicious, workspaceUrl, links });
    const welcomeBody =
      `Thank you for joining the Plastiverse ambassador programme for ${malicious}.\n\n` +
      "What happens next: open the workspace to see the review tasks for your region. Each task takes a few minutes. " +
      "An answer counts once a second ambassador gives the same answer.\n\n" +
      `Workspace: ${workspaceUrl}\n\n` +
      "Bring colleagues: the workspace lists your co-authors. Each invitation opens in your own email program, " +
      "and the Atlas never stores their addresses.";
    expect(welcome.text).toBe(
      `${welcomeBody}\n\nNotification settings: ${links.settingsUrl}\nUnsubscribe from reminders (one click): ${links.unsubscribeUrl}\n`,
    );
    expect(welcome.html).toContain("&lt;script&gt;alert(&#39;x&#39;)&lt;/script&gt; &amp; Norway");
    expect(welcome.html).not.toContain("<script>alert");
    expectBranded(welcome.html, workspaceUrl, true);
    expect(welcome.html).toContain("What happens next");
    expect(welcome.html).not.toContain("What's next"); // the body already says it; no repeated block

    const nextUrl = "https://plastiverse.live/ambassadors?region=norway&case=1";
    const reminder = reminderMail({
      regionName: "Norway",
      open: 1,
      minutes: 4,
      confirmed: 2,
      total: 3,
      nextUrl: "https://plastiverse.live/ambassadors?region=norway&case=1",
      links,
    });
    const reminderBody =
      "You have 1 open task in the Norway workspace, about 4 minutes in total.\n\n" +
      "Region progress: 2 of 3 Norway cases have a confirmed answer.\n\n" +
      "Next task: https://plastiverse.live/ambassadors?region=norway&case=1\n\n" +
      "You get one reminder every two weeks while tasks are open. After three reminders without an answer, " +
      "reminders pause until you sign in again.";
    expect(reminder.text).toBe(
      `${reminderBody}\n\nNotification settings: ${links.settingsUrl}\nUnsubscribe from reminders (one click): ${links.unsubscribeUrl}\n`,
    );
    expectBranded(reminder.html, nextUrl, true);
    expect(reminder.html).toContain("What's next");
  });

  it("brands essential sign-in and confirmation mail with escaped content and their main link", () => {
    const signInUrl = "https://api.plastiverse.live/auth/verify?token=abc&x=1";
    const signInText = `Sign in to the Plastiverse ambassador workspace (valid 30 minutes, one use):\n\n${signInUrl}\n\nIf you did not ask for this, ignore this message.`;
    const signInHtml = transactionalMailHtml({
      text: signInText,
      heading: "Sign in <now>",
      preheader: "Sign in to the Plastiverse ambassador workspace (valid 30 minutes, one use):",
      buttonLabel: "Sign in",
      mainUrl: signInUrl,
    });
    expect(signInText).toBe(`Sign in to the Plastiverse ambassador workspace (valid 30 minutes, one use):\n\n${signInUrl}\n\nIf you did not ask for this, ignore this message.`);
    expect(signInHtml).toContain("Sign in &lt;now&gt;");
    expectBranded(signInHtml, signInUrl, false);
    expect(signInHtml).not.toContain("#notifications");

    const confirmUrl = "https://api.plastiverse.live/auth/verify?token=xyz";
    const confirmHtml = transactionalMailHtml({
      text: `Confirm your institutional email for the Plastiverse ambassador sign-up (valid 30 minutes, one use):\n\n${confirmUrl}\n\nIf you did not ask for this, ignore this message.`,
      heading: "Confirm your email",
      preheader: "Confirm your institutional email for the Plastiverse ambassador sign-up:",
      buttonLabel: "Confirm your email",
      mainUrl: confirmUrl,
    });
    expectBranded(confirmHtml, confirmUrl, false);
  });
});
