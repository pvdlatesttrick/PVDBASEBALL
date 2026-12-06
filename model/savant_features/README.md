# Savant features for the over-1.5-TB base (Dec 2026)

Four Savant features PVD asked to have built into the model, plus a catcher framing check. Each one is built as a
shift to the mechanistic base's per-PA single (b) and 2+ base (e) probabilities, then P(TB>=2) is recomputed with the
same PA-count mix. Nothing below is in the production model yet.

## Keys and dates (CLAUDE.md rule 1)

- Every hitter value for a game on day d uses prior seasons plus this season's days before d.
- Park = home team of the game (scheduled venue), with era ids: ATH Coliseum <=2024 vs Sacramento 2025+, TB 2025
  (Steinbrenner), BAL 2025+ (LF wall moved). Park factors use Y-3..Y-1 balls only.
- Batter side = his side vs the **true starter** (for switch hitters a function of the starter's hand, known pregame).
- Sprint speed = Savant leaderboard for the **finished prior season** (Y-1). 2022 pulled from Savant for this
  (`sprint_speed_2022.txt`: id, competitive runs, ft/s); 2024-26 from the local `lb_sprint_speed.parquet`.
- Bat tracking from raw Statcast swings (bat_speed present from 2023-07-14). Squared-up = EV >= 80% of
  1.23 x bat speed + 0.23 x pitch speed (plate speed approximated as 0.92 x release); blast = squared-up ratio x 100 +
  bat speed >= 164. Competitive swings = bat speed >= 50 mph, no bunts.
- Catcher for a game = defensive team's fielder_2 on its first pitch (lineup card, known pregame).

## What each feature is

| Feature | Built as |
|---|---|
| Pull air / direction | P(1B or 2+ \| EV, LA, 5 spray bins) minus P(\| EV, LA), averaged over the hitter's past balls (edge hunt's `dirq.py`, made as-of). Halved, because on next-season balls it delivers ~half its size (`mech_check.py`, slopes .26-.65). Raw pull-air% also tested as a fitted term. |
| Park x handedness | actual / EV-LA-expected 1B and 2+ per ball, park x batter side, shrunk (300 balls). Compared with the same thing as one number per park. |
| Sprint speed | slope of (actual - EV/LA/spray expectation) on sprint speed for each ball type, fit on prior seasons, applied through the hitter's own ball-type mix. Two versions: grounders/air, and 12 types (grounder, liner, fly, popup x pull/center/oppo). |
| Bat tracking | blast and squared-up per swing, as of d-1, shrunk (150 swings), as fitted logistic terms (cross-fit by season halves). |

How speed converts by ball type (2022-24 balls, per +1 ft/s): grounders +0.8 to +1.2pp singles; liners about -0.9pp
singles and +0.9 to +1.2pp 2+ bases (stretching singles into doubles); pulled flies +0.3pp 2+; popups and center
and opposite-field flies nothing.

## Results

Top-N hit rate on P(TB>=2), Apr 1 on, distinct hitters; differences with day-clustered bootstrap 95% CI.
2023 and 2025 are clean (base built from scratch, nothing tuned on them). 2026 = one look at the worn holdout,
production stack (Mwk + pkf + density + p4p30), both split directions.

| Feature | 2023 top-1000 | 2025 top-1000 | 2026 prod top-1000 (Jul-Oct / Mar-Jun) | Mechanism (no TB target) | Verdict |
|---|---|---|---|---|---|
| Sprint speed (over one-number park) | +0.6 (-1.3..+2.2) | +1.2 (-0.4..+3.1) | +0.3 (-1.4..+2.0) / +1.3 (-0.2..+2.8) | per-ball slope 0.6-1.0 in 2023, 2025, 2026, all CIs above 0 | **Adopt candidate.** Positive top-1000 in all 4 looks; top-500 mixed (+0.6, -0.6, +0.4, +0.6) |
| Speed, 12 ball types | same as 2-type (+/-0.3) | same | not run | | 2-type is enough |
| Direction / pull air (half size, with speed) | -0.2 alone | -0.5 alone | +0.3 / +0.2 on top of speed | real but half-strength | Pending: no top-N gain on its own |
| Raw pull-air% term | -0.4 | -0.8 | | | Dead |
| Park x handedness vs one number | -0.9 (-2.8..+0.9) | -0.1 (-1.6..+1.2) | | worse ball-level log loss than one number in 2023, 2025, 2026 | **Dead.** The side split is noise at these sample sizes |
| One-number Statcast park vs none | +2.6 (+0.1..+5.2) | +0.2 (-2.0..+2.8) | alongside pkf: +0.8 / -0.2 | | Pending (as PR 6 found) |
| Blast rate (fitted term) | +1.5 (-0.3..+3.0)* | +2.4 (-0.3..+4.1) | -0.6 (-2.3..+0.8) / +0.0 | z ~ 3.5 in both 2025 halves | Pending: good on 2025, nothing on 2026; narrows the board toward stars (116 vs 149 hitters) |
| Squared-up rate | -0.3 | -0.1 | | | Dead |
| Catcher framing (K only) | | +0.27pp K/PA per sd (CI just above 0) | +0.02pp (zero) | | Dead for 2026+ (ABS challenges) |

\* 2023 has bat tracking only from July 14, so that test is the second half only.

Full stack (one-number park + speed + half direction + blast) vs the bare base: 2023 top-1000 +3.3 (+0.1..+5.7),
2025 +3.1 (+0.2..+5.5); most of that is the park factor and speed.

## Run

Paths are the cloud copies (`/mnt/project-files/edge_hunt/cache/pa.parquet` for balls in play, staged Statcast and
`mbase_raw_*.parquet` from the Mac's `rebuild-2026-12-05/`).

    python3 bat_extract.py          # swing-level bat tracking -> bat_daily.parquet
    python3 features.py 2025        # per hitter-game features -> feat_2025.parquet (also 2023, 2026)
    python3 evaluate.py 2025        # top-N table + bootstrap (2023, 2025)
    python3 park_ball_check.py 2025 # ball-level park checks
    python3 mech_check.py 2025      # speed / direction mechanism on next-season balls
    python3 prod2026.py             # one look at the 2026 production stack
    python3 framing.py              # catcher framing, strikeouts only

Outputs from the runs reported above are in `results/`.

## In production (2026-12-06, PVD approved)

`speed_term.py` and `patch_prod.py` were copied into the Mac's `rebuild-2026-12-05/`. Pipeline: after `make_frame.py`,
run `speed_term.py` (writes `Mspd` = Mwk + sprint speed shift into `frame_true.parquet`); `fit_prod.py` now fits on
`Mspd` (`BASE='Mspd'`, stored in `prod_model.pkl`, read by `export_board.py`). The 12-05 files are kept as `*.v1205`.
Expected `fit_prod.py`: top500 47.6%, top1000 46.1%, 203 hitters, AUC .5531 (12-05: 47.0, 45.6, 196, .5534).
