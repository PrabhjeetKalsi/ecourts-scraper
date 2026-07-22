"""Run configuration: load from YAML/JSON file, merge CLI overrides."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml


def parse_years(spec: str | int | list) -> list[int]:
    """Parse a year spec into a sorted list of ints.

    Accepts: 2023 | "2023" | "2020-2023" (inclusive range) | "2021,2022,2023"
    | [2021, 2022]. Party-name search requires a registration year, and results
    are per-year, so a run may cover several years.
    """
    if isinstance(spec, int):
        return [spec]
    if isinstance(spec, list):
        return sorted(int(x) for x in spec)
    spec = str(spec).strip()
    if "-" in spec:
        lo, hi = (int(x) for x in spec.split("-", 1))
        return list(range(lo, hi + 1))
    if "," in spec:
        return sorted(int(x) for x in spec.split(","))
    return [int(spec)]


@dataclass
class RunConfig:
    """Everything needed to execute a party-name search run."""

    state: str
    district: str
    court_complex: str
    party_name: str
    years: list[int] = field(default_factory=list)
    status: str = "both"
    establishment: str | None = None
    headless: bool = True
    out: str = "output/results.json"
    max_captcha_attempts: int = 10

    @classmethod
    def from_dict(cls, data: dict) -> "RunConfig":
        data = dict(data)
        # accept singular "year" as an alias, but an explicit "years" wins
        if "year" in data:
            data.setdefault("years", data["year"])
            data.pop("year")
        if "years" in data:
            data["years"] = parse_years(data["years"])
        # keep only known fields
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})

    def validate(self) -> None:
        missing = [n for n in ("state", "district", "court_complex", "party_name")
                   if not getattr(self, n)]
        if missing:
            raise ValueError(f"missing required config: {', '.join(missing)}")
        if not self.years:
            raise ValueError("at least one registration year is required")


def load_config_file(path: str | Path) -> dict:
    """Load a YAML or JSON config file into a dict."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yaml", ".yml"):
        return yaml.safe_load(text) or {}
    if path.suffix.lower() == ".json":
        return json.loads(text)
    # try yaml first (superset), then json
    try:
        return yaml.safe_load(text) or {}
    except Exception:
        return json.loads(text)


def build_config(file_path: str | None, overrides: dict) -> RunConfig:
    """Merge a config file (if any) with CLI overrides (which win)."""
    data: dict = {}
    if file_path:
        data.update(load_config_file(file_path))
    # CLI overrides only where explicitly provided (non-None)
    data.update({k: v for k, v in overrides.items() if v is not None})
    return RunConfig.from_dict(data)
