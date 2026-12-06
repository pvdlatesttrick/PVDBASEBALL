#!/usr/bin/env python3
"""Build one row per hitter per game (2024-2025 by default) for the over-1.5-total-bases model.

INPUTS (all already on PVD's machine in ~/Coding/baseball-model):
  statcast_data/statcast_{YEAR}.parquet  pitch-level Statcast, one row per pitch (pull_statcast.py)
  data/weather.parquet                   Open-Meteo game-day weather per park (pull_weather.py)
  data/weather_parks.parquet             park elevation
  data/lb_expected_bat.parquet           Savant expected-stats leaderboard, hitters (names + season xSLG)
  data/lb_expected_pit.parquet           Savant expected-stats leaderboard, pitchers

USAGE
  pip install pandas pyarrow
  python3 pipeline/build_hitter_games.py --src ~/Coding/baseball-model --years 2024 2025 \
      --out data/hitter_games.csv.gz

OUTPUT: one row per (game_pk, batter), regular season only unless --include-postseason.
Columns are grouped by prefix; see pipeline/README.md for the full dictionary.
  - keys / context: known before first pitch (except where marked GUESS in the README)
  - outcome columns (pa, ab, h, b1, b2, b3, hr, bb, hbp, so, tb, tb2plus, pa_vs_sp): the game itself.
    NEVER use these as features for the same row.
  - h_*, sp_*, opp_pen_*, team_*, park_*: built ONLY from games on dates strictly before game_date.

Leakage rule from baseball-model/CLAUDE.md: Statcast files are stored newest pitch first, so every
"first"/"starter" lookup here sorts explicitly by (at_bat_number, pitch_number). Never groupby().first().
"""
from __future__ import annotations

import argparse
import os
import sys

import numpy as np
import pandas as pd

TEAM_FIX = {"AZ": "ARI"}  # Statcast -> repo convention (repo uses ARI)

HIT_TB = {"single": 1, "double": 2, "triple": 3, "home_run": 4}
NOT_AB = {"walk", "intent_walk", "hit_by_pitch", "sac_fly", "sac_bunt", "sac_fly_double_play",
          "sac_bunt_double_play", "catcher_interf"}
SO_EV = {"strikeout", "strikeout_double_play"}
BB_EV = {"walk", "intent_walk"}

PITCH_COLS = ["game_date", "game_pk", "game_type", "at_bat_number", "pitch_number", "inning_topbot",
              "home_team", "away_team", "pitcher", "batter", "player_name", "p_throws", "stand",
              "events", "bb_type", "launch_speed", "launch_speed_angle",
              "estimated_slg_using_speedangle", "estimated_woba_using_speedangle", "woba_value",
              "woba_denom", "pitcher_days_since_prev_game", "batter_days_since_prev_game"]

WINDOWS = (30, 365)


# --------------------------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------------------------
def load_pitches(src: str, years: list[int], include_post: bool, cutoff: str | None) -> pd.DataFrame:
    frames = []
    for y in years:
        p = os.path.join(src, "statcast_data", f"statcast_{y}.parquet")
        df = pd.read_parquet(p, columns=PITCH_COLS)
        frames.append(df)
    s = pd.concat(frames, ignore_index=True)
    # Parquet may carry nullable Int/Float dtypes; plain float64 makes comparisons NA-safe.
    for c in ("launch_speed", "launch_speed_angle", "estimated_slg_using_speedangle",
              "estimated_woba_using_speedangle", "woba_value", "woba_denom",
              "pitcher_days_since_prev_game", "batter_days_since_prev_game"):
        s[c] = pd.to_numeric(s[c], errors="coerce").astype("float64")
    for c in ("game_pk", "at_bat_number", "pitch_number", "pitcher", "batter"):
        s[c] = s[c].astype("int64")
    for c in ("game_type", "inning_topbot", "home_team", "away_team", "player_name", "p_throws",
              "stand", "events", "bb_type"):
        s[c] = s[c].astype(object).where(s[c].notna(), None)
    s["game_date"] = pd.to_datetime(s["game_date"]).dt.normalize()
    keep = s["game_type"].eq("R")
    if include_post:
        keep |= s["game_type"].isin(["F", "D", "L", "W"])
    s = s[keep]
    if cutoff:  # used by the leak test: pretend data stops before this date
        s = s[s["game_date"] < pd.Timestamp(cutoff)]
    for c in ("home_team", "away_team"):
        s[c] = s[c].replace(TEAM_FIX)
    top = s["inning_topbot"].eq("Top")
    s["bat_team"] = np.where(top, s["away_team"], s["home_team"])
    s["fld_team"] = np.where(top, s["home_team"], s["away_team"])
    s["season"] = s["game_date"].dt.year
    # Explicit chronological order. The files are stored newest-first.
    return s.sort_values(["game_pk", "at_bat_number", "pitch_number"], kind="mergesort").reset_index(drop=True)


