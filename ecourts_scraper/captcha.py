"""CAPTCHA solving.

The eCourts district portal serves a ~6-character noisy alphanumeric captcha as a
PNG image. We decode it with ddddocr (an ONNX OCR model tuned for captchas). No single
decode is reliable, so the caller reloads the captcha and retries; this module only
handles turning image bytes into a best-guess string plus a validity check.
"""

from __future__ import annotations

import re
from typing import Protocol

from .utils import get_logger

log = get_logger(__name__)

# eCourts district captchas are exactly 6 alphanumeric characters.
_VALID_RE = re.compile(r"^[A-Za-z0-9]{6}$")


def looks_valid(text: str) -> bool:
    """True if `text` has the shape of a real eCourts captcha answer.

    Used to skip submitting an obviously-garbled OCR result (wrong length,
    stray punctuation), saving a wasted round-trip to the server.
    """
    return bool(_VALID_RE.match(text))


class CaptchaSolver(Protocol):
    """Anything that turns captcha image bytes into a text guess."""

    def solve(self, image_bytes: bytes) -> str:  # pragma: no cover - interface
        ...


class DdddocrSolver:
    """OCR-based solver backed by ddddocr.

    The model is loaded once and reused. Output is normalised to strip whitespace;
    validity is left to `looks_valid` so the caller can decide whether to retry.
    """

    def __init__(self) -> None:
        import ddddocr  # imported lazily so tests can stub the solver

        # show_ad=False suppresses the library's promo banner on init.
        self._ocr = ddddocr.DdddOcr(show_ad=False)

    def solve(self, image_bytes: bytes) -> str:
        raw = self._ocr.classification(image_bytes)
        # Keep only alphanumerics; ddddocr occasionally emits stray separators.
        cleaned = re.sub(r"[^A-Za-z0-9]", "", raw or "")
        log.debug("captcha OCR: %r -> %r", raw, cleaned)
        return cleaned


class ManualCaptchaSolver:
    """Fallback that saves the image and prompts on stdin. Handy for debugging."""

    def __init__(self, image_path: str = "captcha_prompt.png") -> None:
        self.image_path = image_path

    def solve(self, image_bytes: bytes) -> str:
        with open(self.image_path, "wb") as fh:
            fh.write(image_bytes)
        return input(f"Solve captcha saved to {self.image_path}: ").strip()
