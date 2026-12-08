"""Player-specific weighting test: give each hitter his own heat-map shrinkage strength (location-dependent
hitters get trusted more), vs one global strength. Chronological: train on seasons before the test season."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa = Mx.pa; F = 'pgcell'
def trait(d):
    o = d.game_pk % 2 == 1
    m = effects(d[o], F).merge(effects(d[~o], F), on=['batter', F], suffixes=('a', 'c'))
    m = m[(m.na >= 8) & (m.nc >= 8)]; m['p'] = m.ea * m.ec
    return m.groupby('batter').p.agg(['mean', 'size'])
for TY in (2024, 2025, 2026):
    tr = pa[pa.year < TY]; odd = tr.game_pk % 2 == 1
    t2, _, _ = tau2(effects(tr[odd], F), effects(tr[~odd], F), F)
    E = effects(tr, F); T = trait(tr)
    out = {}
    for lab, K in [('global', 0.0), ('per-hitter k=.3', 0.3), ('per-hitter k=.6', 0.6)]:
        th = (t2 + K * (T['mean'] - t2)).clip(lower=t2 * 0.25).rename('th')
        e = E.join(th, on='batter'); e['th'] = e.th.fillna(t2)
        e['post'] = e.e * e.th / (e.th + e.se ** 2)
        P = e[['batter', F, 'post']]; U = Mx.usage(TY - 1, F)
        te = pa[(pa.year == TY) & (pa.vs_st == 1)].copy()
        sc = te[['batter', 'pitcher', 'stand']].drop_duplicates().merge(U, on=['pitcher', 'stand']).merge(P, on=['batter', F])
        sc['c'] = sc.lift * sc.post; S = sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s').reset_index()
        te = te.merge(S, on=['batter', 'pitcher', 'stand']); te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean')
        x = te.s - te.s.mean()
        out[lab] = (round(np.corrcoef(te.s, te.y)[0, 1] * 1000, 2), round((x * te.y).sum() / (x * x).sum(), 2))
    print(TY, 'corr x1000, slope:', out)
