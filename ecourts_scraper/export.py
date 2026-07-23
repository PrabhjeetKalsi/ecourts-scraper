"""Write search results to JSON."""

from __future__ import annotations

import json
from pathlib import Path

from .models import SearchResult
from .utils import get_logger

log = get_logger(__name__)


def write_json(results: list[SearchResult], path: str | Path) -> Path:
    """Write one or more SearchResults to a JSON file.

    Output is a top-level object with a `searches` list plus a `total_cases`
    convenience count, so multi-year / multi-complex runs stay in one file.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "total_cases": sum(len(r.cases) for r in results),
        "searches": [r.to_dict() for r in results],
    }
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    log.debug("wrote %d case(s) across %d search(es) to %s",
              payload["total_cases"], len(results), path)
    return path
