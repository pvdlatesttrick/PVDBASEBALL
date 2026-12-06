"""Prior-only features for P(TB >= 2) per starting hitter per game.

Every rate here is built from games on dates STRICTLY BEFORE the game being
scored (exponentially decayed sums, evaluated at the start of the game date),
so doubleheaders never see each other. Identity keys:
  batter   = Retrosheet batter id of the starting lineup row
  starter  = opp_sp_id, from Retrosheet `start` records at fielding position 1
             (the true starting pitcher, not the pitcher of any PA)
  bullpen  = all non-starting pitchers of the opposing team
  park     = Retrosheet site id

Shrinkage constants (K_*) and half-lives are GUESSES, set once by hand, not tuned.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data" / "retrosheet"
OUTS = ["b1", "xbh", "so", "bb"]

# Shrinkage, in PAs of prior (guesses)
K_BAT = dict(b1=300, xbh=250, so=100, bb=150)
K_BAT_SPLIT = 400      # batter vs hand shrinks toward batter overall x league platoon
K_PIT = dict(b1=600, xbh=500, so=150, bb=250)
K_PIT_SPLIT = 500
K_PEN = 800
K_PARK = 15000
HL_LONG = 365.0        # days
HL_PEN = 30.0
HL_PARK = 730.0
HL_TEAM = 30.0


def decayed_prior(df: pd.DataFrame, keys: list[str], cols: list[str], hl: float) -> pd.DataFrame:
    """Aggregate df to (keys, date) sums and return, for each (keys, date), the
    exponentially decayed sum of all rows on EARLIER dates (half-life hl days)."""
    g = df.groupby(keys + ["d"], sort=False)[cols].sum().reset_index()
    g = g.sort_values(keys + ["d"]).reset_index(drop=True)
    key = g[keys].astype(str).agg("|".join, axis=1).to_numpy() if len(keys) > 1 else g[keys[0]].astype(str).to_numpy()
    d = g["d"].to_numpy()
    x = g[cols].to_numpy(float)
    out = np.zeros_like(x)
    s = np.zeros(len(cols))
    last_k, last_d = None, 0
    lam = np.log(2) / hl
    for i in range(len(g)):
        if key[i] != last_k:
            s = np.zeros(len(cols))
            last_k = key[i]
        else:
            s = s * np.exp(-lam * (d[i] - last_d))
        out[i] = s
        s = s + x[i]
        last_d = d[i]
    res = g[keys + ["d"]].copy()
    for j, c in enumerate(cols):
        res[c] = out[:, j]
    return res


def odds(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return p / (1 - p)


def from_odds(o):
    return o / (1 + o)


def log5(pb, pp, pl):
    return from_odds(odds(pb) * odds(pp) / odds(pl))


def eff_side(bats: pd.Series, throws: pd.Series) -> pd.Series:
    """Side the batter actually hits from: switch hitters bat opposite the pitcher."""
    side = bats.copy()
    sw = bats == "B"
    side[sw] = np.where(throws[sw] == "L", "R", "L")
    return side


def load():
    hg = pd.read_csv(DATA / "hitter_games.csv.gz")
    pa = pd.read_csv(DATA / "pa.csv.gz")
    for df in (hg, pa):
        df["d"] = (pd.to_datetime(df["game_date"]) - pd.Timestamp("2000-01-01")).dt.days
    pa["pa"] = 1
    pa["bside"] = eff_side(pa["bats"].fillna("R"), pa["p_throws"].fillna("R"))
    return hg, pa


def pa_distribution(hg: pd.DataFrame) -> dict:
    """P(n PAs | lineup slot, home) per season, from all PRIOR seasons' starters."""
    dist = {}
    for season in sorted(hg.season.unique()):
        prior = hg[hg.season < season]
        if prior.empty:
            prior = hg[hg.season == season]  # first season: warm-up only, never scored
        tab = (prior.assign(n=prior.pa.clip(0, 8))
               .groupby(["lineup_slot", "is_home"]).n.value_counts(normalize=True)
               .unstack(fill_value=0).reindex(columns=range(9), fill_value=0))
        dist[season] = tab
    return dist


def tilt(P: np.ndarray, ratio: np.ndarray) -> np.ndarray:
    """Exponentially tilt each row of P(n) so its mean is multiplied by ratio."""
    n = np.arange(P.shape[1])
    target = (P * n).sum(1) * ratio
    lo, hi = np.full(len(P), -1.5), np.full(len(P), 1.5)
    for _ in range(30):
        t = (lo + hi) / 2
        w = P * np.exp(np.outer(t, n))
        m = (w * n).sum(1) / w.sum(1)
        lo = np.where(m < target, t, lo)
        hi = np.where(m >= target, t, hi)
    w = P * np.exp(np.outer((lo + hi) / 2, n))
    return w / w.sum(1, keepdims=True)


