"""ALERTS-GLOBAL slice 4a: research-updates pages (/updates and /updates/*).

Checks the pure model against the Node runtime test, keeps the copied catalogues in step with the
worker and site/assets/topics.js, and guards page rules a browser run cannot see: meta tags, no
third-party resources on the token pages, state changes only on a button press, no hex colours.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "framework" / "src"
COMPONENTS = SRC / "components"
MODEL = COMPONENTS / "updates_model.js"
VIEW = COMPONENTS / "updates.js"
CSS = COMPONENTS / "updates.css"
RUNTIME_CHECK = ROOT / "tests" / "framework_updates_runtime.mjs"
WORKER_PLACES = ROOT / "worker" / "src" / "alerts_places.ts"
WORKER_ALERTS = ROOT / "worker" / "src" / "alerts.ts"
TOPICS_JS = ROOT / "site" / "assets" / "topics.js"
PAGES = {
    "updates.md": "./",
    "updates/confirm.md": "../",
    "updates/manage.md": "../",
    "updates/unsubscribe.md": "../",
}
TOKEN_PAGES = ("updates/confirm.md", "updates/manage.md", "updates/unsubscribe.md")


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _block(text: str, start: str, end: str | None) -> str:
    begin = text.index(start)
    return text[begin:] if end is None else text[begin : text.index(end, begin)]


def test_framework_updates_runtime_model() -> None:
    node = shutil.which("node")
    if node is None:
        raise AssertionError(
            "Node.js is required for tests/framework_updates_runtime.mjs; "
            "install Node.js 20 or newer and ensure `node` is on PATH."
        )
    subprocess.run([node, str(RUNTIME_CHECK)], cwd=ROOT, check=True)


def test_model_has_no_dom_access_and_no_imports() -> None:
    text = _text(MODEL)
    assert "document." not in text
    assert "window." not in text
    assert not re.search(r"^import ", text, re.M)


def test_pages_exist_with_meta_and_one_mount_call() -> None:
    for page, home in PAGES.items():
        text = _text(SRC / page)
        assert '<meta name="referrer" content="no-referrer">' in text, page
        assert '<meta name="robots" content="noindex">' in text, page
        assert "sidebar: false" in text and "header: false" in text, page
        assert f'href="{home}"' in text, page
        assert text.count("```js") == 1, page
        assert "updates.css" in text, page


def test_token_pages_load_no_third_party_resources() -> None:
    for page in TOKEN_PAGES:
        text = _text(SRC / page)
        assert "https://" not in text, page
        assert "<script" not in text, page
        assert "turnstile" not in text.lower(), page


def test_token_page_region_fallbacks_use_global_explore_copy() -> None:
    shared = _text(SRC / "updates.md")
    expected = (
        '<div class="pop-h">Region pages</div>',
        "Explore every country",
        "region pages for every country with published plastics research",
        "Every country with published plastics research has a region page.",
    )
    for page in TOKEN_PAGES:
        text = _text(SRC / page)
        assert all(copy in shared and copy in text for copy in expected), page
        assert "in preparation" not in text.lower(), page
        assert "Help build it" not in text, page


def test_turnstile_is_used_only_in_sign_up_and_recover() -> None:
    text = _text(VIEW)
    confirm = _block(text, "export async function mountConfirm", "// ---- /updates/manage")
    unsubscribe = _block(text, "export async function mountUnsubscribe", None)
    assert "mountTurnstile" not in confirm
    assert "mountTurnstile" not in unsubscribe
    assert "mountTurnstile(" in _block(text, "function bindSignupForm", "// ---- /updates/confirm")
    manage = _block(text, "export async function mountManage", "// ---- /updates/unsubscribe")
    assert "mountTurnstile(" in manage


def test_confirmation_requires_the_button_handler() -> None:
    confirm = _block(_text(VIEW), "export async function mountConfirm", "// ---- /updates/manage")
    click_at = confirm.index('addEventListener("click"')
    post_at = confirm.index('"/alerts/confirm", {method: "POST"')
    preview_at = confirm.index('"/alerts/confirm/preview", {method: "POST", body: {token}}')
    assert preview_at < click_at < post_at


def test_unsubscribe_posts_only_from_the_button_handler() -> None:
    unsub = _block(_text(VIEW), "export async function mountUnsubscribe", None)
    assert unsub.index('addEventListener("click"') < unsub.index('"/alerts/unsubscribe"')


def test_api_contract_paths_are_used() -> None:
    text = _text(VIEW)
    for path in (
        '"/alerts/subscribe"',
        '"/alerts/confirm/preview"',
        '"/alerts/confirm"',
        '"/alerts/recover"',
        '"/alerts/settings/preview"',
        '"/alerts/settings"',
        '"/alerts/unsubscribe"',
    ):
        assert path in text, path
    assert 'credentials: settings ? "include" : "omit"' in text
    assert '{"X-Alerts-CSRF": csrfToken}' in text
    assert not re.search(r"/alerts/[\w/]+\?", text)


def test_model_limits_match_worker() -> None:
    worker = _text(WORKER_ALERTS)
    block = _block(worker, "export const LIMITS", "} as const")
    limits = dict(re.findall(r"^\s{2}(\w+): (\d+),$", block, re.M))
    model = _text(MODEL)
    assert int(limits["rules"]) == 5
    assert int(limits["topics"]) == 3
    assert int(limits["places"]) == 10
    assert int(limits["followsPerKind"]) == 10
    assert int(limits["exclusions"]) == 20
    assert "rules: 5," in model and "topics: 3," in model and "places: 10," in model
    assert "authors: 10," in model and "institutions: 10," in model and "exclusions: 20," in model
    assert re.search(r"const MAX_CITEDNESS = 1000;", worker)
    assert "minCitednessCeiling: 1000" in model


def _model_continents() -> dict[str, str]:
    block = _block(_text(MODEL), "export const CONTINENTS", "});")
    return dict(re.findall(r'"?([a-z-]+)"?: "([^"]+)"', block))


def test_continents_match_worker_places() -> None:
    worker = _block(_text(WORKER_PLACES), "export const CONTINENTS", "};")
    worker_map = dict(re.findall(r'"?([a-z-]+)"?: "([^"]+)"', worker))
    assert worker_map == _model_continents()


def test_topic_catalog_matches_topics_js_without_experimental() -> None:
    topics = _text(TOPICS_JS)
    labels = dict(re.findall(r'^\s{4}([a-z_]+): \{\s*label: "([^"]+)"', topics, re.M))
    experimental = re.search(r"culture_media_and_discourse: \{[^}]*experimental: true", topics)
    assert experimental is not None
    labels.pop("culture_media_and_discourse")
    model = dict(re.findall(r'\{id: "([a-z_]+)", label: "([^"]+)"\}', _text(MODEL)))
    assert model == labels


def test_no_hex_colour_literals_in_updates_css() -> None:
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", _text(CSS))


def test_pages_are_registered_for_at5() -> None:
    text = _text(ROOT / "scripts" / "check_at5.py")
    for page in PAGES:
        assert f'"{page}"' in text, page


def test_public_text_check_accepts_the_pages() -> None:
    script = ROOT / "scripts" / "check_public_text.py"
    paths = [str(SRC / page) for page in PAGES] + [str(VIEW), str(MODEL)]
    result = subprocess.run(
        [sys.executable, str(script), *paths],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]


def test_pages_use_the_shared_gx_header_and_shell_stylesheet() -> None:
    for page, home in PAGES.items():
        text = _text(SRC / page)
        assert '<div class="gx">' in text, page
        assert '<header class="top">' in text and '<nav class="nav" aria-label="Main">' in text, (
            page
        )
        assert f'<style>@import url("{home}assets/region_shell.css");</style>' in text, page
        assert f'<a class="brand" href="{home}"' in text, page
        assert f'href="{home}explore"' in text and f'href="{home}groups"' in text, page
        assert "upd-top" not in text and "upd-brand" not in text, page
        assert "mountShellMenu();" in text, page
        # Every link in the header and menus stays on this site.
        assert "https://" not in text, page


def test_updates_imports_the_slim_api_config() -> None:
    view = _text(VIEW)
    assert 'from "./api_config.js"' in view
    assert "ambassador_signup" not in re.sub(r"//[^\n]*", "", view)
    config = _text(COMPONENTS / "api_config.js")
    assert 'export const API_BASE = "https://api.plastiverse.live";' in config
    assert (
        "export const TURNSTILE_SITE_KEY =" in config
        and "export const TURNSTILE_SCRIPT =" in config
    )
    assert not re.search(r"^import ", config, re.M)
    signup = _text(COMPONENTS / "ambassador_signup.js")
    assert 'from "./api_config.js"' in signup
    assert "export {API_BASE, TURNSTILE_SITE_KEY, TURNSTILE_SCRIPT};" in signup


def test_privacy_notice_is_beside_the_form_and_linked_from_the_consent() -> None:
    view = _text(VIEW)
    markup = _block(view, "function signupMarkup()", "export async function mountSignup")
    assert "${PRIVACY_NOTICE}" in markup
    assert 'href="#upd-privacy-notice" data-open-notice' in markup
    assert markup.index('id="upd-consent"') < markup.index("${PRIVACY_NOTICE}")
    # The consent box is never pre-ticked.
    assert re.search(r'<input id="upd-consent" type="checkbox" required>', markup)
    assert "Your inbox, your rules" not in view


def test_signup_send_status_and_turnstile_wait_are_visible_and_bounded() -> None:
    view = _text(VIEW)
    signup = _block(view, "function signupMarkup()", "export async function mountSignup")
    assert signup.index('id="upd-email-hint"') < signup.index('data-status="form"')
    assert signup.index('data-status="form"') < signup.index('id="upd-consent"')
    assert 'data-status="form" role="status"' in signup
    assert "export function waitForToken(getToken, subscribe, timeoutMs)" in view
    assert "waitForToken(() => token, subscribeToken, 15000)" in view
    assert "Finishing the security check…" in view
    assert (
        "The security check did not finish. Tick the box in the security check if one "
        "appears, then send again."
    ) in view
    assert 'send.textContent = "Sending…"' in view
    assert "send.textContent = sendLabel" in view
    assert 'status.scrollIntoView?.({block: "nearest"})' in view
    assert '.upd .upd-status[data-kind="problem"]' in _text(CSS)
    assert "--pv-coral-ink" in _text(CSS)


def test_page_never_prints_dropped_prefill_values_or_api_error_text() -> None:
    view = _text(VIEW)
    for use in re.findall(r"prefill\.dropped[^\n;]*", view):
        assert use.startswith("prefill.dropped.length"), use
    # API error strings only pass through the fixed-message mapper, never into markup.
    assert "result.error}" not in view and "data.error}" not in view
    assert 'referrerPolicy: "no-referrer"' in view


def test_every_markup_interpolation_is_escaped_or_a_constant() -> None:
    view = _text(VIEW)
    allowed = (
        "esc(",
        "M.",
        "PRIVACY_NOTICE",
        "homeLink",
        "recoverMarkup",
        "choicesMarkup()",
        "topicChip",
        "compact",
        "more.",
        "browse",
    )
    safe = {
        "kind",
        "matches.length",
        "total",
        "loaded.extraRules + 1",
        "label",
        'follow ? "follow" : "journal"',
    }
    checked = 0
    for template in re.findall(r"`([^`]*<[^`]*)`", view):
        for expr in re.findall(r"\$\{([^}]*)\}", template):
            stripped = expr.strip()
            checked += 1
            assert stripped.startswith(allowed) or "esc(" in stripped or stripped in safe, expr
    assert checked > 20


def test_updates_page_mounts_filtered_channels_and_keeps_the_earlier_details() -> None:
    page = _text(SRC / "updates.md")
    channels = _text(COMPONENTS / "updates_channels.js")
    assert '<section id="updates-channels"></section>' in page
    assert 'import {mountChannels} from "./components/updates_channels.js";' in page
    assert (
        'await mountChannels(document.querySelector("#updates-channels"), '
        "{getState: () => choices?.get()});"
    ) in page
    assert '<details class="upd-channels-old">' in channels
    assert "Earlier California-only feed and phone topic" in channels
    assert "https://plastiverse.live/feed.xml" in channels
    assert "plastiverse-california" in channels
