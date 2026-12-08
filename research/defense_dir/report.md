# Do "Weak D where he hits" and "Pull-air, good park fit" predict 2+ TB? (2026-12-06)

**Short answer: neither tag adds anything once you compare a hitter against himself. Both should stay on the picks page as context, not as edge signals.** Fielders do matter on individual balls, mostly CF and RF, but across a whole game the effect is too small to move a pick.

## How it was tested
- **Fielder ratings come from game results, not OAA.** For each ball in play, I assigned it to a fielder's zone by spray angle (grounders to 3B/SS/2B/1B, air balls to LF/CF/RF). I then took hits and 2+ base hits minus what an (exit velo, launch angle, 5-bin direction) grid expects, removed the park x zone x batter-side effect, and averaged by fielder x zone. Ratings use **prior seasons only** and are shrunk using odd/even game splits.
- **The defense is each team's starting fielders**, taken from the first pitch of the game. Lineups are public before first pitch, so this is a fair input.
- **Hitter zone mix** is his share of balls in play by zone over prior seasons, shrunk toward the league mix for his batting side. "Direction value" is computed the same way as in the edge hunt (dirq).
- **Seasons scored:** 2023, 2024 and 2025. Base model files: Mbase 2023 and 2025 already existed, and I built 2024 from scratch with build_mbase_any. I did not look at the 2026 holdout.
- **Statistics:** shifts are applied unfitted, mechanism slope 1.0 means "works as sized", and confidence intervals are 90% day-clustered bootstrap.

## Results
**1. The fielder ratings are real when you look at individual balls.** I took each fielder's prior-season rating and checked whether it predicted what happened on balls in his zone the next season. A slope of 1 means the rating carried over at full size.

| | 2+ bases | any hit |
|---|---|---|
| All balls, pooled 2023-25 | 0.81 ± 0.09 | 0.77 ± 0.09 |
| CF | 0.95 ± 0.24 | 0.89 ± 0.23 |
| RF | 0.80 ± 0.21 | 0.66 ± 0.23 |
| LF | 0.27 ± 0.25 | 0.18 ± 0.19 |
| 3B | -0.05 ± 0.21 | 0.17 ± 0.24 |
| Pulled air balls | 0.49 ± 0.25 | 0.20 ± 0.21 |

- **Range in CF and RF on gap balls carries over from year to year.** LF and 3B ratings mostly don't, and pulled fly balls barely depend on the fielder. They are mostly home runs, routine outs or wall balls.
- **The "pull-air hitter vs weak LF" story is backwards.** On pulled air balls from the top direction-value quintile of hitters, the weakest-rated fielders allowed *fewer* extra bases than expected (-1.1 per 100 balls).

**2. At the game level the defense effect is tiny.** Team defense shifts the 2+ TB probability with an sd of about 0.4pp. The hitter-specific "where he hits" part has an sd of about 0.06pp.
- **Mechanism slopes for the hitter-specific part bounce around:** -4.7 in 2023, -0.7 in 2024 and +8.1 in 2025. That is noise.
- **Generic team defense:** slope 0.48 within park x side x season (CI -0.2..1.2).
- **Top picks don't improve.** Top-1000 changed by -1.0pp in 2023, -0.4pp in 2024 and -1.0pp in 2025, with every CI crossing 0. This matches the Dec 3 result.

**3. "Weak D where he hits".** I tested this on top-10% direction hitters in their top-10% hitter-specific weak-defense games, compared with the same group in their bottom-half games.
- **Pooled result:** +1.2pp (CI -0.7..+3.5).
- **By season:** +0.9pp in 2023, +3.2pp in 2024 and -0.1pp in 2025.
- **Verdict:** not confirmed.

**4. "Pull-air, good park fit".** I tested this on top-10% direction hitters in their top-10% hitter-specific park-fit games.
- **The raw result looks good.** The tag beats the rest by +2.3pp after removing park x side x season x home/away (CI +0.5..+3.9), and it is positive in all three seasons. Leaving any single hitter out keeps it between +1.9 and +2.8pp.
- **The lift disappears within the same hitter-season:** +0.45pp (CI -0.9..+2.0), with 2023 +1.3, 2024 +0.8 and 2025 -0.8.
- **Why:** the tag fires mostly for pull hitters who already beat the base model everywhere (José Ramírez in Cleveland, Paredes in Tampa Bay and Houston, Altuve in Houston). The direction term is missing from Mbase, and the park adds no extra lift on top of it. Across all hitters the within-hitter gap is -0.26pp (CI -1.0..+0.4).

## Player-level notes (keep as context; game counts are small, so a single number per hitter is noisy)
- **José Ramírez, home park fit at Cleveland (186 tagged games):** 51% TB2+ vs 41% model, and an adjusted +4.9pp over his own other games. His tagged-game residual was above his untagged one in all three seasons (+2, +4 and +8pp). He is the best real example of park fit, worth a flag.
- **Paredes:** beats the model in tagged and untagged games alike, so the park tag is not where his edge comes from. The direction term covers him.
- **Altuve at Houston:** the gap is small (+1.9pp). **Bregman** at Houston and Boston is negative (-5pp).
- **Weak-D tag, positive hitters (noisy, 20-100 games each):** Varsho (+25pp, 28 games), Buxton (+12pp, 62 games), Danny Jansen (+16pp, 50 games), Paredes (+9pp, 98 games).
- **Weak-D tag, negative hitters:** Profar (-13pp), Arenado (-6pp), Semien (-6pp), Altuve (-5pp).

**Fielders to know (ratings through 2026, change in 2+ base hits per 100 balls in his zone).** The CF and RF ratings are the ones that carry over.
- **Weakest CF:** Dane Myers (CIN) +1.1, Oneil Cruz (PIT) +0.9, Trent Grisham (NYY) +0.9, Kyle Isbel (KC) +0.7, Leody Taveras (BAL) +0.7.
- **Best CF:** Pete Crow-Armstrong (CHC) -1.7, Varsho (TOR) -1.1, Brenton Doyle (COL) -1.1.
- **Weakest RF:** Troy Johnston (COL) +1.2, Tyler Freeman (COL) +0.9, Brandon Nimmo (TEX) +0.7.
- **Best RF:** Wilyer Abreu (BOS) -2.3, Tatis Jr. (SD) -1.3.
- **LF (low reliability):** weakest are Arozarena (SEA) +1.3 and Soto (NYM) +1.2. Best are Happ (CHC) -1.6 and Kwan (CLE) -1.0.
- **Facing the best overall defenses:** hitters ran -1.05pp vs the middle of the pack (CI -1.9..-0.1). The worst defenses showed no matching gain (-0.2pp). Possibly a small fade flag; not proven.

## Recommendation for the picks page
1. **Re-label both chips as context, not edges.** For example, "Park suits his spray" and "Weak CF/RF in his gaps".
2. **Drop the team-OAA basis of the defense chip.** It uses 2026 OAA and the LF/3B spots, which don't carry over. If it stays, build it from the CF/RF fielder ratings above, using the starting lineup.
3. **The real thing underneath both tags is the hitter's direction value.** That is already a candidate term in the edge hunt (stable, about half size, no top-N gain yet). It is not a defense or park interaction.

Code and data: /mnt/project-files/defense_dir/ (code/extract.py, defdir.py, subsets.py, parkfit.py, names.py; the ratings files; games_{2023,2024,2025}.parquet; mbase_raw_2024.parquet).
