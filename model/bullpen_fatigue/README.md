# Bullpen fatigue vs over 1.5 total bases

**Verdict: don't add it to the production model.** Fatigue clearly changes *which* relievers pitch, but that
barely shows up in hitter outcomes, and none of six fatigue measures improves top-500 or top-1000 hit rate
in a way that holds across seasons or split directions. The signs flip from season to season.

## What was built (`build_fatigue.py`)

One row per (defending team, game), from Statcast 2023-2026 (regular season + postseason).

Data rule: every value for a game on day d uses relief appearances on d-1..d-30 only (nothing from day d, so
doubleheader game 2 does not see game 1). Keyed on the **opposing team's relievers**, where a reliever is
anyone other than the **true starter** (first pitcher by at-bat/pitch order *ascending*; raw files are newest
pitch first). Reliever quality uses each pitcher's PAs before d. Starter depth uses the true starter's prior
starts only.

| feature | meaning |
|---|---|
| `pit1` | relief pitches thrown yesterday (0 after an off day) |
| `pit3` | relief pitches over the last 3 days |
| `b2b` | relievers who pitched both of the last two days |
| `hl_out` | of the team's top-4 late/close relievers (last 30 days), how many are unavailable: pitched d-1 and d-2, or 25+ pitches on d-1, or 3 of the last 3 days |
| `tired_sh` | share of the pen's last-30-day PAs thrown by arms now unavailable |
| `dq` | usage-weighted TB/PA allowed by the *available* arms minus the whole pen's. Positive = the arms left are worse |
| `st_bf` | true starter's prior batters faced per start (relief exposure = (38 - st_bf)/38) |

## Results

### 1. Mechanism (relief PAs 2023-2026, 308k PAs; spends no holdout) — `mechanism_check.py`

| tired pen flag | quality of relievers actually used (prior TB/PA) | TB/PA allowed | P(2+ bases)/PA |
|---|---|---|---|
| `dq` top decile | **+0.0084 [+0.0073, +0.0097]** | +0.0102 [+0.0008, +0.0206] | +0.0027 [-0.0002, +0.0059] |
| `hl_out` >= 2 | **+0.0058 [+0.0048, +0.0068]** | +0.0001 [-0.011, +0.012] | +0.0001 |
| `b2b` >= 3 | +0.0041 [+0.0020, +0.0062] | -0.0006 | +0.0009 |
| `pit1` >= 60 | +0.0020 [+0.0011, +0.0028] | +0.0049 [-0.0010, +0.0107] | +0.0010 |
| `pit3` top quintile | +0.0022 [+0.0012, +0.0033] | -0.0050 | -0.0009 |

Fatigue really does push teams into worse relievers. Only `dq` turns that into more total bases allowed, and the
size is about +0.003 extra-base hits per relief PA. A hitter sees ~1.4 relief PAs, so that is worth roughly
+0.4pp on P(TB>=2) in the 10% of games where it applies. The model's top-500 has a standard error of ~2pp.

### 2. Model test: top-N hit rate, both split directions — `evaluate.py`

2025 = raw Mbase (clean season), fit on one half of the days, test on the other. 2026 = production
(Mwk + park + density + p4p30), Mar-Jun / Jul-Oct and reversed. Each feature added alone, raw and scaled by
relief exposure (`_x`). Day-clustered bootstrap, 600 draws.

| feature | 2025 fwd top-1000 | 2025 rev | 2026 fwd | 2026 rev |
|---|---|---|---|---|
| `pit1` | +0.3 | +0.0 | -0.5 | -0.6 |
| `pit3` | +0.0 | -0.6 | +0.5 | -0.7 |
| `b2b` | +0.1 | +0.3 | +0.2 | -0.2 |
| `hl_out` | -0.9 | +0.4 | -0.6 | -0.8 |
| `tired_sh` | -0.2 | +0.0 | +0.8 | -0.8 |
| `dq` | -0.1 | +0.1 | -0.2 | -0.1 |

(pp change in top-1000 hit rate; every 95% interval spans zero. Top-500 is similar. Full output in
`reports/evaluate_output.txt`.) The fitted coefficients change sign between 2025 and 2026 for `hl_out`,
`b2b`, `tired_sh` and `dq`: that is noise, not a weak effect.

### 3. Unfitted residual check — `residual_check.py`, `check_2023_2024.py`

Actual hit rate minus the raw base, by fatigue bucket, no fitting:

- 2025-26 vs Mbase/Mwk: `b2b >= 2` is **negative** (-1.7pp [-2.7, -0.6]); hitters did *worse* against pens
  that pitched back-to-back. Likely because pens that are used every day are pens in close games, i.e. good ones.
- The one lead: `dq` top 5% in the bettable slice (top 15% of base) was +3.3pp [-0.9, +7.0] in 2025-26.
  **It does not repeat in 2023-24** (-0.1pp [-3.9, +3.8], crude base), so it's dropped.
- 2023-24 with the crude base (hitter's prior rate, no pitching adjustment) shows small positives for
  `pit1 >= 75` (+1.0pp [+0.1, +1.9]), but that base ignores the opposing pen entirely and Mbase's 30-day
  bullpen rate already absorbs it: the same flag is +0.2pp [-0.7, +1.1] against Mbase in 2025-26.

## What to do with it

- Production model: no change.
- Board: `dq` is a fair *display* flag ("pen's best arms unavailable") since the mechanism is real, but it
  shouldn't move a pick.
- If anything is worth another look, it is plugging `dq` into Mbase's bullpen component directly (replace the
  30-day pen rate with the available arms' rate) instead of a fitted term. Expected effect is ~0.4pp on 10% of
  games, so don't expect top-N to move.

## Running

    python build_fatigue.py <statcast dir> fat.parquet          # ~2.5 min, reads statcast_20XX.parquet recursively
    python mechanism_check.py <statcast dir> fat.parquet
    python evaluate.py <rebuild-2026-12-05 dir> <statcast dir> fat.parquet
    python residual_check.py <rebuild-2026-12-05 dir> <statcast dir> fat.parquet
    python check_2023_2024.py <statcast dir> fat.parquet

Inputs come from the local `~/Coding/baseball-model` folder (Statcast parquet 2023-2026, `frame_true.parquet`,
`mbase_raw_2025.parquet`). Nothing in the local production pipeline was changed.
