"""Leak check: delete every game on or after a cutoff date; features of games
before the cutoff must not move. Run: python model/check_truncation.py"""
import numpy as np
import pandas as pd

from features import build, load

CUT = "2025-07-01"
COLS = ["mbase", "exp_pa", "p_b1", "p_xbh", "p_so", "bat_tbpa", "bat_tbpa_15d", "sp_xbh",
        "sp_bf_per_start", "pen_xbh", "park_xbh", "team_pa_ratio", "bath_xbh"]

hg, pa = load()
full = build((hg, pa))
cut = build((hg[hg.game_date < CUT], pa[pa.game_date < CUT]))
a = full[full.game_date < CUT].set_index(["game_id", "batter_id"])[COLS].sort_index()
b = cut.set_index(["game_id", "batter_id"])[COLS].sort_index()
diff = (a - b).abs().max()
print(diff)
assert (diff < 1e-9).all(), "LEAK: features before the cutoff changed"
print("truncation test passed: features before", CUT, "unchanged")