def park_id(home_team: pd.Series, season: pd.Series) -> pd.Series:
    """Home team, except where a team changed ballparks between seasons.
    2024 OAK = Oakland Coliseum, 2025 ATH = Sutter Health Park (Sacramento) -> already distinct.
    TB: 2024 Tropicana Field (dome), 2025 Steinbrenner Field (open air) -> TB_STB for 2025."""
    pid = home_team.astype(str).copy()
    pid[(home_team == "TB") & (season == 2025)] = "TB_STB"
    return pid


# --------------------------------------------------------------------------------------------
# Plate appearances and per-game outcomes
# --------------------------------------------------------------------------------------------
def plate_appearances(s: pd.DataFrame) -> pd.DataFrame:
    pa = s[s["events"].notna() & s["events"].ne("truncated_pa")].copy()
    ev = pa["events"]
    pa["tb"] = ev.map(HIT_TB).fillna(0).astype(int)
    pa["is_ab"] = (~ev.isin(NOT_AB)).astype(int)
    pa["is_h"] = ev.isin(HIT_TB.keys()).astype(int)
    pa["b1"] = ev.eq("single").astype(int)
    pa["b2"] = ev.eq("double").astype(int)
    pa["b3"] = ev.eq("triple").astype(int)
    pa["hr"] = ev.eq("home_run").astype(int)
    pa["bb"] = ev.isin(BB_EV).astype(int)
    pa["hbp"] = ev.eq("hit_by_pitch").astype(int)
    pa["so"] = ev.isin(SO_EV).astype(int)
    pa["bip"] = pa["bb_type"].notna().astype(int)
    pa["barrel"] = (pa["launch_speed_angle"] == 6).astype(int)
    pa["hard"] = ((pa["bip"] == 1) & (pa["launch_speed"] >= 95)).astype(int)
    pa["ev_n"] = ((pa["bip"] == 1) & pa["launch_speed"].notna()).astype(int)
    pa["ev_sum"] = np.where(pa["ev_n"] == 1, pa["launch_speed"], 0.0)
    # Expected SLG numerator over at-bats: Savant estimate on batted balls, 0 on strikeouts,
    # actual TB on the rare AB with no estimate (e.g. bunts / missing tracking).
    est_slg = pa["estimated_slg_using_speedangle"]
    pa["xslg_num"] = np.where(pa["is_ab"] == 0, 0.0,
                              np.where(est_slg.notna() & (pa["bip"] == 1), est_slg, pa["tb"]))
    est_woba = pa["estimated_woba_using_speedangle"]
    pa["xwoba_num"] = np.where(est_woba.notna() & (pa["bip"] == 1), est_woba,
                               pa["woba_value"].fillna(0.0))
    pa["xwoba_den"] = pa["woba_denom"].fillna(0.0)
    pa["n_pa"] = 1
    return pa


STAT_COLS = ["n_pa", "is_ab", "is_h", "tb", "hr", "so", "bb", "bip", "barrel", "hard",
             "ev_n", "ev_sum", "xslg_num", "xwoba_num", "xwoba_den"]


def starters(s: pd.DataFrame) -> pd.DataFrame:
    """Starting pitcher of each fielding team = pitcher of that team's first pitch (chronological)."""
    first = s.drop_duplicates(["game_pk", "fld_team"], keep="first")  # s is sorted chronologically
    out = first[["game_pk", "fld_team", "pitcher", "player_name", "p_throws",
                 "pitcher_days_since_prev_game"]].rename(columns={
        "pitcher": "opp_sp_id", "player_name": "opp_sp_name", "p_throws": "opp_sp_throws",
        "pitcher_days_since_prev_game": "sp_days_rest", "fld_team": "opp"})
    return out


