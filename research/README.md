# Research: player-level edges for the over-1.5 total bases model

Offseason research code and results. None of this changes the production model.

- `edge_hunt/`: player-by-player edge hunt (heat maps, pitch type, platoon, location, times through order).
  - `research_queue.md`: every item tested, with the one-line result (start here).
  - `code/`: scripts. `lib.py` (effects + shrinkage), `matchup.py`, `scan.py` (daily lineup scan),
    `profiles.py` (validated per-hitter split profiles), `indiv.py` / `nullcheck.py` (individual repeat test with sign-flip null).
  - `results/`: summaries (`indiv_families.md`, `indiv_location.md`, `handed_profiles.md`, `league_digest.md`, ...) and small result tables.
  - `reports/`: lineup scan reports.
  - Expects a Statcast cache built by `code/build.py` (not committed; ~120 MB).
- `defense_dir/`: weak-defense / pull-air park-fit tags and fielder ratings (`report.md`).
- `picks_mock/`: daily picks page mock (`index.html`, built by `build_mock.py`).
