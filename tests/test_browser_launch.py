from types import ModuleType, SimpleNamespace

import pytest

from scripts import smoke_framework_pages
from scripts.browser_launch import launch_chromium


class FakeChromium:
    def __init__(self, edge_error=None):
        self.edge_error = edge_error
        self.calls = []
        self.browser = object()

    def launch(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("channel") == "msedge" and self.edge_error:
            raise self.edge_error
        return self.browser


def test_launch_uses_edge_when_installed():
    chromium = FakeChromium()

    browser, name = launch_chromium(SimpleNamespace(chromium=chromium), headless=True)

    assert browser is chromium.browser
    assert name == "Microsoft Edge (Playwright channel msedge)"
    assert chromium.calls == [{"channel": "msedge", "headless": True}]


def test_launch_falls_back_when_edge_is_missing():
    chromium = FakeChromium(RuntimeError("Chromium distribution 'msedge' is not found"))

    browser, name = launch_chromium(SimpleNamespace(chromium=chromium), headless=True)

    assert browser is chromium.browser
    assert name == "Playwright Chromium"
    assert chromium.calls == [
        {"channel": "msedge", "headless": True},
        {"headless": True},
    ]


def test_launch_surfaces_other_errors():
    error = RuntimeError("browser launch failed for another reason")
    chromium = FakeChromium(error)

    with pytest.raises(RuntimeError, match="another reason"):
        launch_chromium(SimpleNamespace(chromium=chromium))

    assert chromium.calls == [{"channel": "msedge"}]


def test_find_browser_uses_playwright_chromium_when_no_named_browser(monkeypatch, tmp_path):
    executable = tmp_path / "chromium"
    executable.touch()

    class PlaywrightContext:
        def __enter__(self):
            return SimpleNamespace(chromium=SimpleNamespace(executable_path=str(executable)))

        def __exit__(self, *_):
            return None

    sync_api = ModuleType("playwright.sync_api")
    sync_api.sync_playwright = PlaywrightContext
    playwright = ModuleType("playwright")
    playwright.sync_api = sync_api
    monkeypatch.setitem(__import__("sys").modules, "playwright", playwright)
    monkeypatch.setitem(__import__("sys").modules, "playwright.sync_api", sync_api)
    monkeypatch.setattr(smoke_framework_pages, "BROWSERS", [])
    monkeypatch.setattr(smoke_framework_pages.shutil, "which", lambda _: None)
    monkeypatch.delenv("ATLAS_SMOKE_BROWSER", raising=False)

    assert smoke_framework_pages.find_browser() == str(executable)
