# Hitter game log dataset (`data/hitter_games.csv.gz`)

One row per hitter per game, 2024 and 2025 regular season: **97,650 rows, 123 columns**
(48,794 in 2024 and 48,856 in 2025; 4,859 games). It's the training table for the over 1.5 total bases model.

Built by `pipeline/build_hitter_games.py` from files that already exist on PVD's machine in
`~/Coding/baseball-model` (pitch-level Statcast, Open-Meteo weather, Savant leaderboards). Nothing is fetched
from the internet, so it rebuilds in about 20 seconds:

    pip install pandas pyarrow
    python3 pipeline/build_hitter_games.py --src ~/Coding/baseball-model --years 2024 2025
    # add 2026:  --years 2024 2025 2026
    # pandas reads the .gz directly: pd.read_csv("data/hitter_games.csv.gz")

## Leakage contract

- **Outcome columns** describe the game itself and must never be features for the same row:
  `pa ab h b1 b2 b3 hr bb hbp so tb tb2plus pa_vs_sp`. The target is `tb2plus` (= `tb >= 2`).
- **Every `h_*`, `sp_*`, `opp_pen_*`, `team_*` and `park_*` column uses only games on dates strictly before
  `game_date`.** Doubleheader game 2 does not see game 1.
- `*_prev_season_*` columns come from the full previous season's Savant leaderboard, so they're also clean.
  They're blank for 2024 because there's no 2023 leaderboard in the folder.
- Checked with a truncation test: rebuilt with all data from 2025-07-01 on deleted, and all 74,092 earlier rows
  came out identical in every feature column. Re-run it with `--cutoff 2025-07-01 --out /tmp/cut.csv.gz`.
- The starter is the pitcher of the fielding team's **first pitch**, sorted explicitly by
  (at_bat_number, pitch_number). The Statcast files are stored newest pitch first, so `groupby().first()`
  would give the last pitcher (the bug in baseball-model's 12-05 notes).

## Columns

| Group | Columns | Notes |
|---|---|---|
| Keys | `game_id` (MLBAM game_pk), `game_date`, `season`, `batter_id` (MLBAM), `batter_name` | |
| Context | `team`, `opp`, `is_home`, `home_team`, `park_id` | Arizona is `ARI` (Statcast says `AZ`). `park_id` is the home team, except 2025 Rays at Steinbrenner Field = `TB_STB`. 2024 `OAK` (Coliseum) and 2025 `ATH` (Sacramento) are already distinct. |
| Lineup | `lineup_slot` 1-9, `is_starter` | **GUESS**, see below. Bench players who came in have `is_starter=0` and no slot. |
| Hands | `bats` (L/R/S), `opp_sp_id`, `opp_sp_name`, `opp_sp_throws`, `platoon_adv` | Switch hitter = each side at least 10% of his PAs. `platoon_adv` = 1 for switch hitters or opposite hand. |
| Rest | `h_days_rest`, `sp_days_rest` | From Statcast's days-since-previous-game fields. |
| Hitter form | `h_l30_*`, `h_l365_*` | Last 30 / 365 days. Each has `pa`, `xslg`, `slg`, `xwoba`, `tb_per_pa`, `k_pct`, `bb_pct`, `hr_pct`, `barrel_pct`, `hard_pct` (95+ mph), `avg_ev`. |
| Hitter target rate | `h_l30_gs`, `h_l30_tb2_rate`, `h_l365_gs`, `h_l365_tb2_rate` | Share of prior starts with 2+ TB. |
| Hitter vs hand | `h_vshand_l365_*` | Hitter's last-365 line vs pitchers of the opposing starter's hand. |
| Opposing starter | `sp_l30_*`, `sp_l365_*` | Same stats, allowed, all batters faced (starts and relief). |
| Starter vs side | `sp_vside_l365_*` | Starter's line vs batters on this hitter's side (switch hitters count on the side opposite the pitcher). |
| Starter workload | `sp_l365_starts`, `sp_l365_bf_per_start` | Drives how many PAs a hitter gets against him. |
| Bullpen | `opp_pen_l30_pa`, `opp_pen_l30_xslg`, `opp_pen_l30_xwoba`, `opp_pen_l30_k_pct` | Opponent's non-starter pitchers, last 30 days. |
| Team | `team_l30_pa_per_g` | Own team's PAs per game, last 30 days. |
| Park | `park_l365_pa`, `park_l365_tb_factor`, `park_elev_ft` | TB/PA at this park vs league over the prior 365 days, both teams. Unregressed and noisy early in a new park (check `park_l365_pa`). |
| Weather | `wx_temp_f_7pm`, `wx_temp_f_max`, `wx_humidity_7pm`, `wx_wind_mph_7pm`, `wx_wind_dir_7pm`, `wx_pressure_hpa_7pm`, `wx_dome` | Open-Meteo, from pull_weather.py. |
| Prior season | `h_prev_season_xslg`, `h_prev_season_pa`, `sp_prev_season_xslg`, `sp_prev_season_bf` | Savant expected-stats leaderboard. 2025 rows only. |
| Outcomes | `pa`, `ab`, `h`, `b1`, `b2`, `b3`, `hr`, `bb`, `hbp`, `so`, `tb`, `tb2plus`, `pa_vs_sp` | Not features. |

`xslg` here is computed per at-bat: Savant's estimated SLG on batted balls, 0 on strikeouts, actual bases on the
rare at-bat with no estimate. It tracks Savant's leaderboard xSLG closely but won't match it exactly.

## Guesses and known gaps

1. **Lineup slot is inferred**: the first 9 distinct batters to come up for a team, in order. Statcast has no
   batting-order field. It's wrong only when a starter leaves before batting or a pinch hitter bats in the 1st
   inning. Every team-game has exactly 9 starters, and PAs fall from 4.49 (slot 1) to 3.45 (slot 9), which is
   the expected shape.
2. **`opp_sp_*` is the actual starter**, which at bet time you know from the probable pitcher. Openers and late
   scratches make these differ in live use; `sp_l365_bf_per_start` helps flag openers.
3. **Weather is at 7 PM local** with a daily max; Statcast has no first-pitch time, so day games use the wrong
   hour. Wind direction is compass degrees (where it blows from), not relative to center field, so it can't yet
   say "blowing out".
4. **2024 Oakland weather is blank**: pull_weather.py uses Sacramento coordinates for OAK, which is right for
   2025 and wrong for the Coliseum. The Rays' dome flag is forced off for 2025 (Steinbrenner is open air).
5. Names come from the Savant leaderboard (Statcast's `player_name` is the pitcher). Every 2024-25 hitter row has
   a name.
6. Regular season only. Pass `--include-postseason` for playoffs.

## Sanity checks (2024 / 2025)

- Aaron Judge: 58 HR, 704 PA in 2024; 53 HR, 679 PA in 2025, matching his real lines.
- Starters reach 2+ TB in 35.5% of games, 41% for slots 1-3 down to 27% for slot 9.
- Highest park TB factor: Coors (1.20). Lowest: Texas (0.88).
