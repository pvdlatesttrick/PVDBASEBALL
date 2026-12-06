import pytest

from odds.parsing import (
    american_to_decimal, decimal_to_american, detect_prop_type, detect_side,
    extract_player_name, normalize_player_key, parse_line, parse_odds,
)


@pytest.mark.parametrize("am,dec", [(150, 2.5), (-120, 1.8333), (100, 2.0), (-100, 2.0), (-250, 1.4)])
def test_american_to_decimal(am, dec):
    assert american_to_decimal(am) == dec


@pytest.mark.parametrize("dec,am", [(2.5, 150), (1.8333, -120), (1.91, -110), (2.0, 100)])
def test_decimal_to_american(dec, am):
    assert decimal_to_american(dec) == am


@pytest.mark.parametrize("text,expected", [
    ("-115", -115), ("+105", 105), ("(-115)", -115), ("O 1.5 -120", -120), ("U 1.5 +100", 100),
    ("−140", -140), ("EVEN", 100), ("Ev", 100), ("1.91", -110), ("2.50", 150),
    ("--", None), ("", None), (None, None), ("O 1.5", None),
])
def test_parse_odds(text, expected):
    assert parse_odds(text) == expected


@pytest.mark.parametrize("text,prop", [
    ("Player X Over 1.5 Hits", "hits"),
    ("Hits: O 1.5", "hits"),
    ("Total Bases", "total_bases"),
    ("Aaron Judge - TB", "total_bases"),
    ("To Hit a Home Run", "home_runs"),
    ("Player HRs", "home_runs"),
    ("RBIs O 0.5", "rbis"),
    ("Strikeouts Thrown", "pitcher_strikeouts"),
    ("Batter Strikeouts", "batter_strikeouts"),
    ("Hits + Runs + RBIs", "hits_runs_rbis"),
    ("H+R+RBI 1.5", "hits_runs_rbis"),
    ("Runs Scored", "runs"),
    ("Moneyline", None),
])
def test_detect_prop_type(text, prop):
    assert detect_prop_type(text) == prop


def test_prop_hint_wins():
    assert detect_prop_type("anything", hint="total_bases") == "total_bases"


@pytest.mark.parametrize("text,line", [
    ("O 1.5", 1.5), ("Over 0.5 Home Runs", 0.5), ("Hits: O 1.5", 1.5), ("U 2.5 -120", 2.5),
    ("O/U 1.5", 1.5), ("Aaron Judge 1.5 Total Bases", 1.5), ("-120", None),
])
def test_parse_line(text, line):
    assert parse_line(text) == line


def test_detect_side():
    assert detect_side("O 1.5") == "over"
    assert detect_side("Under 1.5 Hits") == "under"
    assert detect_side("Aaron Judge") is None


@pytest.mark.parametrize("text,name", [
    ("Aaron Judge Over 1.5 Total Bases", "Aaron Judge"),
    ("Player X Over 1.5 Hits", "X"),
    ("Total Bases - Aaron Judge (NYY)", "Aaron Judge"),
    ("Total Bases: Mookie Betts O 1.5", "Mookie Betts"),
    ("Shohei Ohtani Under 0.5 Home Runs", "Shohei Ohtani"),
    ("Judge, Aaron", "Aaron Judge"),
])
def test_extract_player_name(text, name):
    assert extract_player_name(text) == name


def test_normalize_player_key():
    assert normalize_player_key("Ronald Acuña Jr.") == "ronald acuna"
    assert normalize_player_key("J.D. Martinez") == "jd martinez"
