"""Playwright browser lifecycle + small DOM helpers shared by portals."""

from __future__ import annotations

from playwright.sync_api import sync_playwright, Page

from . import selectors as S
from .utils import get_logger

log = get_logger(__name__)


class BrowserSession:
    """Context manager owning the Playwright process, browser, and one page.

    Usage:
        with BrowserSession(headless=True) as page:
            ...
    """

    def __init__(self, headless: bool = True, slow_mo_ms: int = 0) -> None:
        self.headless = headless
        self.slow_mo_ms = slow_mo_ms
        self._pw = None
        self._browser = None
        self._ctx = None
        self.page: Page | None = None

    def __enter__(self) -> Page:
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(
            headless=self.headless, slow_mo=self.slow_mo_ms
        )
        self._ctx = self._browser.new_context(user_agent=S.USER_AGENT)
        self.page = self._ctx.new_page()
        log.debug("browser launched (headless=%s)", self.headless)
        return self.page

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if self._browser:
                self._browser.close()
        finally:
            if self._pw:
                self._pw.stop()
        log.debug("browser closed")


def wait_options(page: Page, selector: str, minimum: int = 2, timeout: int = 20000) -> None:
    """Wait until a <select> has at least `minimum` options (AJAX-populated)."""
    page.wait_for_function(
        "([s, m]) => { const e = document.querySelector(s);"
        " return e && e.options.length >= m; }",
        arg=[selector, minimum],
        timeout=timeout,
    )


def select_option(page: Page, selector: str, wanted: str) -> tuple[str, str]:
    """Select an <option> by case-insensitive label substring or exact value.

    Fires a 'change' event so the site's cascade AJAX triggers.
    Returns the chosen (value, label). Raises ValueError if nothing matches.
    """
    result = page.eval_on_selector(
        selector,
        """(e, wanted) => {
            const w = String(wanted).toLowerCase().trim();
            let hit = null;
            for (const o of e.options) {
                if (o.value === '0' || o.value === '') continue;
                if (o.value.toLowerCase() === w || o.text.toLowerCase().includes(w)) {
                    hit = o; break;
                }
            }
            if (!hit) return null;
            e.value = hit.value;
            e.dispatchEvent(new Event('change'));
            return [hit.value, hit.text.trim()];
        }""",
        wanted,
    )
    if result is None:
        raise ValueError(f"no option matching {wanted!r} in {selector}")
    log.debug("selected %r -> %s", wanted, result)
    return tuple(result)  # type: ignore[return-value]


def wait_loading(page: Page, timeout: int = 20000) -> None:
    """Wait out the portal's AJAX + '#loadMe' loading modal after a change event.

    The loading modal (display:none<->block, with a backdrop that intercepts
    pointer events) appears ~1s AFTER a cascade change, so a naive immediate
    check passes too early. We give the XHR a moment to start, wait for the
    network to settle, then confirm the modal/backdrop are gone. Best-effort.
    """
    page.wait_for_timeout(400)  # let the change-triggered XHR begin
    try:
        page.wait_for_load_state("networkidle", timeout=timeout)
    except Exception:
        pass
    try:
        page.wait_for_function(
            "() => { const b = document.querySelector('.modal-backdrop');"
            " const m = document.querySelector('#loadMe');"
            " return (!b) && (!m || getComputedStyle(m).display === 'none'); }",
            timeout=8000,
        )
    except Exception:
        pass


def dismiss_validation_modal(page: Page) -> str | None:
    """If the '#validateError' modal is open, return its text and close it."""
    modal = page.query_selector("#validateError.show, #validateError.modal.show")
    if not modal or not modal.is_visible():
        return None
    text = (modal.inner_text() or "").strip()
    for btn in modal.query_selector_all("button"):
        label = (btn.inner_text() or "").strip().upper()
        if label in ("OK", "CLOSE", "×") and btn.is_visible():
            btn.click()
            break
    page.wait_for_timeout(400)
    return text


def list_options(page: Page, selector: str) -> list[tuple[str, str]]:
    """Return all real (value, label) options of a <select>, skipping placeholders."""
    raw = page.eval_on_selector_all(
        selector + " option",
        "els => els.map(o => [o.value, o.text.trim()])",
    )
    return [(v, t) for v, t in raw if v not in ("0", "")]
