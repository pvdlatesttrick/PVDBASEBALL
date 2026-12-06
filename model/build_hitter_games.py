"""Build a per-hitter, per-game dataset from Retrosheet play-by-play.

Source: Chadwick Bureau's Retrosheet mirror on GitHub (raw.githubusercontent.com),
used because statsapi / Savant / retrosheet.org are not reachable from every
environment. Retrosheet data is free to use with attribution:
"The information used here was obtained free of charge from and is copyrighted
by Retrosheet. Interested parties may contact Retrosheet at www.retrosheet.org."

Outputs in data/retrosheet/ (regular season only; regenerated, not committed):
  hitter_games.csv.gz   one row per STARTING batter per game: outcomes + game context
  pitcher_games.csv.gz  one row per pitcher per game: batters faced and TB allowed
  pa.csv.gz             one row per plate appearance (batter, pitcher, hands, outcome)

The starter (`opp_sp_id`) comes from Retrosheet `start` records with fielding
position 1, i.e. the true starting pitcher, never "pitcher of some PA".

Usage:  python model/build_hitter_games.py --seasons 2022 2023 2024 2025
"""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import re
import urllib.request
from collections import defaultdict
from pathlib import Path

BASE = "https://raw.githubusercontent.com/chadwickbureau/retrosheet/master/seasons"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "retrosheet"
CACHE = OUT / "cache"

NON_PA = ("NP", "SB", "CS", "PO", "WP", "PB", "BK", "DI", "OA", "FLE")


def fetch(url: str, dest: Path) -> Path:
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=60) as r:
            dest.write_bytes(r.read())
    return dest


def season_files(year: int) -> tuple[list[Path], list[Path]]:
    team = fetch(f"{BASE}/{year}/TEAM{year}", CACHE / str(year) / f"TEAM{year}")
    events, rosters = [], []
    for row in csv.reader(io.StringIO(team.read_text())):
        code, league = row[0], row[1]
        if code in ("ALS", "NLS"):
            continue
        ev = f"{year}{code}.EV{league}"
        events.append(fetch(f"{BASE}/{year}/{ev}", CACHE / str(year) / ev))
        ros = f"{code}{year}.ROS"
        rosters.append(fetch(f"{BASE}/{year}/{ros}", CACHE / str(year) / ros))
    return events, rosters


def classify(event: str) -> dict | None:
    """Return outcome counts for a PA-ending event, or None if not a PA."""
    main = event.split(".")[0]
    parts = main.split("/")
    code = parts[0]
    mods = parts[1:]
    if code.startswith(NON_PA) or code == "":
        return None
    out = dict(pa=1, ab=1, h=0, b1=0, b2=0, b3=0, hr=0, bb=0, hbp=0, so=0)
    if code.startswith("HP"):
        out.update(ab=0, hbp=1)
    elif code.startswith("HR") or re.match(r"^H(\d|$)", code):
        out.update(h=1, hr=1)
    elif code.startswith("DGR") or re.match(r"^D(\d|$)", code):
        out.update(h=1, b2=1)
    elif re.match(r"^T(\d|$)", code):
        out.update(h=1, b3=1)
    elif re.match(r"^S(\d|$)", code):
        out.update(h=1, b1=1)
    elif code.startswith(("IW", "I")) or re.match(r"^W(\+|$)", code):
        out.update(ab=0, bb=1)
    elif code.startswith("K"):
        out.update(so=1)
    elif code.startswith("C") and not code.startswith("CS"):
        out.update(ab=0)  # catcher interference
    if any(m.startswith(("SH", "SF")) for m in mods):
        out["ab"] = 0
    return out


