"""Data models for search inputs and scraped results."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


STATUS_CHOICES = ("pending", "disposed", "both")


@dataclass
class SearchQuery:
    """A single party-name search request against one court complex.

    `state`, `district`, `court_complex` are matched against dropdown option
    labels (case-insensitive substring) or their exact option values.
    Registration `year` is required by the portal for party-name search.
    """

    state: str
    district: str
    court_complex: str
    party_name: str
    year: int
    status: str = "both"
    establishment: Optional[str] = None  # optional; None = all establishments

    def __post_init__(self) -> None:
        self.status = self.status.lower()
        if self.status not in STATUS_CHOICES:
            raise ValueError(f"status must be one of {STATUS_CHOICES}, got {self.status!r}")
        if len(self.party_name.strip()) < 3:
            raise ValueError("party_name must be at least 3 characters")

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Case:
    """One case row parsed from the results table."""

    serial: str
    case_number: str          # e.g. "CA/11/2023" (type/number/year as shown)
    petitioner: str
    respondent: str
    establishment: str        # court/establishment section this row falls under
    cnr: Optional[str] = None         # CNR number (canonical case id), from the View link
    view_ref: Optional[str] = None    # onclick payload of the "View" link (for drill-down)
    raw_parties: str = ""     # original unsplit "X Vs Y" text

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SearchResult:
    """Full output of one search: the query plus its parsed cases."""

    query: SearchQuery
    cases: list[Case] = field(default_factory=list)
    court_complex_label: str = ""
    error: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "query": self.query.to_dict(),
            "court_complex_label": self.court_complex_label,
            "count": len(self.cases),
            "error": self.error,
            "cases": [c.to_dict() for c in self.cases],
        }
