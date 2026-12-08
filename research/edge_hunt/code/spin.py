"""PVD idea: a hitter who mashes a zone but can't handle spin loses that edge vs a pitcher who commands breaking balls.
Chronological (train seasons < test season). For each test PA vs the true starter:
  s      = additive heat-map score (pitch class x location; already includes breaking balls by location)
  s_pos  = the part of s from hard-stuff cells (his zone edge on fastballs)
  W      = hitter spin weakness: shrunk (xTB vs breaking-ending PAs minus his norm) and (whiff% per swing on breaking minus his norm)
  Q      = pitcher spin: breaking usage share vs that side, and breaking 'command' = share of his breaking balls in the
           low/away chase cells; plus breaking whiff rate induced. Prior season.
Tests: does W x Q add beyond s?  does the hard-stuff edge s_pos shrink vs high-Q pitchers for spin-weak hitters?"""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa, pit = Mx.pa, Mx.pit; F = 'pgcell'
x = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['swing', 'whiff', 'batter'])
for c in x: pit[c] = x[c].values
rows = []
for ty in (2023, 2024, 2025, 2026):
    tr = pa[pa.year < ty]; odd = tr.game_pk % 2 == 1
    t2, _, _ = tau2(effects(tr[odd], F), effects(tr[~odd], F), F)
    Pp = shrink(effects(tr, F), t2)[['batter', F, 'post']]
    # hitter spin weakness (xTB) via pcls family
    tc, _, _ = tau2(effects(tr[odd], 'pcls'), effects(tr[~odd], 'pcls'), 'pcls')
    Wx = shrink(effects(tr, 'pcls'), tc); Wx = Wx[Wx.pcls == 'brk'].set_index('batter').post.rename('Wx')
    # whiff on breaking per swing, vs his whiff on other pitches, shrunk
    pt = pit[(pit.year < ty) & (pit.swing == 1)]
    g = pt.groupby(['batter', pt.pcls == 'brk']).whiff.agg(['mean', 'size']).unstack()
    g.columns = ['wo', 'wb', 'no', 'nb']; g = g.dropna(); g['d'] = g.wb - g.wo
    g['k'] = g.nb / (g.nb + 150); Ww = (g.d - g.d.mean()) * g.k; Ww.name = 'Ww'
    # pitcher spin quality, prior season, vs side
    pp = pit[pit.year == ty - 1]
    n = pp.groupby(['pitcher', 'stand']).size()
    Q = pd.DataFrame({'q_use': pp.groupby(['pitcher', 'stand']).pcls.apply(lambda s: (s == 'brk').mean())})
    br = pp[pp.pcls == 'brk']
    Q['q_cmd'] = br.groupby(['pitcher', 'stand']).cell.apply(lambda s: s.isin(['lo-aw', 'lo-md', 'lo-in']).mean())
    bs = br[br.swing == 1]; Q['q_whiff'] = bs.groupby(['pitcher', 'stand']).whiff.mean()
    Q = Q[n.reindex(Q.index) >= 300]
    U = Mx.usage(ty - 1, F)
    te = pa[(pa.year == ty) & (pa.vs_st == 1)].copy()
    sc = te[['batter', 'pitcher', 'stand']].drop_duplicates().merge(U, on=['pitcher', 'stand']).merge(Pp, on=['batter', F])
    sc['c'] = sc.lift * sc.post; sc['hard'] = sc[F].str.startswith('hard')
    S = sc.groupby(['batter', 'pitcher', 'stand']).agg(s=('c', 'sum'))
    S['s_pos'] = sc[sc.hard].groupby(['batter', 'pitcher', 'stand']).c.sum()
    te = te.join(S, on=['batter', 'pitcher', 'stand']).join(Q, on=['pitcher', 'stand']).join(Wx, on='batter').join(Ww, on='batter')
    te = te.dropna(subset=['s', 's_pos', 'q_use', 'q_cmd', 'q_whiff', 'Wx', 'Ww'])
    te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean'); te['ty'] = ty
    rows.append(te)
T = pd.concat(rows)
z = lambda v: (v - v.mean()) / v.std()
T['Q'] = z(z(T.q_use) + z(T.q_cmd) + z(T.q_whiff))        # spin-pitcher index
T['W'] = z(-z(T.Wx) + z(T.Ww))                            # spin-weak hitter index (+ = weaker vs spin)
T['WQ'] = T.W * T.Q
T['spos_WQ'] = T.s_pos * (T.W > 0.5) * (T.Q > 0.5)
cols = ['s', 'W', 'Q', 'WQ', 'spos_WQ']
def fit(d):
    X = np.c_[np.ones(len(d)), d[cols].values]; return np.linalg.lstsq(X, d.y.values, rcond=None)[0][1:]
b = fit(T); rng = np.random.default_rng(2); days = T.game_date.unique(); idx = T.groupby('game_date').indices
B = np.array([fit(T.iloc[np.concatenate([idx[d] for d in rng.choice(days, len(days))])]) for _ in range(200)])
print('pooled 2023-26, PAs', len(T))
for i, c in enumerate(cols):
    print(f'  {c:8s} coef {b[i]:+.4f}  90% CI {np.percentile(B[:,i],5):+.4f}..{np.percentile(B[:,i],95):+.4f}')
for ty, d in T.groupby('ty'):
    print(ty, dict(zip(cols, fit(d).round(4))))
# plain-language cut: spin-weak hitters, by pitcher spin tercile: realized xTB vs own mean
T['Qt'] = pd.qcut(T.Q, 3, labels=['low spin', 'mid', 'high spin']); T['Wt'] = pd.qcut(T.W, [0, .2, .8, 1], labels=['good vs spin', 'avg', 'bad vs spin'])
print((T.pivot_table(index='Wt', columns='Qt', values='y', aggfunc='mean') * 100).round(2))
# zone edge for spin-weak hitters: positive hard-stuff edge games, by pitcher spin
e = T[(T.s_pos > T.s_pos.quantile(0.8))]
print('top-20% hard-zone edge PAs: xTB vs own mean (x100) by hitter spin x pitcher spin'); print((e.pivot_table(index='Wt', columns='Qt', values='y', aggfunc='mean') * 100).round(2)); print(e.pivot_table(index='Wt', columns='Qt', values='y', aggfunc='size'))
T[['ty', 'batter', 'pitcher', 'W', 'Q', 's', 's_pos']].drop_duplicates(['ty', 'batter', 'pitcher']).to_parquet('/root/eh/spin_T.parquet')
