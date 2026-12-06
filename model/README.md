# Over 1.5 total bases model (Retrosheet v1)

P(hitter gets 2+ total bases) for every **starting** hitter, walk-forward
backtested on 2024 and 2025. Built only from free Retrosheet play-by-play, so it
runs anywhere (the cloud can't reach statsapi/Savant) and doesn't depend on the
Statcast parquets. It is an independent check on the local Statcast model,
not a replacement for it.

```
pip install -r model/requirements.txt
python model/build_hitter_games.py   # ~10s after download; caches to data/retrosheet/ (gitignored)
python model/check_truncation.py     # leak test, must pass
python model/train.py                # writes model/reports/
```

## What it does

* **Data** (`build_hitter_games.py`): Retrosheet event files 2022-2025 from the
  Chadwick Bureau GitHub mirror, parsed into one row per PA, per starting
  hitter-game and per pitcher-game. Verified against known lines: Judge 2024
  704 PA / 58 HR / 392 TB, Ohtani 2024 731 PA / 54 HR / 411 TB, 2024 MLB HR 5,453.
* **Keys**: starter = Retrosheet `start` record at position 1, the true starting
  pitcher. Bullpen = all non-starters of the opposing team. Nothing keys on
  "pitcher of some PA".
* **Features** (`features.py`): exponentially decayed sums over games on
  **earlier dates only**, shrunk to league. `check_truncation.py` deletes all
  games from 2025-07-01 on and confirms no earlier feature moves.
* **Mechanistic base `mbase`**, the same shape as the local model's:
  `P(TB>=2) = sum_n P(n PA) [1 - a^n - n b a^(n-1)]` where b = P(single),
  e = P(XBH), a = 1-b-e per PA. Per-PA rates: batter vs starter hand (log5 with
  starter's allowed rate vs batter side) for the starter's share of PAs,
  batter vs opposing bullpen (last ~30 days) for the rest, times park factor.
  P(n PA) = prior seasons' distribution by lineup slot and home/away, tilted by
  the team's recent PAs per game.
* **Models**: `mbase` unfitted; `logit` = logit(mbase) + log park + wind + temp;
  `gbm` = HistGradientBoosting on ~34 prior-only features. Test 2024 fit on
  2023; test 2025 fit on 2023-24. 2022 is warm-up only.

## Results (full tables: `reports/backtest.md`, chart: `reports/calibration.png`)

All starters, full season (~43.7k rows/season, hit rate ~35.5%).

| | 2024 top1000 | 2025 top1000 | 2025 top500 | 2025 AUC | 2025 ECE |
|---|---|---|---|---|---|
| best hitter (shrunk TB/PA only) | 49.0% (21 hitters) | 46.5% (19) | 49.6% | .555 | .010 |
| mbase (no fitting) | 51.5% (92) | 49.8% (102) | 53.8% | .572 | .006 |
| logit | 51.5% (136) | 51.1% (112) | 53.8% | .574 | .006 |
| gbm | 50.4% (150) | 52.0% (168) | 54.2% | .574 | .009 |

Top-1000 vs best hitter, day-clustered bootstrap: 2025 mbase +3.7pp
(95% +0.1 to +7.0), logit +4.5 (+0.7 to +7.6), gbm +5.6 (+1.7 to +9.5).
2024 is weaker: mbase +2.7 (-0.4 to +5.8), gbm +1.5 (-2.3 to +5.4).

Calibration is good across deciles (slopes 0.92-1.07). Top-decile `mbase` is
on the line; `gbm` runs ~2-3pp hot at the very top in 2024, so prefer
`mbase`/`logit` for pricing.

Pool size matters a lot for top-N: on Jul-Oct only (~21k rows, closer to the
local model's 2026 holdout), 2025 top-1000 is mbase 47.6%, gbm 50.1%, best
hitter 43.4%. That lines up with the local model's 2025 raw Mbase number
(47.5% vs 45.7%).

## Guesses and known gaps

* Shrinkage constants and half-lives in `features.py` were set once by hand, not tuned.
* Weather (temp, wind) is the recorded game-time value, not a forecast; a small
  optimism. Lineup slot assumes the lineup is known pregame.
* Starters only, every starter kept (no 3+ PA filter), so early exits count as
  losses like real bets would. `top1000 (3+PA frame)` in the report is shown only
  for comparison and is outcome-conditioned.
* No Statcast quality (EV/LA), no whiff model, no real prices. No odds, so no ROI.
  +120 break-even is 45.45%.
* Stars dominate the top (Ohtani 86 of the 2025 gbm top-1000). They're kept, not excluded.

## Data credit

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at www.retrosheet.org.
