"""CLI: collect hitter prop odds and write JSON + CSV sorted by player.

Examples
  python -m odds.run --source api                      # total bases via The Odds API
  python -m odds.run --source api --props total_bases hits home_runs rbis
  python -m odds.run --source propline                 # total bases via PropLine
  python -m odds.run --source scrape --books my_book   # config.py books
  python -m odds.run --source all
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timezone

import pandas as pd

from . import config
from .parsing import normalize_player_key
from .schema import COLUMNS, PROP_TYPES, PropOdds

log = logging.getLogger("odds")


def to_frame(rows: list[PropOdds]) -> pd.DataFrame:
    df = pd.DataFrame([r.to_dict() for r in rows], columns=COLUMNS)
    if df.empty:
        return df
    # Merge one-sided rows (separate Over and Under rows) into one record per book/player/prop/line.
    df["_key"] = df["player_name"].map(normalize_player_key)
    keys = ["source_book", "_key", "prop_type", "line", "line_type"]
    rest = [c for c in COLUMNS if c not in keys]
    df = df.groupby(keys, as_index=False, sort=False, dropna=False).agg({c: "first" for c in rest})
    df = df.sort_values(["_key", "prop_type", "line", "source_book"]).drop(columns="_key")
    for c in ("over_odds", "under_odds"):
        df[c] = df[c].astype("Int64")
    return df[COLUMNS].reset_index(drop=True)


def write_outputs(df: pd.DataFrame, out_dir: str, stem: str) -> tuple[str, str]:
    os.makedirs(out_dir, exist_ok=True)
    csv_path = os.path.join(out_dir, f"{stem}.csv")
    json_path = os.path.join(out_dir, f"{stem}.json")
    df.to_csv(csv_path, index=False)
    records = json.loads(df.to_json(orient="records"))
    with open(json_path, "w") as fh:
        json.dump(records, fh, indent=2)
    return json_path, csv_path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", choices=["api", "propline", "scrape", "all"], default="api")
    ap.add_argument("--props", nargs="+", default=["total_bases"], choices=PROP_TYPES)
    ap.add_argument("--books", nargs="*", help="config.py book names (default: all enabled)")
    ap.add_argument("--bookmakers", help="Odds API / PropLine bookmaker keys, comma separated")
    ap.add_argument("--max-events", type=int, help="Odds API: limit events to save credits")
    ap.add_argument("--out-dir", default=config.OUTPUT_DIR)
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    rows: list[PropOdds] = []
    status: dict[str, str] = {}
    if args.source in ("api", "all"):
        from .the_odds_api import fetch_props
        try:
            got = fetch_props(args.props, bookmakers=args.bookmakers, max_events=args.max_events)
            rows += got
            status["the_odds_api"] = f"ok: {len(got)} rows"
        except Exception as exc:
            status["the_odds_api"] = f"error: {exc}"
            log.error("the_odds_api failed: %s", exc)
    if args.source in ("propline", "all"):
        from .propline import fetch_props as propline_fetch
        try:
            got = propline_fetch(args.props, bookmakers=args.bookmakers)
            rows += got
            status["propline"] = f"ok: {len(got)} rows"
        except Exception as exc:
            status["propline"] = f"error: {exc}"
            log.error("propline failed: %s", exc)
    if args.source in ("scrape", "all"):
        from .browser_scraper import run_books
        books = config.enabled_books(args.books)
        if not books:
            log.warning("No enabled books in odds/config.py")
        got, st = run_books(books)
        rows += [r for r in got if r.prop_type in args.props]
        status.update(st)

    df = to_frame(rows)
    stem = "props_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    json_path, csv_path = write_outputs(df, args.out_dir, stem)
    for name, st in status.items():
        log.info("%-20s %s", name, st)
    log.info("%d rows -> %s, %s", len(df), json_path, csv_path)
    return 0 if len(df) or not status else 1


if __name__ == "__main__":
    sys.exit(main())
