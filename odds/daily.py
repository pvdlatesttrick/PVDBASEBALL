"""Scheduled PropLine snapshot: log MLB batter total bases lines through the season.

Meant to run hourly from launchd on the Mac (odds/install_mac_job.sh). Each run:
  1. lists MLB events (1 request);
  2. if no game starts in the next WINDOW_HOURS, logs "no games" and exits
     (so the off-season costs one request per run and writes nothing);
  3. otherwise pulls every game's props in one bulk call (1 request) and writes
     <history>/<YYYY-MM-DD ET>/propline_<HHMM>Z.csv.gz
  4. appends one status line to <history>/runs.jsonl.

Hourly snapshots give opening-ish (morning) and near-closing (last run before
first pitch) prices. Join to the model on (commence date, player_id = MLBAM).

Settings (environment or the repo's untracked .env):
  PROPLINE_API_KEY      required, free key from https://prop-line.com
  ODDS_HISTORY_DIR      default odds/history (git-ignored)
  PROPLINE_BOOKMAKERS   default: all books PropLine returns on the free key
  PROPLINE_PROPS        default: total_bases (comma separated, e.g. total_bases,hits)
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ET = ZoneInfo("America/New_York")
WINDOW_HOURS = 30

log = logging.getLogger("odds.daily")


def load_dotenv(path: str) -> None:
    """Minimal .env reader: KEY=value lines, existing environment wins."""
    if not os.path.exists(path):
        return
    for line in open(path):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip().removeprefix("export ").strip()
        os.environ.setdefault(k, v.strip().strip("'\""))


def _parse_time(s: str) -> datetime | None:
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def upcoming(events: list[dict], now: datetime, hours: float = WINDOW_HOURS) -> list[dict]:
    out = []
    for e in events:
        t = _parse_time(e.get("commence_time", ""))
        if t and now - timedelta(minutes=10) <= t <= now + timedelta(hours=hours):
            out.append(e)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="list upcoming games only, no odds call")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    load_dotenv(os.path.join(REPO, ".env"))
    from . import propline
    from .run import to_frame

    hist = os.path.expanduser(os.environ.get("ODDS_HISTORY_DIR") or os.path.join(REPO, "odds", "history"))
    os.makedirs(hist, exist_ok=True)
    props = [p.strip() for p in os.environ.get("PROPLINE_PROPS", "total_bases").split(",") if p.strip()]
    books = os.environ.get("PROPLINE_BOOKMAKERS") or None
    now = datetime.now(timezone.utc)
    status: dict = {"run_at": now.replace(microsecond=0).isoformat(), "props": props}

    try:
        api_key = os.environ.get("PROPLINE_API_KEY")
        if not api_key:
            raise RuntimeError("PROPLINE_API_KEY is not set (put it in the repo's .env)")
        events = propline.list_events(api_key)
        games = upcoming(events, now)
        status["games"] = len(games)
        if not games:
            log.info("No MLB games in the next %d hours; nothing to log.", WINDOW_HOURS)
            status["result"] = "no_games"
        elif args.dry_run:
            for g in games:
                log.info("%s  %s @ %s  pk=%s", g.get("commence_time"), g.get("away_team"),
                         g.get("home_team"), g.get("mlb_game_pk"))
            status["result"] = "dry_run"
        else:
            rows = propline.fetch_props(props, bookmakers=books, api_key=api_key, events=events)
            df = to_frame(rows)
            day = now.astimezone(ET).strftime("%Y-%m-%d")
            out_dir = os.path.join(hist, day)
            os.makedirs(out_dir, exist_ok=True)
            path = os.path.join(out_dir, f"propline_{now.strftime('%H%M')}Z.csv.gz")
            df.to_csv(path, index=False, compression="gzip")
            tb15 = df[(df.prop_type == "total_bases") & (df.line == 1.5)] if len(df) else df
            status.update(result="ok", rows=len(df), tb_1_5_players=int(tb15.player_name.nunique()) if len(df) else 0,
                          books=sorted(df.source_book.unique().tolist()) if len(df) else [], file=path)
            log.info("%d rows (%d hitters at TB 1.5) -> %s", len(df), status["tb_1_5_players"], path)
    except Exception as exc:  # keep the schedule alive; the status line records the failure
        status.update(result="error", error=str(exc)[:500])
        log.error("PropLine snapshot failed: %s", exc)

    with open(os.path.join(hist, "runs.jsonl"), "a") as fh:
        fh.write(json.dumps(status) + "\n")
    return 0 if status.get("result") in ("ok", "no_games", "dry_run") else 1


if __name__ == "__main__":
    sys.exit(main())
