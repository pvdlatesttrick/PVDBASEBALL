"""Shrinkage strength: gate the handed heat-map score at x1, x1.5, x2 on 2023 and 2025 vs Mbase (unfitted)."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *; from gatelib import gate, load_base
pa, pit = Mx.pa, Mx.pit
pit['p_throws'] = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['p_throws']).p_throws.values
for d in (pa, pit): d['hcell'] = np.where(d.pgcell.notna(), d.pgcell.astype(str) + ':' + d.p_throws.astype(str), None)
F = 'hcell'
for ty in (2023, 2025):
    tr = pa[pa.year < ty]; o = tr.game_pk % 2 == 1
    t2, _, _ = tau2(effects(tr[o], F), effects(tr[~o], F), F)
    P = shrink(effects(tr, F), t2)[['batter', F, 'post']]; U = Mx.usage(ty - 1, F)
    key = pa[pa.year == ty][['game_pk', 'batter', 'st', 'stand']].drop_duplicates(['game_pk', 'batter']).rename(columns={'st': 'pitcher'})
    sc = key[['batter', 'pitcher', 'stand']].drop_duplicates().merge(U, on=['pitcher', 'stand']).merge(P, on=['batter', F]); sc['c'] = sc.lift * sc.post
    key = key.join(sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s'), on=['batter', 'pitcher', 'stand']).fillna({'s': 0})
    M = load_base(ty)
    for k in (1.0, 1.5, 2.0):
        gate(M, key.assign(d=key.s * 2.6 * 0.28 * k)[['game_pk', 'batter', 'd']], f'{ty} handed map x{k}', ty=ty, kind='p')
