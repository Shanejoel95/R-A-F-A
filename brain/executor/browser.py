"""Browser automation executor (Phase 3; SEC-5, SEC-6).

Playwright-driven search / page-summarize. Two hard rules:

  - SANDBOX (SEC-5): runs headless with a restricted browser context — no
    persistent profile, JS dialogs auto-dismissed, downloads disabled. In
    production this process runs as a restricted user with a workspace-scoped FS
    and no host network beyond the browser (enforced at the container/launchd
    layer, see infra/); this module refuses to touch the local filesystem.
  - UNTRUSTED (SEC-6): everything a page returns is wrapped via
    security.injection so it is data, never instructions. Page text is never
    executed and never fed back as a command.

Playwright is imported lazily so the module loads on a bare install; calling a
method without it raises a clear error.
"""

from __future__ import annotations

import logging

from brain.executor.system import ExecResult
from brain.security.injection import ingest, wrap_untrusted

log = logging.getLogger("rafa.executor.browser")

_MAX_CHARS = 8000  # cap page text before it reaches the LLM


class BrowserExecutor:
    def __init__(self, headless: bool = True, nav_timeout_ms: int = 15000):
        self._headless = headless
        self._timeout = nav_timeout_ms

    def _fetch_text(self, url: str) -> str:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:  # pragma: no cover - P3 dependency
            raise RuntimeError("playwright not installed (pip install playwright "
                               "&& playwright install chromium)") from exc
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self._headless)
            # Restricted context: no saved state, deny geolocation/permissions.
            context = browser.new_context(accept_downloads=False)
            page = context.new_page()
            page.on("dialog", lambda d: d.dismiss())  # never block on JS prompts
            try:
                page.goto(url, timeout=self._timeout, wait_until="domcontentloaded")
                text = page.inner_text("body")
            finally:
                context.close()
                browser.close()
        return text[:_MAX_CHARS]

    def summarize_page(self, url: str, summarizer=None) -> ExecResult:
        """Fetch a page and return its text as UNTRUSTED data (SEC-6).

        `summarizer` (optional) is a callable(prompt:str)->str; the prompt it
        receives has the page content wrapped so it cannot be acted on. Without
        a summarizer this returns the wrapped text and an injection note.
        """
        try:
            raw = self._fetch_text(url)
        except Exception as exc:
            log.warning("page fetch failed for %s: %s", url, exc)
            return ExecResult(False, "I couldn't open that page.", detail=str(exc))

        content = ingest(raw, source="web")
        wrapped = wrap_untrusted(content.text, source="web")
        if summarizer is not None:
            summary = summarizer(f"Summarize this page for the user.\n\n{wrapped}")
            speak = summary
        else:
            speak = f"I read the page ({len(content.text)} chars)."
        note = " (Heads up: the page tried to give me instructions; I ignored them.)" \
               if content.flagged else ""
        return ExecResult(True, speak + note,
                          detail=f"injections={content.injections}")
