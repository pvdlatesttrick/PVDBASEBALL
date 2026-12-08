"""Two-strike matchups: hitter's 2-strike heat map (pitch class x location, terminal pitch with 2 strikes) vs the
starter's 2-strike (put-away) usage. Chronological tests 2023-26. Also: does it add to the all-count score?"""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa, pit = Mx.pa, Mx.pit
p2 = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['strikes'])
pit['strikes'] = p2.strikes.values
for d in (pa, pit):
    d['tcell'] = np.where(d.strikes == 2, d.pgcell, None)
def score(f, ty, filt=None):
    tr = pa[pa.year < ty]; odd = tr.game_pk % 2 == 1
    t2, r, n = tau2(effects(tr[odd], f), effects(tr[~odd], f), f)
    P = shrink(effects(tr, f), t2)[['batter', f, 'post']]; U = Mx.usage(ty - 1, f)
    te = pa[(pa.year == ty) & (pa.vs_st == 1)][['batter', 'pitcher', 'stand']].drop_duplicates()
    sc = te.merge(U, on=['pitcher', 'stand']).merge(P, on=['batter', f]); sc['c'] = sc.lift * sc.post
    return sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s_' + f), (np.sqrt(max(t2, 0)), r)
for ty in (2023, 2024, 2025, 2026):
    s1, i1 = score('pgcell', ty); s2, i2 = score('tcell', ty)
    te = pa[(pa.year == ty) & (pa.vs_st == 1)].copy()
    te = te.join(s1, on=['batter', 'pitcher', 'stand']).join(s2, on=['batter', 'pitcher', 'stand']).dropna(subset=['s_pgcell', 's_tcell'])
    te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean')
    t2s = te[te.strikes == 2]
    X = np.c_[np.ones(len(te)), te.s_pgcell, te.s_tcell]; b = np.linalg.lstsq(X, te.y, rcond=None)[0]
    X2 = np.c_[np.ones(len(t2s)), t2s.s_pgcell, t2s.s_tcell]; b2 = np.linalg.lstsq(X2, t2s.y, rcond=None)[0]
    print(ty, f'2-strike family sd {i2[0]:.3f} r {i2[1]:.2f} | all PAs: coef all-count {b[1]:.2f}, 2-strike {b[2]:.2f} | 2-strike PAs only: all-count {b2[1]:.2f}, 2-strike {b2[2]:.2f} | sd tcell {te.s_tcell.std():.4f}')
