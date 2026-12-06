# Spray chart x park (over 1.5 total bases)

PVD's idea: generic park factors are built from runs, so they overrate some parks for total bases (Baltimore),
and a park helps or hurts a hitter depending on **where and how he hits the ball** (gap hitter at Oracle,
pull-fly righty at Houston). This folder builds a hitter-specific, park-specific adjustment from Statcast and tests it
against the generic park factor.

## Run

Needs the pitch-level Statcast parquets (`statcast_{2024,2025,2026}.parquet`) and, for the backtest, the local model
folder `rebuild-2026-12-05/` (`mbase_raw_2025.parquet`, `mbase_raw_2026_wk.parquet`, `frame_true.parquet`).

    python model/spray_park/extract_bip.py  <statcast_dir> <work>      # ~1 min, 374k balls in play
    python model/spray_park/build_spray_park.py <work>                 # ~8 min, monthly walk-forward 2025-26
    python model/spray_park/evaluate.py <work> <rebuild_dir>           # ~6 min, bootstraps
    python model/spray_park/mechanism_check.py <work>
    python model/spray_park/park_table.py <work> <rebuild_dir>

## What it builds (all keys and dates stated, per the CLAUDE.md rule)

1. **Neutral ball model**: gradient boosting on exit velo, launch angle, spray angle -> P(0 / 1 / 2+ bases),
   all parks pooled. Spray angle is the field's own direction (not pull-adjusted), since parks aren't symmetric.
2. **Park x zone shifts**: logit shift per park, then per park x zone (5 spray sectors x grounder / liner /
   soft fly / hard fly / popup), L2-shrunk, fit on cross-fitted residuals. Separate for 2+ bases and singles.
3. **Hitter profile**: every ball the hitter put in play before day d (2024 on, half-life 365 days), run through
   the model at today's park vs the average park: `r2_h = sum P(2+ | ball, today's park) / sum P(2+ | ball, avg park)`,
   shrunk to the league's ratio with 60 balls. `r2_lg` is the same ratio over every hitter's balls, which is the
   generic park factor this machinery implies.
4. Plugged into the local mechanistic base unfitted: per-PA single and 2+ base probabilities scaled by r1 and r2,
   P(TB>=2) recomputed with the same PA-count mix.

**Data and keys**: batter = MLBAM id; park = home team of the game_pk, with era fixes (Coliseum 2024, Sacramento
2025-26, Steinbrenner 2025, Camden 2025+ after the LF wall move) and neutral-site games dropped. Ball model and
park shifts use balls dated before the 1st of the month; the hitter profile uses balls dated before day d.
No pitcher key anywhere.

## Results

Ball level (`ball_level_check.py`, log loss on the next 2-4 months, never seen in fitting; `reports/ball_level_check_output.txt`): park x zone beats
one-number-per-park in all 4 windows, by about 4-5x the gain the single park factor gives over no park. Parks
really do treat different batted balls differently. Examples (hard flies, odds of 2+ bases vs the average park):
Fenway LF/LC 3.5-5.5x but RF line 0.36x; Houston LF line 4.9x; Yankee Stadium RC/RF 1.6x but LC 0.43x;
Camden (2025+) LF 0.52x. Full table: `reports/park_zone_table.md`.

Baltimore: this measure has Camden at 0.94 for 2+ bases per ball in play; the production `pkf` has it at 1.06.

Hitter-game level (top-N hit rate on P(TB>=2), day-clustered bootstrap):

| | 2025 top-1000 | 2025 Jul-Sep top-1000 | 2026 Jul-Oct top-1000 |
|---|---|---|---|
| base, no park | 47.5% | 45.4% | 44.9% |
| base x production pkf | n/a | n/a | 44.1% |
| base x zone park factor (generic) | 48.5% | 46.6% | 45.9% |
| base x hitter spray x park | 48.3% | 46.5% | 45.4% |

* **Hitter-specific spray x park over the generic zone park factor: no measurable gain.** 2025 top-1000 −0.04pp
  (95% −1.1 to +0.9), 2025 Jul-Sep −0.2pp, 2026 holdout +0.3pp (−0.9 to +1.4). Added as a term to the production
  logistic: −0.06pp. Mechanism check (no TB target): within a hitter-season, the generic park term predicts his
  2+ base rate per ball in play (coef 0.83 ± 0.11, 1.0 = perfect), the hitter-specific part doesn't (−0.19 ± 0.46).
* Why: a hitter's deviation from the park's generic effect is small (sd 1.3% on 2+ bases per ball in play,
  extremes about ±7% at Fenway/Houston), because every hitter sprays the whole field and most balls (grounders,
  popups, routine flies) don't care about the park. Isaac Paredes at Houston +6.8% is the kind of case that does
  show up, but it's too rare to move the top of the board.
* **What did help is the zone-built park factor itself.** Unfitted, it beats the production `pkf` on 2026
  (top-1000 +0.6 to +0.7pp, P(>0) ~75%), and beats no park in clean 2025 (+1.0pp). Used *alongside* pkf in the
  production logistic, 2026 holdout top-1000 47.0% vs 45.6% (+0.86pp, 95% −0.8 to +2.4, P(>0) 84%); top-500 −0.2pp.
  Not significant, and that's a look at the worn holdout, so treat it as a candidate to confirm on 2023.

## Follow-up (12-06): player-level and 2023

* **Sparse player-level edges** (`sparse_check.py`): applying the spray edge only where it's big (|edge| >= 2/3/5%)
  or stable across months changes top-1000 by -0.15 to +0.2pp in 2025 and 2026. Where the edge says +3% or more,
  hitters actually got 1.03x the plain park expectation (95% 0.96-1.10); at +5%, 0.91x. A shrunk empirical
  hitter x park record: 2026 top-1000 +1.4pp but 2025 top-500 -1.8pp. Not adopted.
* **2023, scored from scratch** (`evaluate_season.py`, base built from 2022 only): one number per park (Statcast,
  this machinery) over no park +2.6pp top-1000 (95% +0.3 to +4.8). Park x zone over one number +0.25pp
  (-0.6 to +1.3). Hitter spray over zone -0.5pp. 2025 gave the same pattern: +0.7, +0.26, -0.04.
  So the replicated win is a Statcast park factor in the base; zones add a small, consistent but unproven
  +0.25pp; the hitter-specific layer adds nothing.

## Guesses and caveats

* Zones (5x5), penalties (park 100, zone 15) and half-life were picked on ball-level log loss through mid-2025/26,
  not on the TB target. 7x7 zones did about the same.
* Park shifts aren't time-decayed, so a park's 2024 balls count as much as this year's (Camden is split by era).
* The park effect includes the home team's outfield defense and typical weather, not just the fences.
* ~3-5% of hitter-games have no spray row (first game of a new hitter etc.) and get r = 1.
* One look at the 2026 holdout for this feature (two runs of `evaluate.py`, the second only added comparisons).
