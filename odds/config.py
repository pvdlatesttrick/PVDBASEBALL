"""Configuration for odds collection.

=============================================================================
 ADDING A BOOK
=============================================================================
Append a dict to BOOKS. Every selector is a Playwright selector (CSS by default,
or 'text=MLB', 'role=link[name="Player Props"]', XPath via 'xpath=...').

Open the book's player-props page in Chrome, right-click an odds row ->
Inspect, and copy stable class names / data-* attributes into the fields below.

Excluded on purpose: DraftKings and FanDuel (owner's personal accounts - do not
add them here).

=============================================================================
 SESSION COOKIES (only for YOUR OWN account on a book)
=============================================================================
Never paste cookies into this file. Put them in an environment variable named
in the book's `cookie_env`, e.g. in your shell or an untracked .env file:

    export BOOK_EXAMPLE_COOKIE='sessionid=abc123; csrftoken=xyz789'

Copy the value from Chrome DevTools -> Application -> Cookies for the book's
domain. The scraper loads it into the browser context before navigating.
.env and odds/output/ are git-ignored.

=============================================================================
 THE ODDS API KEY (recommended source)
=============================================================================
    export ODDS_API_KEY='your-key'      # free key: https://the-odds-api.com
"""
from __future__ import annotations

import os

# ---------------------------------------------------------------- politeness
# Seconds to wait between page loads on the same book. Keep this generous.
MIN_DELAY_SECONDS = 4.0
# Hard cap on pages per book per run (pagination safety net).
DEFAULT_MAX_PAGES = 10
NAV_TIMEOUT_MS = 30_000
# Respect robots.txt Disallow rules for the configured user agent.
RESPECT_ROBOTS_TXT = True
HEADLESS = True
# Set to a path to use a specific Chrome/Chromium, else Playwright's bundled one.
CHROMIUM_EXECUTABLE = os.environ.get("CHROMIUM_EXECUTABLE") or None

OUTPUT_DIR = os.environ.get("ODDS_OUTPUT_DIR", os.path.join(os.path.dirname(__file__), "output"))

# Text/selectors that mean "you're being challenged or blocked". When any appears
# the book is logged and skipped for this run. Nothing tries to solve or bypass it.
BLOCK_MARKERS = {
    "selectors": [
        "iframe[src*='captcha']",
        "iframe[src*='recaptcha']",
        "iframe[src*='hcaptcha']",
        "iframe[src*='challenges.cloudflare.com']",
        "#challenge-form",
        "#cf-challenge-running",
        "[class*='captcha' i]",
    ],
    "text": [
        "verify you are human",
        "are you a robot",
        "access denied",
        "checking your browser",
        "unusual traffic",
        "not available in your (region|location|state)",
    ],
}

# ---------------------------------------------------------------- books
# Field reference (all optional unless marked):
#   name           (required) label written to source_book
#   enabled        False to skip without deleting
#   start_url      (required) page to open first
#   cookie_env     env var holding 'k=v; k2=v2' for your own logged-in session
#   cookie_domain  domain for those cookies, e.g. '.examplebook.com'
#   nav_steps      clicks to reach MLB player props, in order. Each step is a
#                  selector; the scraper waits for network idle after each.
#                  Skip it if start_url already lands on the props page.
#   ready_selector element that only exists once odds are rendered
#   prop_type      force a prop type when the page lists a single market
#   tabs           optional {prop_type: selector} - click each market tab in turn
#   row_selector   (required) one element per prop row (or per side)
#   fields         selectors relative to the row:
#       label      text containing player and/or market and/or line, parsed by
#                  odds/parsing.py when the specific fields below are missing
#       player, market, line, over, under, event
#       side_odds  for rows that hold ONE side ('Over 1.5 -120'); side and line
#                  are read from label, and over/under rows are merged later
#   group_selector a parent element (e.g. a player card) whose `group_player`
#                  selector names the player for all rows inside it
#   next_page_selector  'Next' button/link; omitted = single page
#   load_more_selector  'Show more' button clicked until it disappears
#   max_pages      cap for pagination / load-more clicks
BOOKS: list[dict] = [
    {
        # Template showing every option. Copy, rename, fill in, set enabled=True.
        "name": "example_book",
        "enabled": False,
        "start_url": "https://www.example-sportsbook.com/sports",
        "cookie_env": "BOOK_EXAMPLE_COOKIE",
        "cookie_domain": ".example-sportsbook.com",
        "nav_steps": ["text=Baseball", "text=MLB", "text=Player Props"],
        "ready_selector": ".prop-row",
        "tabs": {
            "total_bases": "text=Total Bases",
            "hits": "text=Hits",
            "home_runs": "text=Home Runs",
            "rbis": "text=RBIs",
            "pitcher_strikeouts": "text=Strikeouts",
        },
        "row_selector": ".prop-row",
        "fields": {
            "player": ".player-name",
            "line": ".line",
            "over": ".odds-over",
            "under": ".odds-under",
            "event": ".matchup",
        },
        "next_page_selector": "a.next:not(.disabled)",
        "max_pages": 5,
    },
]


def enabled_books(names: list[str] | None = None) -> list[dict]:
    blocked = {"draftkings", "fanduel"}
    books = [b for b in BOOKS if b.get("enabled", True) and b["name"].lower().replace(" ", "") not in blocked]
    if names:
        wanted = {n.lower() for n in names}
        books = [b for b in BOOKS if b["name"].lower() in wanted and b["name"].lower() not in blocked]
    return books
