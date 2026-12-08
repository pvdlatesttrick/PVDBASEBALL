"""Count leverage: does a hitter's heat-map edge depend on the count (ahead vs behind) beyond his pooled map?
Reliability of the count-specific deviation (hitter x class x location x count state minus his pooled cell),
odd/even and 2022-25 vs 2026. Plus: does his zone edge (pooled score) pay more vs starters who fall behind more?"""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa = Mx.pa
pa['cs'] = np.select([pa.balls > pa.strikes, pa.strikes > pa.balls], ['ahead', 'behind'], 'even')
pa['ccell'] = np.where(pa.pgcell.notna(), pa.pgcell.astype(str) + ':' + pa.cs, None)
def devs(d):
    a = effects(d, 'ccell'); a['pgcell'] = a.ccell.str.rsplit(':', n=1).str[0]
    a = a.merge(effects(d, 'pgcell')[['batter', 'pgcell', 'e']].rename(columns={'e': 'ep'}), on=['batter', 'pgcell']); a['e'] = a.e - a.ep; return a
odd = pa.game_pk % 2 == 1
for lab, A, B in [('odd/even', pa[odd], pa[~odd]), ('2022-25 vs 2026', pa[pa.year < 2026], pa[pa.year == 2026])]:
    t, r, n = tau2(devs(A), devs(B), 'ccell'); print(f'count-specific deviation {lab}: sd {np.sqrt(max(t,0)):.4f} r {r:.3f} cells {n}')
# pitcher count tendency: share of PAs reaching a hitter's count (balls>strikes at some pitch) - use terminal-count share ahead
rows = []
for ty in (2023, 2024, 2025, 2026):
    pr = pa[pa.year == ty - 1].groupby('pitcher').agg(ahead=('cs', lambda s: (s == 'ahead').mean()), n=('cs', 'size')); pr = pr[pr.n >= 150]
    s = Mx.run.__globals__  # reuse harness pieces
    tr = pa[pa.year < ty]; o = tr.game_pk % 2 == 1
    t2, _, _ = tau2(effects(tr[o], 'pgcell'), effects(tr[~o], 'pgcell'), 'pgcell')
    P = shrink(effects(tr, 'pgcell'), t2)[['batter', 'pgcell', 'post']]; U = Mx.usage(ty - 1, 'pgcell')
    te = pa[(pa.year == ty) & (pa.vs_st == 1)].copy()
    sc = te[['batter', 'pitcher', 'stand']].drop_duplicates().merge(U, on=['pitcher', 'stand']).merge(P, on=['batter', 'pgcell']); sc['c'] = sc.lift * sc.post
    te = te.join(sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s'), on=['batter', 'pitcher', 'stand']).join(pr.ahead, on='pitcher').dropna(subset=['s', 'ahead'])
    te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean'); rows.append(te)
T = pd.concat(rows); T['hi'] = T.ahead > T.ahead.median()
for k, d in T.groupby('hi'):
    x = d.s - d.s.mean(); print('starter falls behind ' + ('MORE' if k else 'less') + f' than median: heat-map slope {(x*d.y).sum()/(x*x).sum():.2f}, PAs {len(d)}')
X = np.c_[np.ones(len(T)), T.s, T.s * (T.ahead - T.ahead.mean()), T.ahead]; b = np.linalg.lstsq(X, T.y, rcond=None)[0]
rng = np.random.default_rng(6); days = T.game_date.unique(); ix = T.groupby('game_date').indices
B = [np.linalg.lstsq(X[ii], T.y.values[ii], rcond=None)[0][2] for ii in (np.concatenate([ix[d] for d in rng.choice(days, len(days))]) for _ in range(150))]
print(f'interaction s x pitcher-behind-share: {b[2]:+.2f} (90% CI {np.percentile(B,5):+.2f}..{np.percentile(B,95):+.2f}); sd of behind-share {T.ahead.std():.3f}')
