"""Shared helpers: logging setup and polite rate-limiting."""

from __future__ import annotations

import logging
import time

_LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def get_logger(name: str = "ecourts") -> logging.Logger:
    """Return a module logger, configuring the root handler once."""
    logger = logging.getLogger(name)
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, format=_LOG_FORMAT)
    return logger


def set_verbose(verbose: bool) -> None:
    """Toggle DEBUG logging."""
    logging.getLogger("ecourts").setLevel(logging.DEBUG if verbose else logging.INFO)


class RateLimiter:
    """Enforce a minimum delay between successive actions to stay polite."""

    def __init__(self, min_interval_s: float = 2.0) -> None:
        self.min_interval_s = min_interval_s
        self._last: float | None = None

    def wait(self) -> None:
        if self._last is not None:
            elapsed = time.monotonic() - self._last
            remaining = self.min_interval_s - elapsed
            if remaining > 0:
                time.sleep(remaining)
        self._last = time.monotonic()
