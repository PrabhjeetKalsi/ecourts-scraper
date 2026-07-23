"""Command-line interface for the eCourts district-court party-name scraper.

Examples:
  # search one year
  python -m ecourts_scraper.cli --state Delhi --district Central \\
      --court-complex "Rouse Avenue" --party "Kumar" --year 2023

  # multiple years, custom output
  python -m ecourts_scraper.cli --state Delhi --district Central \\
      --court-complex "Rouse Avenue" --party "Kumar" --year 2020-2023 \\
      --status pending --out output/kumar.json

  # run from a config file (CLI flags override file values)
  python -m ecourts_scraper.cli --config config/example.yaml

  # discover valid input values
  python -m ecourts_scraper.cli --list-states
  python -m ecourts_scraper.cli --list-districts --state Delhi
  python -m ecourts_scraper.cli --list-complexes --state Delhi --district Central
"""

from __future__ import annotations

import argparse
import sys

from .browser import BrowserSession
from .captcha import DdddocrSolver
from .config import RunConfig, build_config
from .export import write_json
from .models import SearchQuery, SearchResult
from .portals.district import DistrictCourtPortal
from .utils import get_logger, set_verbose

log = get_logger("ecourts")


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ecourts_scraper",
        description="Scrape District Court case status by party name from eCourts.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("--config", help="path to a YAML/JSON config file")
    p.add_argument("--state", help="state name or code (e.g. 'Delhi')")
    p.add_argument("--district", help="district name or code (e.g. 'Central')")
    p.add_argument("--court-complex", dest="court_complex",
                   help="court complex name or code (substring ok)")
    p.add_argument("--party", dest="party_name", help="party name (min 3 chars)")
    p.add_argument("--year", dest="year",
                   help="registration year(s): 2023 | 2020-2023 | 2021,2022")
    p.add_argument("--status", choices=("pending", "disposed", "both"),
                   help="case status filter (default: both)")
    p.add_argument("--establishment", help="optional establishment name/code")
    p.add_argument("--out", help="output JSON path (default: output/results.json)")
    p.add_argument("--max-captcha-attempts", dest="max_captcha_attempts", type=int,
                   help="captcha retry budget per search (default: 10)")
    p.add_argument("--headful", action="store_true",
                   help="show the browser window (default: headless)")
    p.add_argument("-v", "--verbose", action="store_true", help="debug logging")

    # listing / discovery
    p.add_argument("--list-states", action="store_true", help="list states and exit")
    p.add_argument("--list-districts", action="store_true",
                   help="list districts for --state and exit")
    p.add_argument("--list-complexes", action="store_true",
                   help="list court complexes for --state/--district and exit")
    return p


def _print_options(title: str, options: list[tuple[str, str]]) -> None:
    print(f"\n{title} ({len(options)}):")
    for value, label in options:
        print(f"  {label}   [code: {value}]")


def _run_listing(args, solver) -> int:
    with BrowserSession(headless=not args.headful) as page:
        portal = DistrictCourtPortal(page, solver)
        if args.list_states:
            _print_options("States", portal.list_states())
        elif args.list_districts:
            if not args.state:
                log.error("--list-districts requires --state")
                return 2
            _print_options(f"Districts in {args.state}", portal.list_districts(args.state))
        elif args.list_complexes:
            if not (args.state and args.district):
                log.error("--list-complexes requires --state and --district")
                return 2
            _print_options(
                f"Court complexes in {args.state} > {args.district}",
                portal.list_complexes(args.state, args.district),
            )
    return 0


def _run_search(cfg: RunConfig, solver) -> int:
    cfg.validate()
    results: list[SearchResult] = []  # completed years

    def flush(in_progress: SearchResult | None = None) -> None:
        """Persist all completed results plus any in-progress one to disk.

        Called after every establishment and year, and on interruption, so the
        output file always reflects the latest scraped data.
        """
        write_json(results + ([in_progress] if in_progress else []), cfg.out)

    try:
        with BrowserSession(headless=cfg.headless) as page:
            portal = DistrictCourtPortal(
                page, solver, max_captcha_attempts=cfg.max_captcha_attempts
            )
            for year in cfg.years:
                query = SearchQuery(
                    state=cfg.state, district=cfg.district,
                    court_complex=cfg.court_complex, party_name=cfg.party_name,
                    year=year, status=cfg.status, establishment=cfg.establishment,
                )
                log.info("=== year %s ===", year)
                try:
                    result = portal.search_party(query, on_progress=flush)
                    results.append(result)
                except Exception as e:  # keep going across years
                    log.error("year %s failed: %s", year, e)
                    results.append(SearchResult(query=query, error=str(e)))
                flush()  # persist after each completed year
    except KeyboardInterrupt:
        flush()
        print(f"\nInterrupted; saved {sum(len(r.cases) for r in results)} "
              f"case(s) so far -> {cfg.out}")
        return 130

    out = write_json(results, cfg.out)
    total = sum(len(r.cases) for r in results)
    print(f"\nDone: {total} case(s) across {len(cfg.years)} year(s) -> {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    set_verbose(args.verbose)
    solver = DdddocrSolver()

    if args.list_states or args.list_districts or args.list_complexes:
        return _run_listing(args, solver)

    overrides = {
        "state": args.state, "district": args.district,
        "court_complex": args.court_complex, "party_name": args.party_name,
        "years": args.year, "status": args.status,
        "establishment": args.establishment, "out": args.out,
        "max_captcha_attempts": args.max_captcha_attempts,
        "headless": False if args.headful else None,
    }
    try:
        cfg = build_config(args.config, overrides)
    except Exception as e:
        log.error("config error: %s", e)
        return 2

    try:
        return _run_search(cfg, solver)
    except ValueError as e:
        log.error("%s", e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