def bats_hand(pa: pd.DataFrame) -> pd.Series:
    """Batter handedness over all PAs in the files: S if each side is >=10% of PAs."""
    c = pa.groupby(["batter", "stand"]).size().unstack(fill_value=0)
    for side in ("L", "R"):
        if side not in c:
            c[side] = 0
    share_l = c["L"] / (c["L"] + c["R"])
    return pd.Series(np.where(share_l.between(0.10, 0.90), "S", np.where(share_l > 0.5, "L", "R")),
                     index=c.index, name="bats")


def game_rows(s: pd.DataFrame, pa: pd.DataFrame) -> pd.DataFrame:
    g = pa.groupby(["game_pk", "batter"], sort=False).agg(
        game_date=("game_date", "first"), season=("season", "first"),
        team=("bat_team", "first"), opp=("fld_team", "first"),
        home_team=("home_team", "first"),
        first_ab_num=("at_bat_number", "min"),
        pa=("n_pa", "sum"), ab=("is_ab", "sum"), h=("is_h", "sum"),
        b1=("b1", "sum"), b2=("b2", "sum"), b3=("b3", "sum"), hr=("hr", "sum"),
        bb=("bb", "sum"), hbp=("hbp", "sum"), so=("so", "sum"), tb=("tb", "sum"),
    ).reset_index()
    g["is_home"] = (g["team"] == g["home_team"]).astype(int)
    g["tb2plus"] = (g["tb"] >= 2).astype(int)

    # GUESS: lineup slot = order of each batter's first PA within his team; first 9 distinct = starters.
    # Wrong only when a starter is removed before his first PA (rare) or a 1st-inning pinch hitter.
    g = g.sort_values(["game_pk", "team", "first_ab_num"])
    g["order_seen"] = g.groupby(["game_pk", "team"]).cumcount() + 1
    g["is_starter"] = (g["order_seen"] <= 9).astype(int)
    g["lineup_slot"] = g["order_seen"].where(g["is_starter"] == 1)

    sp = starters(s)
    g = g.merge(sp, on=["game_pk", "opp"], how="left")

    # PAs against the opposing starter (OUTCOME, not a feature).
    pa_sp = pa.merge(sp[["game_pk", "opp", "opp_sp_id"]], left_on=["game_pk", "fld_team"],
                     right_on=["game_pk", "opp"])
    pa_sp = pa_sp[pa_sp["pitcher"] == pa_sp["opp_sp_id"]].groupby(["game_pk", "batter"]).size()
    g = g.merge(pa_sp.rename("pa_vs_sp"), left_on=["game_pk", "batter"], right_index=True, how="left")
    g["pa_vs_sp"] = g["pa_vs_sp"].fillna(0).astype(int)

    # Days since the batter's previous game, from his first pitch seen (known pregame).
    first_seen = s.drop_duplicates(["game_pk", "batter"], keep="first")[
        ["game_pk", "batter", "batter_days_since_prev_game"]].rename(
        columns={"batter_days_since_prev_game": "h_days_rest"})
    g = g.merge(first_seen, on=["game_pk", "batter"], how="left")

    g = g.merge(bats_hand(pa), left_on="batter", right_index=True, how="left")
    g["platoon_adv"] = ((g["bats"] == "S") | (g["bats"] != g["opp_sp_throws"])).astype(int)
    g["park_id"] = park_id(g["home_team"], g["season"])
    return g.rename(columns={"batter": "batter_id", "game_pk": "game_id"})


