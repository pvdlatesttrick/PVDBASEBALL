"""Odds-text parsing and label normalization.

Pure functions, no network: everything here is unit-tested in odds/tests/.
"""
from __future__ import annotations

import re
from typing import Optional

# ---------------------------------------------------------------- odds formats


def american_to_decimal(american: int) -> float:
    """+150 -> 2.5, -120 -> 1.8333."""
    if american == 0:
        raise ValueError("American odds cannot be 0")
    if american > 0:
        return round(1 + american / 100, 4)
    return round(1 + 100 / abs(american), 4)


def decimal_to_american(dec: float) -> int:
    if dec <= 1:
        raise ValueError("Decimal odds must be > 1")
    if dec >= 2:
        return int(round((dec - 1) * 100))
    return int(round(-100 / (dec - 1)))


def implied_prob(american: int) -> float:
    """No-vig is not removed here; this is the raw implied probability."""
    return 1 / american_to_decimal(american)


_AMERICAN_RE = re.compile(r"(?<![\d.])([+\-−]\s?\d{3,5})(?![\d.])")
_DECIMAL_RE = re.compile(r"(?<![\d+\-])(\d{1,2}\.\d{2,3})(?!\d)")
_EVEN_RE = re.compile(r"\b(even|evs?|pk)\b", re.I)


def parse_odds(text: Optional[str]) -> Optional[int]:
    """Pull one price out of a text blob and return it as American odds.

    Accepts '-115', '+105', '(-115)', 'O 1.5 -120' (the line is not mistaken for
    odds), 'EVEN'/'EV', unicode minus, and decimal '1.91' as a fallback.
    """
    if not text:
        return None
    t = text.replace("−", "-").strip()
    m = _AMERICAN_RE.search(t)
    if m:
        val = int(m.group(1).replace(" ", ""))
        if abs(val) >= 100:
            return val
    if _EVEN_RE.search(t):
        return 100
    m = _DECIMAL_RE.search(t)
    if m:
        dec = float(m.group(1))
        if 1.01 <= dec <= 50:
            return decimal_to_american(dec)
    return None


# ---------------------------------------------------------------- prop labels

# Order matters: more specific patterns first ("hits + runs + rbis" before "hits").
PROP_ALIASES: list[tuple[str, re.Pattern]] = [
    ("hits_runs_rbis", re.compile(r"\bh\s*\+\s*r\s*\+\s*rbi|hits?\s*\+\s*runs?\s*\+\s*rbis?", re.I)),
    ("total_bases", re.compile(r"\btotal\s*bases?\b|\btb\b|\bbases\b", re.I)),
    ("home_runs", re.compile(r"\bhome\s*runs?\b|\bhrs?\b|\bhomers?\b", re.I)),
    ("rbis", re.compile(r"\brbis?\b|\bruns?\s+batted\s+in\b", re.I)),
    ("pitcher_strikeouts", re.compile(r"\b(pitcher\s+)?strikeouts?\b|\bks?\b|\bso\b", re.I)),
    ("stolen_bases", re.compile(r"\bstolen\s*bases?\b|\bsb\b", re.I)),
    ("singles", re.compile(r"\bsingles?\b", re.I)),
    ("doubles", re.compile(r"\bdoubles?\b", re.I)),
    ("runs", re.compile(r"\bruns?(\s+scored)?\b", re.I)),
    ("hits", re.compile(r"\bhits?\b", re.I)),
]

_SIDE_RE = re.compile(r"\b(over|under|o|u)\b\.?", re.I)
_LINE_RE = re.compile(r"(?:\b(?:over|under|o|u)\b\.?\s*)?(\d{1,2}(?:\.\d)?)(?!\d)", re.I)
_LINE_AFTER_SIDE_RE = re.compile(r"\b(?:over|under|o|u)\b\.?\s*(\d{1,2}(?:\.\d)?)", re.I)


def detect_prop_type(text: str, hint: Optional[str] = None) -> Optional[str]:
    """Map site-specific market labels onto canonical prop types.

    hint: a prop type forced by the book config (e.g. a page that only lists total bases).
    """
    if hint:
        return hint
    for name, pat in PROP_ALIASES:
        if pat.search(text or ""):
            # 'Batter strikeouts' are a hitter prop; plain 'strikeouts' default to pitcher.
            if name == "pitcher_strikeouts" and re.search(r"\bbatter\b", text, re.I):
                return "batter_strikeouts"
            return name
    return None


def detect_side(text: str) -> Optional[str]:
    m = _SIDE_RE.search(text or "")
    if not m:
        return None
    return "over" if m.group(1).lower().startswith("o") else "under"


def parse_line(text: str) -> Optional[float]:
    """'O 1.5' -> 1.5, 'Over 0.5 Home Runs' -> 0.5. Prefers a number right after O/U."""
    if not text:
        return None
    t = _AMERICAN_RE.sub(" ", text.replace("−", "-"))  # drop prices so -120 isn't a line
    m = _LINE_AFTER_SIDE_RE.search(t)
    if m:
        return float(m.group(1))
    for m in _LINE_RE.finditer(t):
        val = float(m.group(1))
        if val % 1 == 0.5:  # prop lines are almost always x.5
            return val
    return None


_NOISE_RE = re.compile(
    r"[\(\)\[\]:|]|"  # punctuation
    r"[+\-−]?\d+(?:\.\d+)?|"  # numbers and prices
    r"\b(over|under|o|u|player|props?|total|alt(ernate)?|batter|pitcher|to\s+record|record|"
    r"or\s+more|\d\+|even|ev)\b",
    re.I,
)


def extract_player_name(text: str) -> str:
    """Strip prop words, sides, numbers and prices from a label, leaving the player name.

    'Aaron Judge Over 1.5 Total Bases' -> 'Aaron Judge'
    'Total Bases - Aaron Judge (NYY)' -> 'Aaron Judge'
    """
    t = re.sub(r"\(([A-Z]{2,3})\)", " ", text or "")  # team abbreviations like (NYY)
    for _, pat in PROP_ALIASES:
        t = pat.sub(" ", t)
    t = _NOISE_RE.sub(" ", t)
    t = re.sub(r"\s[-–—/]\s|^\s*[-–—]|[-–—]\s*$", " ", t)
    return clean_player_name(t)


def clean_player_name(name: str) -> str:
    name = re.sub(r"\(([A-Z]{2,3})\)", " ", name or "")  # team abbreviations like (NYY)
    name = re.sub(r"\s+", " ", name).strip(" -–—,")
    # Normalize 'Judge, Aaron' -> 'Aaron Judge'
    if name.count(",") == 1:
        last, first = [p.strip() for p in name.split(",")]
        name = f"{first} {last}"
    return name


def normalize_player_key(name: str) -> str:
    """Join key for matching names across books and to model ids: lowercase, no accents/suffixes."""
    import unicodedata

    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", s, flags=re.I)
    s = re.sub(r"[^a-z ]", "", s.lower())
    return re.sub(r"\s+", " ", s).strip()
