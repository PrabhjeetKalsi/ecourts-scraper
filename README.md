# eCourts District Court Scraper

Sample video: https://drive.google.com/file/d/12sbrCpAhFkocfDQnwTdDt9Ze4le6uVuz/view?usp=sharing

A configurable Python tool that searches **Indian District Court** case status by
**party name** on the [eCourts services portal](https://services.ecourts.gov.in/ecourtindia_v6/),
auto-solving the site's CAPTCHA and saving results as JSON.

It drives a real headless browser (Playwright) so the portal's own JavaScript handles
the rotating session token, and decodes the captcha with OCR (`ddddocr`) with an
automatic retry loop.

> **Scope:** District Courts only, party-name search. High Courts and judgment search
> are out of scope.
>
> **Please use responsibly.** The portal gates searches with a CAPTCHA by design.
> Keep volume low; the tool rate-limits itself. You are responsible for complying with
> the portal's terms of use.

## Install

```bash
pip install -r requirements.txt
python -m playwright install chromium
```

Requires Python 3.11+ (developed on 3.13).

## Quick start

Every search needs a **state**, **district**, **court complex**, **party name**, and a
**registration year** (the portal requires a year for party-name search).

```bash
# 1. discover valid input values
python -m ecourts_scraper.cli --list-states
python -m ecourts_scraper.cli --list-districts --state Delhi
python -m ecourts_scraper.cli --list-complexes --state Delhi --district Central

# 2. run a search
python -m ecourts_scraper.cli \
    --state Delhi --district Central --court-complex "Rouse Avenue" \
    --party "Kumar" --year 2023 --status both --out output/kumar.json
```

Names are matched case-insensitively as substrings, so `--court-complex "Rouse Avenue"`
works. You can also pass the numeric codes shown by the `--list-*` commands.

## Multiple years

Party-name search is per registration year, so you can search several at once:

```bash
--year 2023          # single year
--year 2020-2023     # inclusive range
--year 2021,2022     # explicit list
```

Results for all years are aggregated into one JSON file.

## Establishments

Some court complexes contain multiple **establishments** (individual courts) and require
picking one. If you don't specify `--establishment`, the tool automatically searches
**every establishment** in the complex and aggregates the results. To restrict to one:

```bash
--establishment "Chief Metropolitan Magistrate"
```

## Config file

Instead of flags, drive a run from YAML/JSON (see [config/example.yaml](config/example.yaml)).
Any CLI flag overrides the matching file value.

```bash
python -m ecourts_scraper.cli --config config/example.yaml
# override a value from the file:
python -m ecourts_scraper.cli --config config/example.yaml --year 2022
```

## Output

JSON, written to `--out` (default `output/results.json`):

```json
{
  "total_cases": 3792,
  "searches": [
    {
      "query": { "state": "Delhi", "district": "New Delhi", "court_complex": "Patiala House",
                 "party_name": "Sharma", "year": 2022, "status": "both", "establishment": null },
      "court_complex_label": "Patiala House Court Complex",
      "count": 3792,
      "error": null,
      "cases": [
        {
          "serial": "90",
          "case_number": "Cr Cases/4924/2022",
          "petitioner": "MANISH SHARMA",
          "respondent": "KRITI GULSHAN AND ORS",
          "establishment": "Chief Metropolitan Magistrate, New Delhi, PHC",
          "cnr": "DLND020111992022",
          "view_ref": "viewHistory(...)",
          "raw_parties": "MANISH SHARMA\nVs\nKRITI GULSHAN AND ORS"
        }
      ]
    }
  ]
}
```

`cnr` is the canonical 16-character Case Number Record id, extracted from each result's
"View" link.

The output file is written **incrementally** — it's flushed to disk after every
establishment and every year, so a long run's results are preserved even if it's
interrupted (Ctrl-C) or an individual establishment fails. A failure in one
establishment is recorded in the `error` field and never discards the others.

## Useful flags

| Flag | Meaning |
|------|---------|
| `--status {pending,disposed,both}` | case status filter (default `both`) |
| `--headful` | show the browser window (default headless) |
| `--max-captcha-attempts N` | captcha retry budget per search (default 10) |
| `-v`, `--verbose` | debug logging |

## How it works

```
cli.py            argument/config parsing, per-year loop, JSON export
config.py         RunConfig: load YAML/JSON, merge CLI overrides, parse year specs
browser.py        Playwright lifecycle + dropdown/modal helpers
captcha.py        ddddocr OCR solver (+ manual fallback)
portals/base.py   captcha solve/submit/retry loop
portals/district.py  cascade -> establishment iteration -> party search -> parse #dispTable
selectors.py      all DOM selectors + URLs (edit here if the portal markup changes)
models.py         SearchQuery / Case / SearchResult dataclasses
```

If the portal changes its markup and things break, the selectors are all centralized in
[ecourts_scraper/selectors.py](ecourts_scraper/selectors.py).

## Tests

```bash
python -m pytest tests/ -q
```

The captcha smoke test decodes the sample images in `samples/` (one is named by its
correct answer to anchor OCR accuracy).

## Limitations

- Captcha OCR is not 100% per attempt; the retry loop handles misses (raise
  `--max-captcha-attempts` on a bad streak).
- A wide party-name search in a busy complex can return thousands of rows and take
  30–60s server-side.
- Only the results **list** is scraped. Full case detail (hearings, orders) can be
  fetched via each case's `view_ref`/`cnr` — not yet implemented.
