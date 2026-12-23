"""PWA service worker (frontend/src/sw.ts, built into dist/sw.js, served at /sw.js): hashed precache, never-cached
routes, and pages served offline.

Service workers are blocked in the other tests (a worker would keep state between them)."""
import re

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.browser_context_args(service_workers="allow")

_ALL_CACHED_URLS = """async () => {
  const urls = [];
  for (const name of await caches.keys()) {
    for (const r of await (await caches.open(name)).keys()) urls.push(new URL(r.url).pathname);
  }
  return urls;
}"""


def _controlled(page, path="/bureau/"):
    """Loads the page until the service worker is installed and controls it."""
    page.goto(path)
    page.evaluate("() => navigator.serviceWorker.ready")
    if not page.evaluate("() => !!navigator.serviceWorker.controller"):
        page.reload()
    assert page.evaluate("() => !!navigator.serviceWorker.controller")
    return page


def test_precache_is_the_build(page):
    """Precache = the build's files (hashed names, entry page); the API and the runtime config are never cached."""
    _controlled(page)
    cached = page.evaluate(_ALL_CACHED_URLS)
    assert "/spa/index.html" in cached
    assert any(u.startswith("/spa/assets/index-") and u.endswith(".js") for u in cached), cached
    assert any(u.startswith("/spa/assets/PlanningPage-") for u in cached), "pages loaded on demand are precached too"

    page.evaluate("() => Promise.all([fetch('/api/web-version'), fetch('/runtime-config.js'), fetch('/health')])")
    cached = page.evaluate(_ALL_CACHED_URLS)
    for path in ("/api/web-version", "/runtime-config.js", "/health", "/bureau/"):
        assert path not in cached, f"{path} cached"


def test_pages_open_offline(page, context):
    _controlled(page)
    expect(page.locator("#gate-login")).to_be_visible()
    context.set_offline(True)
    try:
        page.reload()
        # App rendered from the precache: the full-screen login gate (no menu signed out), no browser error page
        expect(page.locator("#login-screen")).to_be_visible()
        expect(page.locator("nav")).to_have_count(0)
        expect(page.locator("#gate")).to_be_visible()
        for path in ("/bureau/competitions", "/bureau/competitions/bilan", "/competitions", "/index", "/bureau/planning"):
            page.goto(path)
            expect(page.locator("#gate")).to_be_visible()
        page.goto("/")  # the server's redirect, done by the app offline
        expect(page).to_have_url(re.compile(r"/competitions$"))
    finally:
        context.set_offline(False)
