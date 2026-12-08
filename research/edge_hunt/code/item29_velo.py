"""Velocity inside the heat map: split hard-stuff cells by velo band (<93, 93-96, 96+) on top of the handed
class x location map. Transfer 2023-26 vs the plain handed map; plus reliability of the velo split for up-zone cells."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa, pit = Mx.pa, Mx.pit
x = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['p_throws', 'release_speed'])
for c in x: pit[c] = x[c].values
for d in (pa, pit):
    d['hcell'] = np.where(d.pgcell.notna(), d.pgcell.astype(str) + ':' + d.p_throws.astype(str), None)
    vb = pd.cut(d.release_speed, [0, 93, 96, 120], labels=['v1', 'v2', 'v3']).astype(str)
    d['vcell'] = np.where(d.pcls == 'hard', d.hcell.astype(str) + ':' + vb, d.hcell)
    d.loc[d.hcell.isna(), 'vcell'] = None
up = pa[(pa.pcls == 'hard') & pa.cell.astype(str).str.startswith('hi')].copy()
up['vb'] = pd.cut(up.release_speed, [0, 93, 96, 120], labels=['<93', '93-96', '96+']).astype(str)
o = up.game_pk % 2 == 1
print('hard-up-zone damage by velo band, player-specific signal:', tau2(effects(up[o], 'vb'), effects(up[~o], 'vb'), 'vb', 15))
for ty in (2023, 2024, 2025, 2026):
    te = pa[(pa.year == ty) & (pa.vs_st == 1)].copy(); keys = te[['batter', 'pitcher', 'stand']].drop_duplicates()
    tr = pa[pa.year < ty]; oo = tr.game_pk % 2 == 1; r = {}
    for g in ['hcell', 'vcell']:
        t2, _, _ = tau2(effects(tr[oo], g), effects(tr[~oo], g), g, 15)
        P = shrink(effects(tr, g), t2)[['batter', g, 'post']]; U = Mx.usage(ty - 1, g)
        sc = keys.merge(U, on=['pitcher', 'stand']).merge(P, on=['batter', g]); sc['c'] = sc.lift * sc.post
        te = te.join(sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s_' + g), on=['batter', 'pitcher', 'stand'])
    te = te.dropna(subset=['s_hcell', 's_vcell']); te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean')
    print(ty, {g: round(1000 * np.corrcoef(te['s_' + g], te.y)[0, 1], 2) for g in ['hcell', 'vcell']}, flush=True)
