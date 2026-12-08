"""Finer pitch classes in the heat-map matchup: 8 pitch types x 9 cells (fcell) vs 3 classes x 9 cells (pgcell).
Chronological tests 2023-2026, same harness as matchup.py; compare slope and predictive corr."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
for d in (Mx.pa, Mx.pit):
    d['fcell'] = np.where(d.pg.notna() & d.cell.notna(), d.pg + ':' + d.cell, None)
    # middle ground: hard split into FF vs SI/FC, breaking into SL/SW vs CB
    m = d.pg.map({'FF': 'ff', 'SI': 'sink', 'FC': 'sink', 'SL': 'slide', 'SW': 'slide', 'CB': 'curve', 'CH': 'off', 'SPL': 'off'})
    d['mcell'] = np.where(m.notna() & d.cell.notna(), m + ':' + d.cell, None)
def corr_run(f, ty, tr):
    r = Mx.run(f, ty, tr, ty - 1); return r
rows = []
for f in ['pgcell', 'mcell', 'fcell']:
    for ty in (2023, 2024, 2025, 2026):
        r = corr_run(f, ty, list(range(2022, ty))); rows.append(r)
R = pd.DataFrame(rows); pd.set_option('display.width', 200)
print(R[['family', 'test', 'tau', 'sd_s', 'slope_xtb', 'lo', 'hi']].round(3).to_string())
print(R.groupby('family').agg(mean_slope=('slope_xtb', 'mean'), mean_sd_s=('sd_s', 'mean')).round(3))