# --------------------------------------------------------------------------------------------
# Prior-only rolling features
# --------------------------------------------------------------------------------------------
def prior_sums(daily: pd.DataFrame, keys: list[str], cols: list[str], query: pd.DataFrame,
               window_days: int, prefix: str) -> pd.DataFrame:
    """For each query row (keys + game_date), sum of `cols` over dates in [date - window, date).
    Strictly before game_date, so same-day doubleheader games never see each other."""
    d = daily.sort_values(keys + ["game_date"]).copy()
    query = query.copy()
    orig = {k: query[k].dtype for k in keys}
    for k in keys:  # merge_asof needs identical key dtypes (object vs pandas string breaks it)
        if not pd.api.types.is_numeric_dtype(d[k]) or not pd.api.types.is_numeric_dtype(query[k]):
            d[k] = d[k].astype(str)
            query[k] = query[k].astype(str)
        else:
            d[k] = d[k].astype("float64")
            query[k] = query[k].astype("float64")
    cum = d.groupby(keys)[cols].cumsum()
    d[cols] = cum
    d = d.sort_values("game_date")
    q = query[keys + ["game_date"]].drop_duplicates().copy()
    q["_lo"] = q["game_date"] - pd.Timedelta(days=window_days)
    q = q.sort_values("game_date")
    hi = pd.merge_asof(q, d, on="game_date", by=keys, allow_exact_matches=False)
    lo_q = q.rename(columns={"game_date": "_gd", "_lo": "game_date"}).sort_values("game_date")
    lo = pd.merge_asof(lo_q, d, on="game_date", by=keys, allow_exact_matches=False)
    lo = lo.rename(columns={"game_date": "_lo", "_gd": "game_date"})
    hi = hi.set_index(keys + ["game_date"])[cols].fillna(0)
    lo = lo.set_index(keys + ["game_date"])[cols].fillna(0)
    out = (hi - lo.reindex(hi.index).fillna(0)).add_prefix(prefix).reset_index()
    for k in keys:  # hand keys back in the caller's dtype so later merges line up
        out[k] = out[k].astype(orig[k])
    return out


def rates(df: pd.DataFrame, p: str, out: str) -> pd.DataFrame:
    """Turn summed counts with prefix p into rates named out_*."""
    def div(a, b):
        return np.where(df[b] > 0, df[a] / df[b].where(df[b] > 0), np.nan)
    r = pd.DataFrame(index=df.index)
    r[f"{out}pa"] = df[f"{p}n_pa"]
    r[f"{out}xslg"] = div(f"{p}xslg_num", f"{p}is_ab")
    r[f"{out}slg"] = div(f"{p}tb", f"{p}is_ab")
    r[f"{out}xwoba"] = div(f"{p}xwoba_num", f"{p}xwoba_den")
    r[f"{out}tb_per_pa"] = div(f"{p}tb", f"{p}n_pa")
    r[f"{out}k_pct"] = div(f"{p}so", f"{p}n_pa")
    r[f"{out}bb_pct"] = div(f"{p}bb", f"{p}n_pa")
    r[f"{out}hr_pct"] = div(f"{p}hr", f"{p}n_pa")
    r[f"{out}barrel_pct"] = div(f"{p}barrel", f"{p}bip")
    r[f"{out}hard_pct"] = div(f"{p}hard", f"{p}bip")
    r[f"{out}avg_ev"] = div(f"{p}ev_sum", f"{p}ev_n")
    return r


def add_prior(g: pd.DataFrame, daily: pd.DataFrame, keys_daily: list[str], keys_game: list[str],
              name: str, windows=WINDOWS, cols=STAT_COLS) -> pd.DataFrame:
    q = g[keys_game + ["game_date"]].copy()
    q.columns = keys_daily + ["game_date"]
    for w in windows:
        ps = prior_sums(daily, keys_daily, cols, q, w, "_")
        r = pd.concat([ps[keys_daily + ["game_date"]], rates(ps, "_", f"{name}_l{w}_")], axis=1)
        r.columns = keys_game + ["game_date"] + list(r.columns[len(keys_daily) + 1:])
        g = g.merge(r, on=keys_game + ["game_date"], how="left")
    return g


