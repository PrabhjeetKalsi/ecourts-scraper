"""District Courts portal — party-name case-status search.

Flow (verified against the live portal):
  1. open casestatus page
  2. cascade: State -> District -> Court Complex (each populates the next via AJAX)
  3. party form: name + required registration year + status radio
  4. captcha solve/submit with retry (BasePortal)
  5. parse the #dispTable results (grouped by establishment section rows)
"""

from __future__ import annotations

from typing import Callable

from playwright.sync_api import Page

from .. import selectors as S
from ..browser import (
    wait_options, select_option, list_options, wait_loading, dismiss_validation_modal,
)
from ..models import Case, SearchQuery, SearchResult
from ..utils import get_logger
from .base import BasePortal, CaptchaExhausted

log = get_logger(__name__)


class DistrictCourtPortal(BasePortal):
    def open(self) -> None:
        self.page.goto(S.CASE_STATUS_URL, wait_until="networkidle", timeout=60000)
        self.page.wait_for_timeout(1500)

    # --- hierarchy discovery (so users can find valid input values) ---

    def list_states(self) -> list[tuple[str, str]]:
        self.open()
        wait_options(self.page, S.STATE)
        return list_options(self.page, S.STATE)

    def list_districts(self, state: str) -> list[tuple[str, str]]:
        self.open()
        wait_options(self.page, S.STATE)
        select_option(self.page, S.STATE, state)
        wait_options(self.page, S.DISTRICT)
        return list_options(self.page, S.DISTRICT)

    def list_complexes(self, state: str, district: str) -> list[tuple[str, str]]:
        self.open()
        wait_options(self.page, S.STATE)
        select_option(self.page, S.STATE, state)
        wait_options(self.page, S.DISTRICT)
        select_option(self.page, S.DISTRICT, district)
        wait_options(self.page, S.COURT_COMPLEX)
        return list_options(self.page, S.COURT_COMPLEX)

    def search_party(
        self,
        query: SearchQuery,
        on_progress: Callable[[SearchResult], None] | None = None,
    ) -> SearchResult:
        """Search a party name. If the court complex has multiple establishments
        and the user didn't pin one, every establishment is searched and the
        results are aggregated (some complexes require an establishment).

        `on_progress`, if given, is called with a partial SearchResult after each
        establishment completes, so callers can persist results incrementally.
        """
        cc_label = self._open_and_cascade(query)
        targets = self._establishment_targets(query)

        all_cases: list[Case] = []
        errors: list[str] = []
        for i, (est_val, est_label) in enumerate(targets):
            # A failure in one establishment must never discard the others: catch
            # everything here so the aggregate is always preserved and returned.
            try:
                if i > 0:
                    # results replaced the form; fresh page for the next establishment
                    cc_label = self._open_and_cascade(query)
                if est_val:
                    wait_options(self.page, S.ESTABLISHMENT)
                    select_option(self.page, S.ESTABLISHMENT, est_val)
                    wait_loading(self.page)
                label_note = f" [{est_label}]" if est_label else ""
                log.info("searching %r (year %s, %s) in %s%s",
                         query.party_name, query.year, query.status, cc_label, label_note)
                cases, err = self._do_party_search(query, est_label)
                if err:
                    errors.append(f"{est_label or 'complex'}: {err}")
                all_cases.extend(cases)
            except Exception as e:
                log.error("%s failed: %s", est_label or "complex", e)
                errors.append(f"{est_label or 'complex'}: {e}")
            if on_progress:
                on_progress(self._snapshot(query, cc_label, all_cases, errors))

        return self._snapshot(query, cc_label, all_cases, errors)

    @staticmethod
    def _snapshot(query: SearchQuery, cc_label: str,
                  cases: list[Case], errors: list[str]) -> SearchResult:
        """Build a SearchResult from the current progress (copy of cases so far)."""
        return SearchResult(
            query=query, court_complex_label=cc_label,
            cases=list(cases), error="; ".join(errors) or None,
        )

    def _open_and_cascade(self, query: SearchQuery) -> str:
        """Open the page and select State -> District -> Court Complex.
        Returns the court-complex label."""
        page = self.page
        self.open()
        wait_options(page, S.STATE)
        select_option(page, S.STATE, query.state)
        wait_options(page, S.DISTRICT)
        select_option(page, S.DISTRICT, query.district)
        wait_options(page, S.COURT_COMPLEX)
        _, cc_label = select_option(page, S.COURT_COMPLEX, query.court_complex)
        wait_loading(page)  # complex selection triggers AJAX (loading modal)
        return cc_label

    def _establishment_targets(self, query: SearchQuery) -> list[tuple[str | None, str | None]]:
        """Decide which establishments to search on the currently-cascaded page.

        - user pinned one          -> just that one
        - complex has real options -> all of them (required by some complexes)
        - none                     -> [(None, None)] = search at complex level
        """
        try:
            options = list_options(self.page, S.ESTABLISHMENT)
        except Exception:
            options = []
        if query.establishment:
            for val, label in options:
                q = query.establishment.lower()
                if q == val.lower() or q in label.lower():
                    return [(val, label)]
            log.warning("establishment %r not found; searching all", query.establishment)
        if options:
            log.info("court complex has %d establishment(s); searching each", len(options))
            return options  # type: ignore[return-value]
        return [(None, None)]

    def _do_party_search(self, query: SearchQuery, est_label: str | None):
        """Fill the party form, solve captcha, submit, and parse.
        Returns (cases, error_or_None)."""
        page = self.page
        wait_loading(page)
        dismiss_validation_modal(page)
        page.fill(S.PARTY_NAME_INPUT, query.party_name)
        page.fill(S.PARTY_YEAR_INPUT, str(query.year))
        page.check(S.STATUS_RADIOS[query.status])

        try:
            self.solve_and_submit(
                captcha_input=S.PARTY_CAPTCHA_INPUT,
                submit_selector=S.PARTY_SUBMIT,
                is_rejected=self._party_rejected,
            )
        except CaptchaExhausted as e:
            return [], str(e)

        page.wait_for_timeout(1500)

        # a leftover validation modal means the search never ran (missing field, etc.)
        modal_text = dismiss_validation_modal(page)
        if modal_text and not page.query_selector(S.RESULTS_TABLE):
            return [], f"validation: {modal_text.strip()}"

        body = page.inner_text("body").lower()
        if any(t in body for t in S.NO_RECORD_TEXTS) and not page.query_selector(S.RESULTS_TABLE):
            log.info("no records found")
            return [], None

        cases = self._parse_results()
        # when an establishment was pinned, stamp it on rows that lack a section header
        if est_label:
            for c in cases:
                if not c.establishment:
                    c.establishment = est_label
        log.info("parsed %d case(s)", len(cases))
        return cases, None

    @staticmethod
    def _party_rejected(body: str) -> bool:
        # Rejected only on captcha error; "record not found" means the captcha WAS
        # accepted and there simply are no results.
        return S.INVALID_CAPTCHA_TEXT in body

    def _parse_results(self) -> list[Case]:
        """Parse #dispTable. Rows are either an establishment section header
        (single cell) or a data row [Sr No, case no, parties, View]."""
        table = self.page.query_selector(S.RESULTS_TABLE)
        if not table:
            return []

        rows = self.page.eval_on_selector(
            S.RESULTS_TABLE,
            """(tbl) => {
                const out = [];
                for (const tr of tbl.querySelectorAll('tr')) {
                    const tds = Array.from(tr.querySelectorAll('td'));
                    const all = Array.from(tr.querySelectorAll('th, td'));
                    // single-cell rows (th or td, usually colspan) = establishment section
                    if (all.length === 1) {
                        out.push({kind: 'section', text: all[0].innerText.trim()});
                        continue;
                    }
                    if (tds.length < 3) continue;  // multi-th column-header row
                    const link = tr.querySelector('a');
                    out.push({
                        kind: 'case',
                        serial: tds[0].innerText.trim(),
                        caseno: tds[1].innerText.trim(),
                        parties: tds[2] ? tds[2].innerText.trim() : '',
                        view_ref: link ? (link.getAttribute('onclick') || '') : ''
                    });
                }
                return out;
            }""",
        )

        cases: list[Case] = []
        current_est = ""
        for r in rows:
            if r["kind"] == "section":
                # skip the header label row ("Sr No ...") that has no data
                if r["text"] and "sr no" not in r["text"].lower():
                    current_est = r["text"]
                continue
            pet, res = _split_parties(r["parties"])
            cases.append(Case(
                serial=r["serial"],
                case_number=r["caseno"],
                petitioner=pet,
                respondent=res,
                establishment=current_est,
                cnr=_extract_cnr(r["view_ref"]),
                view_ref=r["view_ref"] or None,
                raw_parties=r["parties"],
            ))
        return cases


def _extract_cnr(view_ref: str) -> str | None:
    """Pull the 16-char CNR from a viewHistory(...) onclick payload.

    e.g. viewHistory(202000000112023,'DLCT110003012023',5,...) -> 'DLCT110003012023'
    """
    import re
    if not view_ref:
        return None
    m = re.search(r"'([A-Z]{4}\d{12})'", view_ref)
    return m.group(1) if m else None


def _split_parties(text: str) -> tuple[str, str]:
    """Split 'Petitioner Vs Respondent' (case-insensitive 'vs'/'versus')."""
    import re
    parts = re.split(r"\bvs\.?\b|\bversus\b", text, flags=re.IGNORECASE, maxsplit=1)
    pet = parts[0].strip().replace("\n", " ")
    res = parts[1].strip().replace("\n", " ") if len(parts) > 1 else ""
    return pet, res
