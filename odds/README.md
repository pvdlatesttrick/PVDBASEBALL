# Hitter prop odds

Collects MLB hitter prop prices (total bases first, plus hits, HR, RBI, runs,
H+R+RBI, strikeouts) into one schema so the TB model can compare its
probability to a real price.

```
player_name, prop_type, line, over_odds, under_odds, timestamp, source_book
(+ over_decimal, under_decimal, event, raw_text)
```

Output: `odds/output/props_<UTC time>.json` and `.csv`, sorted by player
(git-ignored).

## Setup

```
pip install -r odds/requirements.txt
playwright install chromium        # only needed for the browser scraper
```

## Source 1: The Odds API (recommended, free tier)

[The Odds API](https://the-odds-api.com) has `batter_total_bases` and the other
batter markets across many US books. The free key gives 500 credits a month.
Listing events is free; each game costs one credit per market per region, so
total bases only, US region, about 15 games a day is about 15 credits a day.

```
export ODDS_API_KEY=...            # never commit it
python -m odds.run --source api                          # total bases
python -m odds.run --source api --props total_bases hits --max-events 5
python -m odds.run --source api --bookmakers betmgm,williamhill_us
```

## Source 2: config-driven browser scraper

For a book you have access to. Add it to `BOOKS` in `odds/config.py`
(the template entry documents every field): start URL, the clicks to reach
Baseball, MLB, Player Props, market tabs, row and field CSS selectors, and the
next-page or load-more button.

```
export BOOK_EXAMPLE_COOKIE='sessionid=...; csrftoken=...'   # your own account only
python -m odds.run --source scrape --books example_book --props total_bases hits
```

What it does:
- renders JS-heavy pages in headless Chromium and waits for network idle, the
  `ready_selector`, and an actual DOM change after each click;
- parses rows with BeautifulSoup; labels like `Player X Over 1.5 Hits`,
  `Hits: O 1.5`, `Total Bases - Aaron Judge (NYY)` and `Judge, Aaron` all map to
  the same schema, and separate Over/Under rows are merged;
- reads American (`-115`, `(+105)`, `EVEN`) and decimal (`1.91`) prices;
- waits `MIN_DELAY_SECONDS` between page loads and checks robots.txt;
- if a book is down, errors, or shows a CAPTCHA / bot challenge / geo-block, it
  logs the reason and moves on to the next book. It does not solve CAPTCHAs or
  rotate proxies: a book that challenges automation should be replaced by a
  source that allows it.

DraftKings and FanDuel are deliberately not configured (personal accounts).

## Tests

```
python -m pytest odds -q
```

`test_browser.py` drives a local JS-rendered fixture book through nav steps,
tabs, pagination, a CAPTCHA page (skipped) and a dead book (logged).