def build(data: tuple[pd.DataFrame, pd.DataFrame] | None = None) -> pd.DataFrame:
    hg, pa = data if data is not None else load()
    hg, pa = hg.copy(), pa.copy()
    lg = decayed_prior(pa.assign(k=1), ["k"], ["pa"] + OUTS + ["tb"], HL_LONG)
    lg_r = lg.set_index("d")
    # league platoon factors per batter side vs pitcher hand
    lgp = decayed_prior(pa.assign(k=1), ["k", "p_throws"], ["pa"] + OUTS, HL_LONG)

    # --- batter overall and vs pitcher hand
    bat = decayed_prior(pa, ["batter_id"], ["pa"] + OUTS + ["tb", "ab"], HL_LONG)
    bsp = decayed_prior(pa, ["batter_id", "p_throws"], ["pa"] + OUTS, HL_LONG)
    bat_recent = decayed_prior(pa, ["batter_id"], ["pa", "tb"], 15.0)
    # --- starter overall and vs batter side
    pit = decayed_prior(pa, ["pitcher_id"], ["pa"] + OUTS, HL_LONG)
    psp = decayed_prior(pa, ["pitcher_id", "bside"], ["pa"] + OUTS, HL_LONG)
    st_bf = decayed_prior(pa[pa.p_is_starter == 1], ["pitcher_id"], ["pa"], HL_LONG)
    st_g = (pa[pa.p_is_starter == 1].groupby(["pitcher_id", "game_id", "d"]).size()
            .reset_index(name="g"))
    st_gd = decayed_prior(st_g, ["pitcher_id"], ["g"], HL_LONG)
    # --- opposing bullpen: relievers by fielding team
    side_team = hg.drop_duplicates(["game_id", "is_home"])[["game_id", "is_home", "team", "opp"]]
    pa = pa.merge(side_team.rename(columns={"is_home": "bat_team_side", "opp": "fld_team_"}),
                  on=["game_id", "bat_team_side"], how="left", suffixes=("", "_hg"))
    pen = decayed_prior(pa[pa.p_is_starter == 0], ["fld_team_"], ["pa"] + OUTS, HL_PEN)
    # --- park
    park = decayed_prior(pa, ["park_id"], ["pa"] + OUTS, HL_PARK)
    # --- team PAs per game (lineup turnover / run environment)
    tpg = (pa.groupby(["bat_team", "game_id", "d"]).size().reset_index(name="pa").assign(g=1))
    team = decayed_prior(tpg, ["bat_team"], ["pa", "g"], HL_TEAM)

    df = hg.copy()
    df["y"] = (df.tb >= 2).astype(int)
    df["bside"] = eff_side(df.bats.fillna("R"), df.opp_sp_throws.fillna("R"))

    def lgrate(o):
        L = lg_r.loc[df.d.values]
        return (L[o] / L["pa"]).to_numpy()

    L = {o: lgrate(o) for o in OUTS + ["tb"]}

    m = df[["batter_id", "d"]].merge(bat, on=["batter_id", "d"], how="left").fillna(0)
    m2 = df[["batter_id", "opp_sp_throws", "d"]].merge(bsp.rename(columns={"p_throws": "opp_sp_throws"}), on=["batter_id", "opp_sp_throws", "d"], how="left").fillna(0)
    lp = df[["opp_sp_throws", "d"]].merge(lgp.rename(columns={"p_throws": "opp_sp_throws"}), on=["opp_sp_throws", "d"], how="left")
    sp = df[["opp_sp_id", "d"]].merge(pit.rename(columns={"pitcher_id": "opp_sp_id"}), on=["opp_sp_id", "d"], how="left").fillna(0)
    sps = df[["opp_sp_id", "bside", "d"]].merge(psp.rename(columns={"pitcher_id": "opp_sp_id"}), on=["opp_sp_id", "bside", "d"], how="left").fillna(0)
    spbf = df[["opp_sp_id", "d"]].merge(st_bf.rename(columns={"pitcher_id": "opp_sp_id"}), on=["opp_sp_id", "d"], how="left").fillna(0)
    spg = df[["opp_sp_id", "d"]].merge(st_gd.rename(columns={"pitcher_id": "opp_sp_id"}), on=["opp_sp_id", "d"], how="left").fillna(0)
    pn = df[["opp", "d"]].merge(pen.rename(columns={"fld_team_": "opp"}), on=["opp", "d"], how="left").fillna(0)
    pk = df[["park_id", "d"]].merge(park, on=["park_id", "d"], how="left").fillna(0)
    tm = df[["team", "d"]].merge(team.rename(columns={"bat_team": "team"}), on=["team", "d"], how="left").fillna(0)
    rc = df[["batter_id", "d"]].merge(bat_recent, on=["batter_id", "d"], how="left").fillna(0)

    for o in OUTS:
        lg_o = L[o]
        b_all = (m[o] + K_BAT[o] * lg_o) / (m["pa"] + K_BAT[o])
        plat = np.where(lp["pa"] > 0, (lp[o] / lp["pa"].replace(0, np.nan)).fillna(pd.Series(lg_o)) / lg_o, 1.0)
        b_h = (m2[o] + K_BAT_SPLIT * b_all * plat) / (m2["pa"] + K_BAT_SPLIT)
        p_all = (sp[o] + K_PIT[o] * lg_o) / (sp["pa"] + K_PIT[o])
        p_s = (sps[o] + K_PIT_SPLIT * p_all) / (sps["pa"] + K_PIT_SPLIT)
        pen_r = (pn[o] + K_PEN * lg_o) / (pn["pa"] + K_PEN)
        park_f = ((pk[o] + K_PARK * lg_o) / (pk["pa"] + K_PARK)) / lg_o
        df[f"bat_{o}"] = b_all.to_numpy()
        df[f"bath_{o}"] = np.asarray(b_h)
        df[f"sp_{o}"] = np.asarray(p_s)
        df[f"pen_{o}"] = pen_r.to_numpy()
        df[f"park_{o}"] = park_f.to_numpy()
        df[f"lg_{o}"] = lg_o
    df["bat_pa_prior"] = m["pa"].to_numpy()
    df["sp_pa_prior"] = sp["pa"].to_numpy()
    df["bat_iso"] = ((m["tb"] - m["b1"] - m["xbh"] + 100 * (L["tb"] - L["b1"] - L["xbh"]) * 1.1)
                     / (m["ab"] + 100)).to_numpy()
    df["bat_tbpa"] = ((m["tb"] + K_BAT["xbh"] * L["tb"]) / (m["pa"] + K_BAT["xbh"])).to_numpy()
    df["bat_tbpa_15d"] = ((rc["tb"] + 60 * df.bat_tbpa) / (rc["pa"] + 60)).to_numpy()
    df["sp_bf_per_start"] = np.where(spg["g"] > 0, (spbf["pa"] + 3 * 22) / (spg["g"] + 3), 22.0)
    lg_tpg = 38.0
    df["team_pa_ratio"] = (((tm["pa"] + 5 * lg_tpg) / (tm["g"] + 5)) / lg_tpg).to_numpy()
    df["platoon_adv"] = (df.bside != df.opp_sp_throws).astype(int)
    df["temp_f"] = pd.to_numeric(df.temp, errors="coerce").replace(0, np.nan)
    df["wind_mph"] = pd.to_numeric(df.windspeed, errors="coerce").clip(lower=0)
    wd = df.winddir.fillna("")
    df["wind_out"] = np.where(wd.str.startswith("to"), 1, np.where(wd.str.startswith("from"), -1, 0)) * df.wind_mph.fillna(0)
    df["night"] = (df.daynight == "night").astype(int)

    # --- per-PA probabilities vs starter / bullpen, then the mechanistic base
    f_sp = np.clip(df.sp_bf_per_start / (lg_tpg * df.team_pa_ratio), 0.3, 0.85)
    for o in OUTS:
        vs_sp = log5(df[f"bath_{o}"], df[f"sp_{o}"], df[f"lg_{o}"])
        vs_pen = log5(df[f"bat_{o}"], df[f"pen_{o}"], df[f"lg_{o}"])
        p = f_sp * vs_sp + (1 - f_sp) * vs_pen
        if o in ("b1", "xbh"):
            p = p * df[f"park_{o}"]
        df[f"p_{o}"] = p
    b, e = df.p_b1.to_numpy(), df.p_xbh.to_numpy()
    a = 1 - b - e
    dist = pa_distribution(hg)
    P = np.zeros((len(df), 9))
    for season, tab in dist.items():
        idx = np.where(df.season == season)[0]
        keys = list(zip(df.lineup_slot.iloc[idx], df.is_home.iloc[idx]))
        P[idx] = tab.reindex(keys).to_numpy()
    P = tilt(P, df.team_pa_ratio.to_numpy())
    n = np.arange(9)
    an = a[:, None] ** n
    an1 = np.where(n > 0, a[:, None] ** np.maximum(n - 1, 0), 0)
    p_hit = 1 - an - n * b[:, None] * an1
    df["exp_pa"] = (P * n).sum(1)
    df["mbase"] = (P * p_hit).sum(1)
    return df


if __name__ == "__main__":
    df = build()
    print(df[["season", "y", "mbase", "exp_pa", "p_b1", "p_xbh"]].groupby("season").mean())
