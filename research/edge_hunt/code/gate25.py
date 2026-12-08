"""Unfitted gate on 2025: does adding the heat-map matchup score to Mbase lift top-N TB>=2 hit rate?
Score uses only 2022-24 hitter data and 2024 starter usage. Adjustment fixed in advance (no fitting):
  P' = Mbase + s * 2.6 PAs * 0.33 (approx dP/dE[TB]).  Day-clustered bootstrap on the difference."""
import pandas as pd, numpy as np, sys, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
F = 'pgcell'; TY = int(sys.argv[1]) if len(sys.argv) > 1 else 2025
pa = Mx.pa; tr = pa[pa.year < TY]; odd = tr.game_pk % 2 == 1
t2, _, _ = tau2(effects(tr[odd], F), effects(tr[~odd], F), F)
P = shrink(effects(tr, F), t2)[['batter', F, 'post']]
U = Mx.usage(TY - 1, F)
key = pa[(pa.year == TY)][['game_pk', 'batter', 'st', 'stand']].drop_duplicates(['game_pk', 'batter'])
sc = key[['batter', 'st', 'stand']].drop_duplicates().rename(columns={'st': 'pitcher'}).merge(U, on=['pitcher', 'stand']).merge(P, on=['batter', F])
sc['c'] = sc.lift * sc.post
S = sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s').reset_index().rename(columns={'pitcher': 'st'})
key = key.merge(S, on=['batter', 'st', 'stand'], how='left')
if TY == 2025:
    M = pd.read_parquet('/mnt/user-data/uploads/baseball-model/rebuild-2026-12-05/mbase_raw_2025.parquet')[['game_pk', 'batter', 'gd', 'hit', 'Mbase']].rename(columns={'Mbase': 'B'})
else:
    M = pd.read_parquet('/mnt/user-data/uploads/baseball-model/rebuild-2026-12-05/frame_true.parquet')[['game_pk', 'batter', 'gd', 'hit', 'Mwk', 'npa']].rename(columns={'Mwk': 'B'})
    M = M[M.npa >= 3]
M = M.merge(key[['game_pk', 'batter', 's']], on=['game_pk', 'batter'], how='left')
print('coverage', M.s.notna().mean().round(3), 'rows', len(M))
M['s'] = M.s.fillna(0); M['A'] = M.B + M.s * 2.6 * 0.33
M['gd'] = pd.to_datetime(M.gd)
def topn(d, col, n):
    return d.nlargest(n, col).hit.mean()
rng = np.random.default_rng(1)
for lab, d in [('full season', M), ('Jul-Oct', M[M.gd.dt.month >= 7])]:
    days = d.gd.unique(); g = {k: v for k, v in d.groupby('gd')}
    for n in (500, 1000):
        base, adj = topn(d, 'B', n), topn(d, 'A', n)
        bs = []
        for _ in range(300):
            dd = pd.concat([g[k] for k in rng.choice(days, len(days))])
            bs.append(topn(dd, 'A', n) - topn(dd, 'B', n))
        ov = len(set(d.nlargest(n, 'B').index) & set(d.nlargest(n, 'A').index))
        print(f'{TY} {lab} top{n}: base {base:.3f}  +heatmap {adj:.3f}  diff {adj-base:+.4f}  90% CI {np.percentile(bs,5):+.4f}..{np.percentile(bs,95):+.4f}  overlap {ov}/{n}')
# calibration-style check over all games: slope of hit residual on adjustment
x = M.A - M.B; y = M.hit - M.B
print('slope of (hit - base) on adjustment:', round((x * (y - y.mean())).sum() / (x * (x - x.mean())).sum(), 2))
days = M.gd.unique(); g = {k: v for k, v in M.groupby('gd')}; bs = []
for _ in range(300):
    dd = pd.concat([g[k] for k in rng.choice(days, len(days))]); x = dd.A - dd.B; y = dd.hit - dd.B
    bs.append((x * (y - y.mean())).sum() / (x * (x - x.mean())).sum())
print('slope 90% CI', np.percentile(bs, [5, 95]).round(2))
M['q'] = pd.qcut((M.A - M.B).rank(method='first'), [0, .05, .5, .95, 1], labels=['bot5', 'mid-lo', 'mid-hi', 'top5'])
print(M.groupby('q').agg(n=('hit', 'size'), adj_pp=('A', lambda a: 0), hit=('hit', 'mean'), base=('B', 'mean')).assign(resid=lambda t: t.hit - t.base).round(4))
