"""Pitcher location consistency: does the heat-map matchup work better vs starters whose location map is stable
start to start (prior season)? Consistency = mean total-variation distance between each start's class x location
mix and his season mix (per batter side, starts with 40+ pitches to that side). Low = consistent."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa, pit = Mx.pa, Mx.pit
pit['game_pk'] = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['game_pk']).game_pk.values
def consistency(y):
    p = pit[(pit.year == y) & pit.pgcell.notna()]
    g = p.groupby(['pitcher', 'stand', 'game_pk']).pgcell.value_counts(normalize=True).rename('u').reset_index()
    n = p.groupby(['pitcher', 'stand', 'game_pk']).size().rename('n'); g = g.join(n, on=['pitcher', 'stand', 'game_pk']); g = g[g.n >= 40]
    s = p.groupby(['pitcher', 'stand']).pgcell.value_counts(normalize=True).rename('us').reset_index()
    full = g.pivot_table(index=['pitcher', 'stand', 'game_pk'], columns='pgcell', values='u', fill_value=0)
    ss = s.pivot_table(index=['pitcher', 'stand'], columns='pgcell', values='us', fill_value=0)
    ss = ss.reindex(full.index.droplevel(2)); ss.index = full.index
    tv = 0.5 * (full - ss.reindex(columns=full.columns, fill_value=0)).abs().sum(axis=1)
    c = tv.groupby(level=[0, 1]).agg(['mean', 'size']); return c[c['size'] >= 5]['mean'].rename('tv')
rows = []
for ty in (2023, 2024, 2025, 2026):
    tr = pa[pa.year < ty]; o = tr.game_pk % 2 == 1
    t2, _, _ = tau2(effects(tr[o], 'pgcell'), effects(tr[~o], 'pgcell'), 'pgcell')
    P = shrink(effects(tr, 'pgcell'), t2)[['batter', 'pgcell', 'post']]; U = Mx.usage(ty - 1, 'pgcell')
    te = pa[(pa.year == ty) & (pa.vs_st == 1)].copy()
    sc = te[['batter', 'pitcher', 'stand']].drop_duplicates().merge(U, on=['pitcher', 'stand']).merge(P, on=['batter', 'pgcell']); sc['c'] = sc.lift * sc.post
    te = te.join(sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s'), on=['batter', 'pitcher', 'stand']).join(consistency(ty - 1), on=['pitcher', 'stand']).dropna(subset=['s', 'tv'])
    te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean'); te['ty'] = ty; rows.append(te)
T = pd.concat(rows); T['grp'] = pd.qcut(T.tv, 3, labels=['consistent', 'middle', 'erratic'])
for (k), d in T.groupby('grp'):
    x = d.s - d.s.mean(); print(f'{k}: heat-map slope {(x*d.y).sum()/(x*x).sum():.2f}, PAs {len(d)}, by year', {y: round(((dd.s-dd.s.mean())*dd.y).sum()/((dd.s-dd.s.mean())**2).sum(), 2) for y, dd in d.groupby('ty')})
X = np.c_[np.ones(len(T)), T.s, T.s * (T.tv - T.tv.mean())]; b = np.linalg.lstsq(X, T.y, rcond=None)[0]
rng = np.random.default_rng(8); days = T.game_date.unique(); ix = T.groupby('game_date').indices
B = [np.linalg.lstsq(X[ii], T.y.values[ii], rcond=None)[0][2] for ii in (np.concatenate([ix[d] for d in rng.choice(days, len(days))]) for _ in range(150))]
print(f'interaction s x erratic-ness: {b[2]:+.1f} (90% CI {np.percentile(B,5):+.1f}..{np.percentile(B,95):+.1f}), sd tv {T.tv.std():.3f}')
