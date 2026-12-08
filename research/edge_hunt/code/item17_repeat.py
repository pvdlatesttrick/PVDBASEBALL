"""Repeat meetings: does a hitter do better (or worse) vs a starter he has already faced in earlier games this season
and the season before? Times-through-order WITHIN a game is settled dead; this is across games.
League-level by prior-PA bucket, controlled for hitter and pitcher means; then per-hitter reliability of the slope."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *
pa = load().sort_values(['game_date', 'game_pk', 'at_bat_number'])
# prior PAs vs this pitcher in EARLIER games (same season + previous season)
g = pa.groupby(['batter', 'pitcher', 'game_pk', 'game_date', 'year']).size().rename('n').reset_index().sort_values('game_date')
g['prior_all'] = g.groupby(['batter', 'pitcher']).n.cumsum() - g.n
g['yr_start'] = g.groupby(['batter', 'pitcher', 'year']).n.cumsum() - g.n
pa = pa.merge(g[['batter', 'pitcher', 'game_pk', 'prior_all', 'yr_start']], on=['batter', 'pitcher', 'game_pk'])
d = pa[(pa.vs_st == 1) & (pa.year >= 2023)].copy()
d['y'] = d.xtb - d.groupby(['batter', 'year']).xtb.transform('mean') - (d.groupby(['pitcher', 'year']).xtb.transform('mean') - d.xtb.mean())
d['b'] = pd.cut(d.prior_all, [-1, 0, 3, 6, 10, 999], labels=['0', '1-3', '4-6', '7-10', '11+'])
t = d.groupby('b').agg(PAs=('y', 'size'), xtb_vs_expected_x100=('y', lambda v: 100 * v.mean()), se_x100=('y', lambda v: 100 * v.std() / np.sqrt(len(v))))
print(t.round(2)); 
for y, dd in d.groupby('year'):
    print(y, (dd.groupby('b').y.mean() * 100).round(2).to_dict())
# per-hitter familiarity slope: y on log1p(prior), odd/even reliability
d['f'] = np.log1p(d.prior_all)
def sl(x):
    f = x.f - x.f.mean(); return (f * x.y).sum() / (f * f).sum() if (f * f).sum() > 0 else np.nan
o = d.game_pk % 2 == 1
a = d[o].groupby('batter').apply(sl); c = d[~o].groupby('batter').apply(sl); n = d.groupby('batter').size()
m = pd.concat([a, c], axis=1).dropna(); m = m[n.reindex(m.index) >= 400]
print('per-hitter familiarity slope, odd/even corr', round(m[0].corr(m[1]), 3), 'hitters', len(m))
