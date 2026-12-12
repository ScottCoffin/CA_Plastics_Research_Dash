"""Launch the preferred installed Edge browser, falling back to Playwright Chromium."""


def launch_chromium(pw, **kwargs):
    """Return ``(browser, name)``, using bundled Chromium only when Edge is absent."""
    try:
        return pw.chromium.launch(
            channel="msedge", **kwargs
        ), "Microsoft Edge (Playwright channel msedge)"
    except Exception as exc:
        message = str(exc).lower()
        if (
            "distribution 'msedge' is not found" not in message
            and "executable doesn't exist" not in message
        ):
            raise
    return pw.chromium.launch(**kwargs), "Playwright Chromium"
