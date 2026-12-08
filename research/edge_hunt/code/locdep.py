"""Is 'location dependence' a stable hitter trait (some hitters live or die by where the pitch is)?
Per hitter: signal variance of his heat-map cell effects = mean over cells of e_a*e_b (two independent halves),
which is unbiased (noise cancels). Then: is that trait itself stable across separate data (2022-24 vs 2025-26)?"""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *
pa = load(); F = 'pgcell'
pa[F] = np.where(pa.pcls.notna() & pa.cell.notna(), pa.pcls + ':' + pa.cell, None)
def trait(d):
    o = d.game_pk % 2 == 1
    a = effects(d[o], F); c = effects(d[~o], F)
    m = a.merge(c, on=['batter', F], suffixes=('a', 'c')); m = m[(m.na >= 8) & (m.nc >= 8)]
    m['p'] = m.ea * m.ec; w = m.groupby('batter').agg(v=('p', 'mean'), cells=('p', 'size'), n=('na', 'sum'))
    return w[w.cells >= 15]
A = trait(pa[pa.year <= 2024]); B = trait(pa[pa.year >= 2025])
m = A.join(B, lsuffix='_old', rsuffix='_new').dropna()
print('hitters', len(m), 'corr of location-dependence trait old vs new:', round(m.v_old.corr(m.v_new), 3),
      ' spearman', round(m.v_old.rank().corr(m.v_new.rank()), 3))
names = pd.read_parquet(f'{CACHE}/batter_names.parquet').set_index('batter').name
m['name'] = m.index.map(names); m['sd_old'] = np.sqrt(m.v_old.clip(0)); m['sd_new'] = np.sqrt(m.v_new.clip(0))
m['rank_old'] = m.v_old.rank(ascending=False); m['rank_new'] = m.v_new.rank(ascending=False)
print(m.loc[[671277, 670623], ['name', 'sd_old', 'sd_new', 'rank_old', 'rank_new']] if 671277 in m.index else 'Garcia missing')
print(len(m))
# top-quintile in old: are they still above median in new?
q = m.v_old >= m.v_old.quantile(0.8)
print('top-20% old: share above median new', round((m[q].v_new > m.v_new.median()).mean(), 2))
print(m.sort_values('v_old', ascending=False).head(10)[['name', 'sd_old', 'sd_new', 'rank_new']].round(3))
