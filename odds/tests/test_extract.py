"""Offline extraction tests: static HTML fixtures and an Odds API payload."""
from pathlib import Path

from odds.browser_scraper import extract_rows, parse_cookie_string
from odds.run import to_frame
from odds.the_odds_api import parse_event_odds

FIX = Path(__file__).parent / "fixtures"


def test_one_sided_rows_merge():
    html = (FIX / "one_sided.html").read_text()
    grouped = {"name": "g", "group_selector": ".card", "group_player": ".who",
               "row_selector": ".opt", "fields": {"label": ".lbl", "side_odds": ".px"}}
    flat = {"name": "g", "row_selector": ".opt2", "fields": {"label": ".lbl", "side_odds": ".px"}}
    rows = extract_rows(html, grouped) + extract_rows(html, flat)
    df = to_frame(rows).astype(object)
    df = df.where(df.notna(), None)
    got = {(r.player_name, r.prop_type, r.line): (r.over_odds, r.under_odds) for r in df.itertuples()}
    assert got == {
        ("Aaron Judge", "total_bases", 1.5): (-120, -105),
        ("Shohei Ohtani", "home_runs", 0.5): (260, -350),
        ("Mookie Betts", "total_bases", 1.5): (115, None),
    }
    assert list(df["player_name"]) == sorted(df["player_name"], key=str.lower)


def test_cookie_string():
    c = parse_cookie_string("sid=abc; csrftoken=x=y ;bad", ".book.com")
    assert [(x["name"], x["value"]) for x in c] == [("sid", "abc"), ("csrftoken", "x=y")]
    assert all(x["domain"] == ".book.com" for x in c)


def test_odds_api_payload():
    payload = {
        "home_team": "Boston Red Sox", "away_team": "New York Yankees",
        "bookmakers": [{
            "key": "betmgm", "last_update": "2026-06-01T17:00:00Z",
            "markets": [{"key": "batter_total_bases", "outcomes": [
                {"name": "Over", "description": "Aaron Judge", "price": -130, "point": 1.5},
                {"name": "Under", "description": "Aaron Judge", "price": 105, "point": 1.5},
                {"name": "Over", "description": "Aaron Judge", "price": 210, "point": 2.5},
            ]}, {"key": "batter_hits", "outcomes": [
                {"name": "Over", "description": "Aaron Judge", "price": -240, "point": 0.5},
            ]}],
        }],
    }
    rows = parse_event_odds(payload, ["total_bases"])
    got = {(r.line, r.over_odds, r.under_odds) for r in rows}
    assert got == {(1.5, -130, 105), (2.5, 210, None)}
    assert rows[0].event == "New York Yankees @ Boston Red Sox"
    assert rows[0].over_decimal == round(1 + 100 / 130, 4)