def build(src: str, years: list[int], include_post: bool, cutoff: str | None = None) -> pd.DataFrame:
    s = load_pitches(src, years, include_post, cutoff)
    pa = plate_appearances(s)
    g = game_rows(s, pa)
    sp = starters(s)

    # ---- hitter, all pitchers ----
    hd = pa.groupby(["batter", "game_date"])[STAT_COLS].sum().reset_index()
    g = add_prior(g, hd, ["batter"], ["batter_id"], "h")

    # ---- hitter vs the opposing starter's hand ----
    hh = pa.groupby(["batter", "p_throws", "game_date"])[STAT_COLS].sum().reset_index()
    g = add_prior(g, hh, ["batter", "p_throws"], ["batter_id", "opp_sp_throws"], "h_vshand",
                  windows=(365,))

    # ---- hitter game-level base rate of the target (games started, TB>=2) ----
    gs = g[g["is_starter"] == 1].groupby(["batter_id", "game_date"]).agg(
        gs=("is_starter", "sum"), g_tb2=("tb2plus", "sum")).reset_index()
    q = g[["batter_id", "game_date"]]
    for w in WINDOWS:
        ps = prior_sums(gs, ["batter_id"], ["gs", "g_tb2"], q, w, "_")
        ps[f"h_l{w}_gs"] = ps["_gs"]
        ps[f"h_l{w}_tb2_rate"] = np.where(ps["_gs"] > 0, ps["_g_tb2"] / ps["_gs"].where(ps["_gs"] > 0), np.nan)
        g = g.merge(ps[["batter_id", "game_date", f"h_l{w}_gs", f"h_l{w}_tb2_rate"]],
                    on=["batter_id", "game_date"], how="left")

    # ---- opposing starter, all batters faced (starts and relief) ----
    pd_ = pa.groupby(["pitcher", "game_date"])[STAT_COLS].sum().reset_index()
    g = add_prior(g, pd_, ["pitcher"], ["opp_sp_id"], "sp")

    # ---- opposing starter vs this hitter's side (switch hitters bat opposite the pitcher) ----
    pa["bat_side"] = pa["stand"]
    ps = pa.groupby(["pitcher", "bat_side", "game_date"])[STAT_COLS].sum().reset_index()
    g["bat_side_vs_sp"] = np.where(g["bats"] == "S",
                                   np.where(g["opp_sp_throws"] == "R", "L", "R"), g["bats"])
    g = add_prior(g, ps, ["pitcher", "bat_side"], ["opp_sp_id", "bat_side_vs_sp"], "sp_vside",
                  windows=(365,))

    # ---- opposing starter workload: batters faced per start ----
    pa_sp = pa.merge(sp[["game_pk", "opp", "opp_sp_id"]], left_on=["game_pk", "fld_team"],
                     right_on=["game_pk", "opp"])
    pa_sp = pa_sp[pa_sp["pitcher"] == pa_sp["opp_sp_id"]]
    st = pa_sp.groupby(["pitcher", "game_date"]).agg(starts=("game_pk", "nunique"),
                                                     bf=("n_pa", "sum")).reset_index()
    q = g[["opp_sp_id", "game_date"]].rename(columns={"opp_sp_id": "pitcher"})
    ps = prior_sums(st, ["pitcher"], ["starts", "bf"], q, 365, "_")
    ps["sp_l365_starts"] = ps["_starts"]
    ps["sp_l365_bf_per_start"] = np.where(ps["_starts"] > 0, ps["_bf"] / ps["_starts"].where(ps["_starts"] > 0), np.nan)
    g = g.merge(ps[["pitcher", "game_date", "sp_l365_starts", "sp_l365_bf_per_start"]]
                .rename(columns={"pitcher": "opp_sp_id"}), on=["opp_sp_id", "game_date"], how="left")

    # ---- opposing bullpen: every PA by a non-starter for that fielding team ----
    pen = pa.merge(sp[["game_pk", "opp", "opp_sp_id"]], left_on=["game_pk", "fld_team"],
                   right_on=["game_pk", "opp"])
    pen = pen[pen["pitcher"] != pen["opp_sp_id"]]
    pend = pen.groupby(["fld_team", "game_date"])[STAT_COLS].sum().reset_index()
    pend = pend.rename(columns={"fld_team": "team_key"})
    tmp = add_prior(g[["opp", "game_date"]].drop_duplicates(), pend, ["team_key"], ["opp"],
                    "opp_pen", windows=(30,))
    keep = ["opp", "game_date", "opp_pen_l30_pa", "opp_pen_l30_xslg", "opp_pen_l30_xwoba",
            "opp_pen_l30_k_pct"]
    g = g.merge(tmp[keep], on=["opp", "game_date"], how="left")

    # ---- own team: PAs per game (drives how many PAs each lineup slot gets) ----
    tg = pa.groupby(["bat_team", "game_date"]).agg(team_pa=("n_pa", "sum"),
                                                   team_g=("game_pk", "nunique")).reset_index()
    q = g[["team", "game_date"]].rename(columns={"team": "bat_team"})
    ps = prior_sums(tg, ["bat_team"], ["team_pa", "team_g"], q, 30, "_")
    ps["team_l30_pa_per_g"] = np.where(ps["_team_g"] > 0, ps["_team_pa"] / ps["_team_g"].where(ps["_team_g"] > 0), np.nan)
    g = g.merge(ps[["bat_team", "game_date", "team_l30_pa_per_g"]].rename(columns={"bat_team": "team"}),
                on=["team", "game_date"], how="left")

    # ---- park: prior-365-day TB/PA at this park relative to league ----
    pa["park_id"] = park_id(pa["home_team"], pa["season"])
    pk = pa.groupby(["park_id", "game_date"]).agg(pk_tb=("tb", "sum"), pk_pa=("n_pa", "sum")).reset_index()
    lg = pa.groupby("game_date").agg(lg_tb=("tb", "sum"), lg_pa=("n_pa", "sum")).reset_index()
    lg["k"] = 0
    q = g[["park_id", "game_date"]]
    ps = prior_sums(pk, ["park_id"], ["pk_tb", "pk_pa"], q, 365, "_")
    ql = g[["game_date"]].drop_duplicates().assign(k=0)
    pl = prior_sums(lg, ["k"], ["lg_tb", "lg_pa"], ql, 365, "_").drop(columns="k")
    ps = ps.merge(pl, on="game_date", how="left")
    ps["park_l365_pa"] = ps["_pk_pa"]
    ps["park_l365_tb_factor"] = np.where(
        (ps["_pk_pa"] > 0) & (ps["_lg_pa"] > 0),
        (ps["_pk_tb"] / ps["_pk_pa"].where(ps["_pk_pa"] > 0)) / (ps["_lg_tb"] / ps["_lg_pa"].where(ps["_lg_pa"] > 0)),
        np.nan)
    g = g.merge(ps[["park_id", "game_date", "park_l365_pa", "park_l365_tb_factor"]],
                on=["park_id", "game_date"], how="left")

    g = add_weather(g.copy(), src)
    g = add_names_and_prev_season(g, src)
    return finalize(g)


