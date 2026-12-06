"""PropLine (https://prop-line.com) client for MLB batter props.

Free key: 1,000 requests a day. FanDuel, DraftKings and BetMGM are on the free
plan (Caesars, bet365 and Circa are not). Odds history and closing lines are
paid, so the free key is only useful for logging lines going forward: run it
on a schedule (see odds/daily.py) and the snapshots become the history.

One snapshot costs 2 requests: the events list (for mlb_game_pk) and one bulk
odds call that returns every game. Hourly snapshots all day are ~30 requests.

The response layout matches The Odds API (bookmakers -> markets -> outcomes),
plus `player_id` ("mlb:592450", MLBAM) and `line_type` on prop outcomes.
Milestone outcomes ("2+ Total Bases", no point) are stored as Over (N - 0.5)
with line_type "milestone".

Key: PROPLINE_API_KEY in the environment or the repo's untracked .env.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Iterable, Optional

from .parsing import american_to_decimal
from .schema import PropOdds, utc_now
from .the_odds_api import MARKETS, MARKET_TO_PROP

log = logging.getLogger("odds.propline")

BASE = "https://api.prop-line.com/v1"
SPORT = "baseball_mlb"
MILESTONE = re.compile(r"^\s*(\d+)\s*\+")


class QuotaError(RuntimeError):
    pass


def _get(path: str, params: dict, api_key: str, retries: int = 2) -> tuple[object, dict]:
    url = f"{BASE}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Accept": "application/json", "X-API-Key": api_key})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = json.loads(resp.read().decode())
                headers = {k.lower(): v for k, v in resp.headers.items()}
            if "x-daily-remaining" in headers:
                log.info("PropLine quota: used %s, remaining %s today",
                         headers.get("x-daily-used"), headers.get("x-daily-remaining"))
            return body, headers
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                raise RuntimeError("PropLine rejected the key (401). Check PROPLINE_API_KEY.") from exc
            if exc.code in (429, 503) and attempt < retries:
                wait = min(float(exc.headers.get("Retry-After") or 2), 30.0)
                body = exc.read().decode(errors="replace")
                if exc.code == 429 and "burst" not in body:
                    raise QuotaError(f"PropLine daily quota hit: {body[:200]}") from exc
                time.sleep(wait)
                continue
            raise
    raise RuntimeError("unreachable")


def list_events(api_key: str) -> list[dict]:
    body, _ = _get(f"/sports/{SPORT}/events", {}, api_key)
    return body if isinstance(body, list) else []  # type: ignore[return-value]


def _player_id(raw: Optional[str]) -> str:
    if not raw:
        return ""
    return str(raw).split(":", 1)[1] if str(raw).startswith("mlb:") else ""


def parse_odds(payload: Iterable[dict], prop_types: Optional[Iterable[str]] = None,
               game_pks: Optional[dict] = None) -> list[PropOdds]:
    """Convert a bulk /odds response (list of events) into PropOdds rows."""
    wanted = set(prop_types) if prop_types else None
    game_pks = game_pks or {}
    merged: dict[tuple, PropOdds] = {}
    for ev in payload:
        event = f"{ev.get('away_team', '')} @ {ev.get('home_team', '')}".strip(" @")
        pk = ev.get("mlb_game_pk") or game_pks.get(str(ev.get("id")), "")
        for bk in ev.get("bookmakers", []):
            book = bk.get("key", "")
            for mkt in bk.get("markets", []):
                prop = MARKET_TO_PROP.get(mkt.get("key", ""))
                if not prop or (wanted and prop not in wanted):
                    continue
                ts = mkt.get("last_update") or bk.get("last_update") or utc_now()
                for oc in mkt.get("outcomes", []):
                    # PropLine: an outcome not seen in the market's latest delivery is stale.
                    seen = oc.get("last_seen_at")
                    if seen and mkt.get("last_update") and seen < mkt["last_update"]:
                        continue
                    player = oc.get("description") or ""
                    name = oc.get("name") or ""
                    side = name.lower()
                    line = oc.get("point")
                    line_type = oc.get("line_type") or ""
                    m = MILESTONE.match(name)
                    if line is None and m:
                        line, side, line_type = int(m.group(1)) - 0.5, "over", "milestone"
                    price = oc.get("price")
                    if not player or line is None or price is None or side not in ("over", "under", "yes"):
                        continue
                    key = (book, player, prop, float(line), line_type)
                    rec = merged.setdefault(key, PropOdds(
                        player_name=player, prop_type=prop, line=float(line), timestamp=ts,
                        source_book=book, event=event, player_id=_player_id(oc.get("player_id")),
                        line_type=line_type, mlb_game_pk=str(pk or ""),
                        commence_time=ev.get("commence_time", "")))
                    price = int(price)
                    if side in ("over", "yes"):
                        rec.over_odds, rec.over_decimal = price, american_to_decimal(price)
                    else:
                        rec.under_odds, rec.under_decimal = price, american_to_decimal(price)
    return list(merged.values())


def fetch_props(
    prop_types: Iterable[str] = ("total_bases",),
    bookmakers: Optional[str] = None,
    api_key: Optional[str] = None,
    events: Optional[list[dict]] = None,
) -> list[PropOdds]:
    api_key = api_key or os.environ.get("PROPLINE_API_KEY")
    if not api_key:
        raise RuntimeError("Set PROPLINE_API_KEY (free key at https://prop-line.com)")
    prop_types = list(prop_types)
    if events is None:
        events = list_events(api_key)
    pks = {str(e.get("id")): e.get("mlb_game_pk") or "" for e in events}
    params = {"markets": ",".join(MARKETS[p] for p in prop_types), "oddsFormat": "american"}
    if bookmakers:
        params["bookmakers"] = bookmakers
    payload, _ = _get(f"/sports/{SPORT}/odds", params, api_key)
    return parse_odds(payload if isinstance(payload, list) else [], prop_types, pks)  # type: ignore[arg-type]
