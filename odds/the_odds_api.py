"""The Odds API (https://the-odds-api.com) client for MLB batter props.

Free tier: 500 credits/month. The events list is free; each event-odds call costs
(number of markets) x (number of regions) credits. One market (total bases), US
region, ~15 games a day is ~15 credits/day, roughly a month of daily pulls in
season on the free key. Remaining credits are logged after every call.

Key: export ODDS_API_KEY=... (never commit it).
"""
from __future__ import annotations

import json
import logging
import os
import time
import urllib.parse
import urllib.request
from typing import Iterable, Optional

from .parsing import american_to_decimal
from .schema import PropOdds, utc_now

log = logging.getLogger("odds.api")

BASE = "https://api.the-odds-api.com/v4"
SPORT = "baseball_mlb"

# canonical prop_type -> The Odds API market key
MARKETS = {
    "total_bases": "batter_total_bases",
    "hits": "batter_hits",
    "home_runs": "batter_home_runs",
    "rbis": "batter_rbis",
    "runs": "batter_runs_scored",
    "hits_runs_rbis": "batter_hits_runs_rbis",
    "singles": "batter_singles",
    "doubles": "batter_doubles",
    "stolen_bases": "batter_stolen_bases",
    "batter_strikeouts": "batter_strikeouts",
    "pitcher_strikeouts": "pitcher_strikeouts",
}
MARKET_TO_PROP = {v: k for k, v in MARKETS.items()}


def _get(path: str, params: dict) -> tuple[object, dict]:
    url = f"{BASE}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.loads(resp.read().decode())
        headers = {k.lower(): v for k, v in resp.headers.items()}
    if "x-requests-remaining" in headers:
        log.info("Odds API credits: used %s, remaining %s",
                 headers.get("x-requests-used"), headers.get("x-requests-remaining"))
    return body, headers


def list_events(api_key: str) -> list[dict]:
    """Upcoming MLB events. Costs 0 credits."""
    body, _ = _get(f"/sports/{SPORT}/events", {"apiKey": api_key})
    return body  # type: ignore[return-value]


def parse_event_odds(payload: dict, prop_types: Optional[Iterable[str]] = None) -> list[PropOdds]:
    """Convert one /events/{id}/odds response into PropOdds rows (one per book/player/line)."""
    wanted = set(prop_types) if prop_types else None
    event = f"{payload.get('away_team', '')} @ {payload.get('home_team', '')}".strip(" @")
    merged: dict[tuple, PropOdds] = {}
    for bk in payload.get("bookmakers", []):
        book = bk.get("key", "")
        ts = bk.get("last_update") or utc_now()
        for mkt in bk.get("markets", []):
            prop = MARKET_TO_PROP.get(mkt.get("key", ""))
            if not prop or (wanted and prop not in wanted):
                continue
            for oc in mkt.get("outcomes", []):
                player = oc.get("description") or ""
                side = (oc.get("name") or "").lower()
                line = oc.get("point")
                price = oc.get("price")
                if not player or line is None or price is None or side not in ("over", "under", "yes"):
                    continue
                key = (book, player, prop, float(line))
                rec = merged.setdefault(
                    key,
                    PropOdds(player_name=player, prop_type=prop, line=float(line),
                             timestamp=ts, source_book=book, event=event),
                )
                price = int(price)
                if side in ("over", "yes"):
                    rec.over_odds, rec.over_decimal = price, american_to_decimal(price)
                else:
                    rec.under_odds, rec.under_decimal = price, american_to_decimal(price)
    return list(merged.values())


def fetch_props(
    prop_types: Iterable[str] = ("total_bases",),
    regions: str = "us",
    bookmakers: Optional[str] = None,
    max_events: Optional[int] = None,
    api_key: Optional[str] = None,
    delay_seconds: float = 1.0,
) -> list[PropOdds]:
    api_key = api_key or os.environ.get("ODDS_API_KEY")
    if not api_key:
        raise RuntimeError("Set ODDS_API_KEY (free key at https://the-odds-api.com)")
    prop_types = list(prop_types)
    markets = ",".join(MARKETS[p] for p in prop_types)
    events = list_events(api_key)
    if max_events:
        events = events[:max_events]
    cost = len(events) * len(prop_types) * len(regions.split(","))
    log.info("Odds API: %d events x %d markets -> up to %d credits", len(events), len(prop_types), cost)

    rows: list[PropOdds] = []
    for ev in events:
        params = {"apiKey": api_key, "regions": regions, "markets": markets, "oddsFormat": "american"}
        if bookmakers:
            params["bookmakers"] = bookmakers
            params.pop("regions")
        try:
            payload, _ = _get(f"/sports/{SPORT}/events/{ev['id']}/odds", params)
            rows.extend(parse_event_odds(payload, prop_types))  # type: ignore[arg-type]
        except Exception as exc:
            log.error("Odds API event %s failed: %s", ev.get("id"), exc)
        time.sleep(delay_seconds)
    return rows