# --------------------------------------------------------------------------------------------
# Weather, names, previous-season Savant leaderboards
# --------------------------------------------------------------------------------------------
def add_weather(g: pd.DataFrame, src: str) -> pd.DataFrame:
    p = os.path.join(src, "data", "weather.parquet")
    if not os.path.exists(p):
        print("  weather.parquet not found, skipping weather", file=sys.stderr)
        return g
    w = pd.read_parquet(p)
    w["game_date"] = pd.to_datetime(w["gd"])
    w = w.rename(columns={"park": "home_team", "temp_f_19": "wx_temp_f_7pm", "temp_f_max": "wx_temp_f_max",
                          "humidity_19": "wx_humidity_7pm", "wind_mph_19": "wx_wind_mph_7pm",
                          "wind_dir_19": "wx_wind_dir_7pm", "pressure_hpa_19": "wx_pressure_hpa_7pm",
                          "dome": "wx_dome"})
    w = w.drop(columns=["gd"])
    g = g.merge(w, on=["home_team", "game_date"], how="left")
    # pull_weather.py points OAK at Sacramento coordinates. Correct for 2025 (ATH), wrong for the
    # 2024 Oakland Coliseum, so blank those rather than ship the wrong city's weather.
    bad = (g["home_team"] == "OAK") & (g["season"] == 2024)
    wx_cols = [c for c in g.columns if c.startswith("wx_") and c != "wx_dome"]
    g.loc[bad, wx_cols] = np.nan
    # Rays: Tropicana is a dome (2024); Steinbrenner Field is open air (2025).
    g.loc[g["park_id"] == "TB_STB", "wx_dome"] = False
    g["wx_dome"] = g["wx_dome"].astype("boolean")
    ep = os.path.join(src, "data", "weather_parks.parquet")
    if os.path.exists(ep):
        e = pd.read_parquet(ep, columns=["home_team", "elevation_ft"]).drop_duplicates("home_team")
        e["home_team"] = e["home_team"].replace(TEAM_FIX)
        g = g.merge(e.rename(columns={"elevation_ft": "park_elev_ft"}), on="home_team", how="left")
    return g


