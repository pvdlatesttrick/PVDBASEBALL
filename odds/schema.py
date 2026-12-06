"""Unified prop-odds record shared by every source."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Optional

# Canonical prop types. total_bases is the one the TB model prices.
PROP_TYPES = (
    "total_bases",
    "hits",
    "home_runs",
    "rbis",
    "runs",
    "hits_runs_rbis",
    "singles",
    "doubles",
    "stolen_bases",
    "batter_strikeouts",
    "pitcher_strikeouts",
)

# Columns written to CSV/JSON, in this order. The first seven are the required schema.
COLUMNS = [
    "player_name",
    "prop_type",
    "line",
    "over_odds",
    "under_odds",
    "timestamp",
    "source_book",
    "over_decimal",
    "under_decimal",
    "event",
    "raw_text",
    # Join keys, filled by API sources that expose them (PropLine).
    "player_id",  # MLBAM id as a string, e.g. "592450"
    "line_type",  # main | alternate | milestone
    "mlb_game_pk",
    "commence_time",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class PropOdds:
    player_name: str
    prop_type: str
    line: float
    over_odds: Optional[int] = None  # American odds, e.g. -120 / +105
    under_odds: Optional[int] = None
    timestamp: str = field(default_factory=utc_now)
    source_book: str = ""
    over_decimal: Optional[float] = None
    under_decimal: Optional[float] = None
    event: str = ""  # e.g. "NYY @ BOS" when the source exposes it
    raw_text: str = ""  # original scraped text, kept for auditing the parser
    player_id: str = ""
    line_type: str = ""
    mlb_game_pk: str = ""
    commence_time: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        return {k: d[k] for k in COLUMNS}
