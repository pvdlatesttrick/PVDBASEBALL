"""Item 32: north-south 'tunnel' pitchers (hard up + breaking down). Pitcher-stand-year score = share of his hard
stuff in the top row x share of his breaking in the bottom row; terciles. Is a hitter's effect vs high-tunnel pitchers
player-specific (odd/even tau2) and does it persist across 2022-24 -> 2025-26? Then: does it add to the hcell score?"""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa, pit = Mx.pa, Mx.pit
pit['p_throws'] = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['p_throws']).p_throws.values
p = pit[pit.pgcell.notna()].copy(); p['cls'] = p.pgcell.str.split(':').str[0]; p['row'] = p.pgcell.str.split(':').str[1].str[:2]
g = p.groupby(['pitcher', 'stand', 'year'])
hu = p[p.cls == 'hard'].groupby(['pitcher', 'stand', 'year']).row.apply(lambda s: (s == 'hi').mean())
bl = p[p.cls == 'brk'].groupby(['pitcher', 'stand', 'year']).row.apply(lambda s: (s == 'lo').mean())
nb = p[p.cls == 'brk'].groupby(['pitcher', 'stand', 'year']).size()
T = pd.concat([hu.rename('hu'), bl.rename('bl'), nb.rename('nb'), g.size().rename('n')], axis=1).dropna()
T = T[(T.n >= 300) & (T.nb >= 60)]; T['t'] = T.hu * T.bl
T['tun'] = T.groupby(['stand', 'year']).t.transform(lambda s: pd.qcut(s, 3, labels=['lo', 'mid', 'hi']).astype(str))
pa = pa.join(T.tun, on=['pitcher', 'stand', 'year'])
odd = pa.game_pk % 2 == 1
for yrs in ([2022, 2023, 2024], [2025, 2026], list(range(2022, 2027))):
    d = pa[pa.year.isin(yrs)]; o = d.game_pk % 2 == 1
    t2, r, n = tau2(effects(d[o], 'tun'), effects(d[~o], 'tun'), 'tun')
    print(yrs, 'tau', round(np.sqrt(max(t2, 0)), 4), 'split r', round(r, 3), 'cells', n)
a = effects(pa[pa.year <= 2024], 'tun'); b = effects(pa[pa.year >= 2025], 'tun')
m = a.merge(b, on=['batter', 'tun'], suffixes=('_a', '_b')); m = m[(m.n_a >= 100) & (m.n_b >= 100)]
for c in ['lo', 'hi']:
    mm = m[m.tun == c]; print(c, 'old->new corr', round(np.corrcoef(mm.e_a, mm.e_b)[0, 1], 3), 'n', len(mm))
# add-on to hcell score, test 2025/2026: hitter 'hi' effect (shrunk, prior seasons) x (pitcher is hi-tunnel indicator, prior yr)
for d in (pa, pit): d['hcell'] = np.where(d.pgcell.notna(), d.pgcell.astype(str) + ':' + d.p_throws.astype(str), None)
rng = np.random.default_rng(9)
for TY in (2024, 2025, 2026):
    tr = pa[pa.year < TY]; o = tr.game_pk % 2 == 1
    t2h, _, _ = tau2(effects(tr[o], 'hcell'), effects(tr[~o], 'hcell'), 'hcell'); Ph = shrink(effects(tr, 'hcell'), t2h)
    t2t, _, _ = tau2(effects(tr[o], 'tun'), effects(tr[~o], 'tun'), 'tun'); Pt = shrink(effects(tr, 'tun'), t2t)
    U = Mx.usage(TY - 1, 'hcell'); te = pa[(pa.year == TY) & (pa.vs_st == 1)].drop(columns='tun').copy()
    k = te[['batter', 'pitcher', 'stand']].drop_duplicates().merge(U, on=['pitcher', 'stand']).merge(Ph[['batter', 'hcell', 'post']], on=['batter', 'hcell'])
    k['c'] = k.lift * k.post; te = te.join(k.groupby(['batter', 'pitcher', 'stand']).c.sum(), on=['batter', 'pitcher', 'stand']).dropna(subset=['c'])
    pt = T.xs(TY - 1, level='year').tun.rename('ptun')
    te = te.join(pt, on=['pitcher', 'stand']).dropna(subset=['ptun'])
    te = te.merge(Pt[['batter', 'tun', 'post']].rename(columns={'tun': 'ptun', 'post': 'tp'}), on=['batter', 'ptun'], how='left').fillna({'tp': 0}).reset_index(drop=True)
    te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean')
    fit = lambda d: np.linalg.lstsq(np.column_stack([np.ones(len(d)), d.c, d.tp]), d.y.values, rcond=None)[0][1:]
    days = te.game_date.unique(); idx = te.groupby('game_date').indices
    b0 = fit(te); bs = np.array([fit(te.loc[np.concatenate([idx[x] for x in rng.choice(days, len(days))])]) for _ in range(200)])
    print(TY, 'pas', len(te), 'tau_t', round(np.sqrt(max(t2t, 0)), 4), 'coef hcell', round(b0[0], 2), 'coef tunnel', round(b0[1], 2), 'CI', np.percentile(bs[:, 1], [5, 95]).round(2), 'sd tp', round(te.tp.std(), 4), flush=True)
