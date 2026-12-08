"""Item 33 (individual): which hitters get better/worse the 3rd+ time facing the starter vs 1st-2nd, net of the
league TTO effect? Also: does each hitter's heat-map matchup edge fade 3rd time? (per-hitter repeat)."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *; from indiv import repeat
pa = load(); pa = pa[pa.vs_st == 1].copy()
pa = pa.sort_values(['game_pk', 'batter', 'at_bat_number'])
pa['tto'] = pa.groupby(['game_pk', 'batter']).cumcount() + 1
pa['t3'] = np.where(pa.tto >= 3, 'late', 'early')
for v in ('xtb', 'k'): pa[v] = pa[v].astype(float) - pa.groupby(['pitcher', 'year'])[v].transform('mean') + pa[v].mean()  # net of starter quality
print('league xTB/PA by TTO:', pa.groupby('tto').xtb.mean().round(3).head(4).to_dict())
for y, big in (('xtb', 0.06), ('k', 0.05)):
    H, o, e = repeat(pa, 't3', 'late', 'early', y=y, minn=25, big=big, label=f'3rd+ time minus 1st-2nd, {y}')
    print(f'  total every-season repeaters {o} vs {e:.1f} chance')
    S = H[H.every & (H.gap.abs() >= big) & (H.seasons >= 4)].sort_values('gap')
    print(S[['name', 'gap', 'agree', 'seasons', 'nA', 'nB']].round(3).to_string())
    H.to_parquet(f'/mnt/project-files/edge_hunt/indiv_tto_{y}.parquet')
