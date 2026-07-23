"""Shared portal scaffolding: captcha read + solve-submit-retry loop.

The eCourts captcha is unreliable per-attempt, so the core primitive here is
`solve_and_submit`: read the captcha image, OCR it, submit, and on rejection
refresh the captcha (via the site's own `refreshCaptcha()` — no page reload,
so form state and the cascade selection are preserved) and try again.
"""

from __future__ import annotations

from typing import Callable

from playwright.sync_api import Page

from .. import selectors as S
from ..browser import dismiss_validation_modal
from ..captcha import CaptchaSolver, looks_valid
from ..utils import RateLimiter, get_logger

log = get_logger(__name__)


class CaptchaExhausted(RuntimeError):
    """Raised when the captcha could not be solved within the attempt budget."""


class BasePortal:
    def __init__(
        self,
        page: Page,
        solver: CaptchaSolver,
        rate_limiter: RateLimiter | None = None,
        max_captcha_attempts: int = 10,
    ) -> None:
        self.page = page
        self.solver = solver
        self.rate = rate_limiter or RateLimiter(min_interval_s=1.5)
        self.max_captcha_attempts = max_captcha_attempts

    # --- captcha primitives ---

    def _wait_captcha_loaded(self) -> None:
        """Wait until the securimage <img> has actually rendered (not the blank
        placeholder we saw when screenshotting too early)."""
        self.page.wait_for_function(
            "() => { const i = document.querySelector('%s');"
            " return i && i.complete && i.naturalWidth > 20; }" % S.CAPTCHA_IMAGE,
            timeout=15000,
        )

    def _read_captcha(self) -> str:
        self._wait_captcha_loaded()
        img = self.page.query_selector(S.CAPTCHA_IMAGE)
        guess = self.solver.solve(img.screenshot())
        log.debug("captcha guess: %r", guess)
        return guess

    def _refresh_captcha(self) -> None:
        self.page.evaluate(S.CAPTCHA_REFRESH_JS)
        self.page.wait_for_timeout(1200)

    def solve_and_submit(
        self,
        captcha_input: str,
        submit_selector: str,
        settle_ms: int = 5000,
        is_rejected: Callable[[str], bool] | None = None,
    ) -> None:
        """Fill + submit, retrying the captcha until accepted.

        `is_rejected(body_text_lower)` decides if the submission was rejected for
        a captcha reason; default checks for the portal's "invalid captcha" text.
        Raises CaptchaExhausted if the attempt budget runs out.
        """
        if is_rejected is None:
            is_rejected = lambda body: S.INVALID_CAPTCHA_TEXT in body

        for attempt in range(1, self.max_captcha_attempts + 1):
            guess = self._read_captcha()
            if not looks_valid(guess):
                log.debug("attempt %d: malformed guess %r, refreshing", attempt, guess)
                self._refresh_captcha()
                continue

            self.rate.wait()
            self.page.fill(captcha_input, guess)
            self._click_submit(submit_selector)
            self.page.wait_for_timeout(settle_ms)

            body = self.page.inner_text("body").lower()
            if is_rejected(body):
                log.info("attempt %d: captcha rejected (%r), retrying", attempt, guess)
                self._refresh_captcha()
                continue

            log.info("captcha accepted on attempt %d", attempt)
            return

        raise CaptchaExhausted(
            f"captcha not solved within {self.max_captcha_attempts} attempts"
        )

    def _click_submit(self, selector: str) -> None:
        """Click the submit button, tolerating a stale modal backdrop that would
        otherwise intercept the pointer (and hang the normal click for 30s)."""
        dismiss_validation_modal(self.page)  # clear any leftover blocking modal
        try:
            self.page.click(selector, timeout=6000)
        except Exception:
            # a backdrop is intercepting pointer events; dismiss and dispatch the
            # click directly on the element (bypasses pointer-event interception)
            dismiss_validation_modal(self.page)
            el = self.page.query_selector(selector)
            if el is not None:
                el.evaluate("e => e.click()")
