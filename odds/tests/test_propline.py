import gzip
import json
from datetime import datetime, timedelta, timezone

import pandas as pd

from odds import daily, propline
from odds.run import to_frame

NOW = datetime(2027, 4, 10, 15, 0, tzinfo=timezone.utc)


def payload():
    upd = "2027-04-10T14:50:00Z"
    return [{
        "id": "210405", "home_team": "Cincinnati Reds", "away_team": "Los Angeles Dodgers",
        "commence_time": "2027-04-10T22:40:00Z",
        "bookmakers": [
            {"key": "draftkings", "markets": [{"key": "batter_total_bases", "last_update": upd, "outcomes": [
                {"name": "Over", "description": "Shohei Ohtani", "price": 107, "point": 1.5,
                 "player_id": "mlb:660271", "line_type": "main", "last_seen_at": upd},
                {"name": "Under", "description": "Shohei Ohtani", "price": -140, "point": 1.5,
                 "player_id": "mlb:660271", "line_type": "main", "last_seen_at": upd},
                {"name": "Over", "description": "Stale Guy", "price": 150, "point": 1.5,
                 "player_id": "mlb:1", "line_type": "main", "last_seen_at": "2027-04-10T10:00:00Z"},
                {"name": "2+ Total Bases", "description": "Shohei Ohtani", "price": 105,
                 "point": None, "player_id": "mlb:660271"},
            ]}, {"key": "batter_hits", "last_update": upd, "outcomes": [
                {"name": "Over", "description": "Shohei Ohtani", "price": -250, "point": 0.5}]}]},
            {"key": "betmgm", "markets": [{"key": "batter_total_bases", "last_update": upd, "outcomes": [
                {"name": "Over", "description": "Shohei Ohtani", "price": 100, "point": 1.5,
                 "player_id": "mlb:660271", "line_type": "main"}]}]},
        ],
    }]


def test_parse_odds_main_milestone_and_stale():
    rows = propline.parse_odds(payload(), ["total_bases"], {"210405": 824094})
    df = to_frame(rows)
    assert "Stale Guy" not in set(df.player_name)
    main = df[(df.source_book == "draftkings") & (df.line_type == "main")].iloc[0]
    assert (main.over_odds, main.under_odds, main.player_id, main.mlb_game_pk) == (107, -140, "660271", "824094")
    ms = df[df.line_type == "milestone"].iloc[0]
    assert ms.line == 1.5 and ms.over_odds == 105 and pd.isna(ms.under_odds)
    assert set(df.source_book) == {"draftkings", "betmgm"}
    assert set(df.prop_type) == {"total_bases"}


def test_upcoming_window():
    ev = [{"commence_time": (NOW + timedelta(hours=h)).isoformat()} for h in (-2, 1, 40)]
    assert len(daily.upcoming(ev, NOW)) == 1


def _run(monkeypatch, tmp_path, events):
    monkeypatch.setenv("PROPLINE_API_KEY", "test")
    monkeypatch.setenv("ODDS_HISTORY_DIR", str(tmp_path))
    monkeypatch.setattr(daily, "REPO", str(tmp_path))  # no real .env
    monkeypatch.setattr(propline, "list_events", lambda key: events)
    monkeypatch.setattr(propline, "_get", lambda path, params, key: (payload(), {}))
    class FixedDT(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW
    monkeypatch.setattr(daily, "datetime", FixedDT)
    rc = daily.main([])
    runs = [json.loads(l) for l in open(tmp_path / "runs.jsonl")]
    return rc, runs[-1]


def test_daily_no_games_writes_nothing(monkeypatch, tmp_path):
    rc, st = _run(monkeypatch, tmp_path, [])
    assert rc == 0 and st["result"] == "no_games"
    assert [p.name for p in tmp_path.iterdir()] == ["runs.jsonl"]


def test_daily_snapshot(monkeypatch, tmp_path):
    ev = [{"id": "210405", "commence_time": "2027-04-10T22:40:00Z", "mlb_game_pk": 824094}]
    rc, st = _run(monkeypatch, tmp_path, ev)
    assert rc == 0 and st["result"] == "ok" and st["tb_1_5_players"] == 1
    assert st["file"].endswith("2027-04-10/propline_1500Z.csv.gz")
    df = pd.read_csv(st["file"])
    assert len(df) == 3 and set(df.player_id.astype(str)) == {"660271"}
