"""Single source of truth for eCourts district-portal URLs and DOM selectors.

If the portal markup changes, this is the only file that should need editing.
All selectors verified against services.ecourts.gov.in/ecourtindia_v6 (casestatus).
"""

# --- URLs ---
BASE_URL = "https://services.ecourts.gov.in/ecourtindia_v6/"
CASE_STATUS_URL = BASE_URL + "?p=casestatus/index"

# --- Cascade dropdowns (shared across all search tabs) ---
STATE = "#sess_state_code"
DISTRICT = "#sess_dist_code"
COURT_COMPLEX = "#court_complex_code"
ESTABLISHMENT = "#court_est_code"

# --- Party Name search tab + form ---
PARTY_TAB = "#partyname-tabMenu"
PARTY_NAME_INPUT = "#petres_name"
PARTY_YEAR_INPUT = "#rgyearP"          # NOTE: registration year is REQUIRED
PARTY_CAPTCHA_INPUT = "#fcaptcha_code"
PARTY_SUBMIT = "button[onclick='submit_party_name();']"

# Case-status radios (name=case_status), shared id scheme per tab
STATUS_RADIOS = {
    "pending": "#radP",
    "disposed": "#radD",
    "both": "#radB",
}

# --- Captcha ---
CAPTCHA_IMAGE = "#captcha_image"
CAPTCHA_REFRESH_JS = "refreshCaptcha()"   # site's own JS refresh (no page reload)

# --- Results ---
RESULTS_TABLE = "#dispTable"
RESULTS_CONTAINER = "#partyname_div"

# --- Error detection ---
INVALID_CAPTCHA_TEXT = "invalid captcha"
NO_RECORD_TEXTS = ("record not found", "no record", "this record not found")

# Browser identity
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
