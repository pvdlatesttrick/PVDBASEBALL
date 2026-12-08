"""Movement x height hunch, gated vs Mbase (2023, 2025). Unfitted: heat-map score alone vs average of heat-map and
movement-x-height scores (both estimate the same per-PA xTB shift)."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *; from gatelib import gate, load_base
pa, pit = Mx.pa, Mx.pit
x = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['pfx_x', 'pfx_z', 'p_throws'])
for c in x: pit[c] = x[c].values
for d in (pa, pit):
    side = np.where(d.p_throws == 'R', -d.pfx_x, d.pfx_x)
    mv = np.select([side > 0.5, side < -0.5], ['glove', 'arm'], 'straight') + '_' + np.select([d.pfx_z > 1.0, d.pfx_z < 0.0], ['rise', 'drop'], 'flat')
    d['mvz'] = np.where(d.pfx_x.notna() & d.cell.notna(), mv + ':' + d.cell.astype(str).str[:2], None)
def score(f, ty, keys):
    tr = pa[pa.year < ty]; odd = tr.game_pk % 2 == 1
    t2, _, _ = tau2(effects(tr[odd], f), effects(tr[~odd], f), f)
    P = shrink(effects(tr, f), t2)[['batter', f, 'post']]; U = Mx.usage(ty - 1, f)
    sc = keys[['batter', 'pitcher', 'stand']].drop_duplicates().merge(U, on=['pitcher', 'stand']).merge(P, on=['batter', f]); sc['c'] = sc.lift * sc.post
    return sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename(f)
for ty in (2023, 2025):
    key = pa[pa.year == ty][['game_pk', 'batter', 'st', 'stand']].drop_duplicates(['game_pk', 'batter']).rename(columns={'st': 'pitcher'})
    key = key.join(score('pgcell', ty, key), on=['batter', 'pitcher', 'stand']).join(score('mvz', ty, key), on=['batter', 'pitcher', 'stand'])
    f = 2.6 * 0.33; M = load_base(ty)
    gate(M, key.assign(d=key.pgcell.fillna(0) * f)[['game_pk', 'batter', 'd']], f'{ty} heat map alone', ty=ty, kind='p')
    gate(M, key.assign(d=(key.pgcell.fillna(0) + key.mvz.fillna(0)) / 2 * f)[['game_pk', 'batter', 'd']], f'{ty} heat map + movement avg', ty=ty, kind='p')