def parse_season(year: int):
    events, rosters = season_files(year)
    hand: dict[str, tuple[str, str]] = {}
    for ros in rosters:
        for row in csv.reader(io.StringIO(ros.read_text(errors="replace"))):
            if len(row) >= 5:
                hand[row[0]] = (row[3], row[4])  # bats, throws

    hitters, pitchers, pas = [], [], []
    for ev in events:
        game = None
        lines = ev.read_text(errors="replace").splitlines()
        for row in csv.reader(lines + ["id,END"]):
            if not row:
                continue
            kind = row[0]
            if kind == "id":
                if game and game["info"].get("gametype", "regular") == "regular":
                    h, p = finish_game(game, hand, year)
                    hitters += h
                    pitchers += p
                    date = game["info"]["date"].replace("/", "-")
                    for r in game["pas"]:
                        r["game_date"] = date
                        r["bat_team"] = game["info"]["hometeam" if r["bat_team_side"] else "visteam"]
                        r["park_id"] = game["info"].get("site", "")
                    pas += game["pas"]
                game = dict(id=row[1], info={}, starters={}, names={}, sp={},
                            cur_p={}, p_side={}, pas=[], bat=defaultdict(lambda: defaultdict(int)),
                            pit=defaultdict(lambda: defaultdict(int)), last_lookup={})
            elif kind == "info":
                game["info"][row[1]] = row[2]
            elif kind in ("start", "sub"):
                pid, name, side, slot, pos = row[1], row[2], int(row[3]), int(row[4]), int(row[5])
                game["names"][pid] = name
                if kind == "start" and slot > 0:
                    game["starters"][pid] = (side, slot)
                if pos == 1:
                    game["cur_p"][side] = pid
                    game["p_side"][pid] = side
                    if kind == "start":
                        game["sp"][side] = pid
            elif kind == "play":
                side, batter, event = int(row[2]), row[3], row[6]
                res = classify(event)
                if res is None:
                    continue
                pitcher = game["cur_p"].get(1 - side)
                tb = res["b1"] + 2 * res["b2"] + 3 * res["b3"] + 4 * res["hr"]
                for k, v in res.items():
                    game["bat"][batter][k] += v
                    game["pit"][pitcher][k] += v
                game["bat"][batter]["tb"] += tb
                game["pit"][pitcher]["tb"] += tb
                bh = hand.get(batter, ("", ""))[0]
                pt = hand.get(pitcher, ("", ""))[1]
                game["pas"].append(dict(
                    game_id=game["id"], batter_id=batter, pitcher_id=pitcher,
                    bat_team_side=side, bats=bh, p_throws=pt,
                    p_is_starter=int(pitcher == game["sp"].get(1 - side)),
                    b1=res["b1"], xbh=res["b2"] + res["b3"] + res["hr"], tb=tb,
                    so=res["so"], bb=res["bb"] + res["hbp"], ab=res["ab"]))
    return hitters, pitchers, pas


STAT_COLS = ["pa", "ab", "h", "b1", "b2", "b3", "hr", "bb", "hbp", "so", "tb"]


def finish_game(g, hand, year):
    info = g["info"]
    teams = {0: info["visteam"], 1: info["hometeam"]}
    date = info["date"].replace("/", "-")
    hitters = []
    for pid, (side, slot) in g["starters"].items():
        opp_sp = g["sp"].get(1 - side, "")
        stats = g["bat"].get(pid, {})
        row = dict(
            game_id=g["id"], game_date=date, season=year, batter_id=pid,
            batter_name=g["names"].get(pid, ""), team=teams[side], opp=teams[1 - side],
            is_home=side, park_id=info.get("site", ""), lineup_slot=slot,
            bats=hand.get(pid, ("", ""))[0], opp_sp_id=opp_sp,
            opp_sp_throws=hand.get(opp_sp, ("", ""))[1],
            daynight=info.get("daynight", ""), temp=info.get("temp", ""),
            winddir=info.get("winddir", ""), windspeed=info.get("windspeed", ""),
        )
        for c in STAT_COLS:
            row[c] = stats.get(c, 0)
        hitters.append(row)
    pitchers = []
    for pid, stats in g["pit"].items():
        if pid is None:
            continue
        row = dict(game_id=g["id"], game_date=date, season=year, pitcher_id=pid,
                   team=teams.get(g["p_side"].get(pid), ""),
                   is_starter=int(pid in g["sp"].values()),
                   throws=hand.get(pid, ("", ""))[1])
        for c in STAT_COLS:
            row[c] = stats.get(c, 0)
        pitchers.append(row)
    return hitters, pitchers


def write(rows, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    rows.sort(key=lambda r: (r["game_date"], r["game_id"]))
    with gzip.open(path, "wt", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", type=int, nargs="+", default=[2022, 2023, 2024, 2025])
    a = ap.parse_args()
    H, P, A = [], [], []
    for y in a.seasons:
        h, p, pa = parse_season(y)
        print(f"{y}: {len(h)} hitter-games, {len(p)} pitcher-games, {len(pa)} PAs")
        H += h
        P += p
        A += pa
    write(H, OUT / "hitter_games.csv.gz")
    write(P, OUT / "pitcher_games.csv.gz")
    write(A, OUT / "pa.csv.gz")


if __name__ == "__main__":
    main()
