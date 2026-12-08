import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa, pit = Mx.pa, Mx.pit
x = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['pfx_x', 'pfx_z', 'p_throws'])
for c in x: pit[c] = x[c].values
for d in (pa, pit):
    side = np.where(d.p_throws == 'R', -d.pfx_x, d.pfx_x)
    mv = np.select([side > 0.5, side < -0.5], ['glove', 'arm'], 'straight') + '_' + np.select([d.pfx_z > 1.0, d.pfx_z < 0.0], ['rise', 'drop'], 'flat')
    d['mvz'] = np.where(d.pfx_x.notna() & d.cell.notna(), mv + ':' + d.cell.astype(str).str[:2], None)
def score(f, ty):
    tr = pa[pa.year < ty]; odd = tr.game_pk % 2 == 1
    t2, r, n = tau2(effects(tr[odd], f), effects(tr[~odd], f), f)
    P = shrink(effects(tr, f), t2)[['batter', f, 'post']]; U = Mx.usage(ty - 1, f)
    te = pa[(pa.year == ty) & (pa.vs_st == 1)][['batter', 'pitcher', 'stand']].drop_duplicates()
    sc = te.merge(U, on=['pitcher', 'stand']).merge(P, on=['batter', f]); sc['c'] = sc.lift * sc.post
    return sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s_' + f)
for ty in (2023, 2024, 2025, 2026):
    te = pa[(pa.year == ty) & (pa.vs_st == 1)].copy()
    te = te.join(score('pgcell', ty), on=['batter', 'pitcher', 'stand']).join(score('mvz', ty), on=['batter', 'pitcher', 'stand']).dropna(subset=['s_pgcell', 's_mvz'])
    te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean')
    b1 = np.polyfit(te.s_mvz, te.y, 1)[0]
    X = np.c_[np.ones(len(te)), te.s_pgcell, te.s_mvz]; b = np.linalg.lstsq(X, te.y, rcond=None)[0]
    print(ty, f'movement score alone slope {b1:.2f} | together: pgcell {b[1]:.2f}, movement {b[2]:.2f} | corr of scores {te.s_pgcell.corr(te.s_mvz):.2f}')