def _flip(name: str) -> str:
    if isinstance(name, str) and ", " in name:
        last, first = name.split(", ", 1)
        return f"{first} {last}"
    return name


def add_names_and_prev_season(g: pd.DataFrame, src: str) -> pd.DataFrame:
    """Hitter names come from the Savant leaderboard (Statcast player_name is the PITCHER).
    Previous-season xSLG is a full prior season, so it is leak-free for every game in `season`."""
    bp = os.path.join(src, "data", "lb_expected_bat.parquet")
    pp = os.path.join(src, "data", "lb_expected_pit.parquet")
    if os.path.exists(bp):
        b = pd.read_parquet(bp)
        names = (b.sort_values("season").drop_duplicates("player_id", keep="last")
                 .set_index("player_id")["last_name, first_name"].map(_flip))
        g["batter_name"] = g["batter_id"].map(names)
        prev = b[["player_id", "season", "est_slg", "pa"]].rename(columns={
            "player_id": "batter_id", "est_slg": "h_prev_season_xslg", "pa": "h_prev_season_pa"})
        prev["season"] = prev["season"] + 1
        g = g.merge(prev, on=["batter_id", "season"], how="left")
    else:
        g["batter_name"] = pd.NA
    if os.path.exists(pp):
        p = pd.read_parquet(pp)
        prev = p[["player_id", "season", "est_slg", "pa"]].rename(columns={
            "player_id": "opp_sp_id", "est_slg": "sp_prev_season_xslg", "pa": "sp_prev_season_bf"})
        prev["season"] = prev["season"] + 1
        g = g.merge(prev, on=["opp_sp_id", "season"], how="left")
    g["opp_sp_name"] = g["opp_sp_name"].map(_flip)
    return g


FRONT = ["game_id", "game_date", "season", "batter_id", "batter_name", "team", "opp", "is_home",
         "home_team", "park_id", "lineup_slot", "is_starter", "bats", "opp_sp_id", "opp_sp_name",
         "opp_sp_throws", "platoon_adv",
         # outcomes (do not use as same-row features)
         "pa", "ab", "h", "b1", "b2", "b3", "hr", "bb", "hbp", "so", "tb", "tb2plus", "pa_vs_sp"]
DROP = ["first_ab_num", "order_seen", "bat_side_vs_sp"]


def finalize(g: pd.DataFrame) -> pd.DataFrame:
    g = g.drop(columns=[c for c in DROP if c in g.columns])
    rest = [c for c in g.columns if c not in FRONT]
    g = g[FRONT + rest]
    g["game_date"] = g["game_date"].dt.strftime("%Y-%m-%d")
    g["lineup_slot"] = g["lineup_slot"].astype("Int64")
    g = g.sort_values(["game_date", "game_id", "team", "lineup_slot"], na_position="last")
    num = g.select_dtypes("float").columns
    g[num] = g[num].round(4)
    return g.reset_index(drop=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=os.path.expanduser("~/Coding/baseball-model"),
                    help="folder holding statcast_data/ and data/")
    ap.add_argument("--years", type=int, nargs="+", default=[2024, 2025])
    ap.add_argument("--out", default="data/hitter_games.csv.gz")
    ap.add_argument("--include-postseason", action="store_true")
    ap.add_argument("--cutoff", help="drop all pitches on/after this date (leak test)")
    a = ap.parse_args()
    g = build(a.src, a.years, a.include_postseason, a.cutoff)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    g.to_csv(a.out, index=False)
    print(f"wrote {len(g):,} rows x {g.shape[1]} cols -> {a.out}")


if __name__ == "__main__":
    main()
