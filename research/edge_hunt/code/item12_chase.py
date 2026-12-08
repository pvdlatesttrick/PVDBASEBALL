"""Chase-pattern matchups (Brady House type). Hitter: chase rate (swing at out-of-zone) by pitch class, minus his own
overall chase, shrunk; plus overall chase vs league. Starter (prior season, to that side): share of pitches that are
out-of-zone by class, minus league. Scores:
  c_mix = sum_class oz_lift(p,class) * chase_excess(h,class)       (chases the pitch type this pitcher expands with)
  c_all = (hitter chase - lg) * (pitcher out-of-zone rate - lg)       (chaser vs nibbler)
Outcomes on PAs vs the true starter: K and xTB. Controls: heat-map score s. Chronological 2023-26."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa, pit = Mx.pa, Mx.pit; F = 'pgcell'
x = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['swing', 'inzone', 'batter'])
for c in x: pit[c] = x[c].values
rows = []
for ty in (2023, 2024, 2025, 2026):
    tr = pa[pa.year < ty]; odd = tr.game_pk % 2 == 1
    t2, _, _ = tau2(effects(tr[odd], F), effects(tr[~odd], F), F)
    Pp = shrink(effects(tr, F), t2)[['batter', F, 'post']]; U = Mx.usage(ty - 1, F)
    oz = pit[(pit.year < ty) & (pit.inzone == 0) & pit.pcls.notna()]
    lgc = oz.swing.mean()
    h = oz.groupby('batter').swing.agg(['mean', 'size']); h['chase'] = lgc + (h['mean'] - lgc) * h['size'] / (h['size'] + 200)
    hc = oz.groupby(['batter', 'pcls']).swing.agg(['mean', 'size']).reset_index()
    hc = hc.join(h['mean'].rename('own'), on='batter'); lgcls = oz.groupby('pcls').swing.mean() - lgc
    hc['ex'] = (hc['mean'] - hc.own - hc.pcls.map(lgcls)) * hc['size'] / (hc['size'] + 150)
    pp = pit[(pit.year == ty - 1) & pit.pcls.notna()]
    n = pp.groupby(['pitcher', 'stand']).size()
    po = pp.groupby(['pitcher', 'stand', 'pcls']).inzone.apply(lambda s: (s == 0).sum()).rename('k').reset_index()
    po['sh'] = po.k / po.set_index(['pitcher', 'stand']).index.map(n).values
    lg = pp.assign(o=(pp.inzone == 0)).groupby(['stand', 'pcls']).o.sum() / pp.groupby('stand').size()
    po['lift'] = po.sh - po.set_index(['stand', 'pcls']).index.map(lg).values
    po = po[po.set_index(['pitcher', 'stand']).index.map(n).values >= 300]
    prate = (pp.inzone == 0).groupby([pp.pitcher, pp.stand]).mean().rename('prate'); lgp = (pp.inzone == 0).mean()
    te = pa[(pa.year == ty) & (pa.vs_st == 1)].copy()
    keys = te[['batter', 'pitcher', 'stand']].drop_duplicates()
    sc = keys.merge(U, on=['pitcher', 'stand']).merge(Pp, on=['batter', F]); sc['c'] = sc.lift * sc.post
    S = sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s')
    cm = keys.merge(po, on=['pitcher', 'stand']).merge(hc[['batter', 'pcls', 'ex']], on=['batter', 'pcls'])
    cm['c'] = cm.lift * cm.ex; C = cm.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('c_mix')
    te = te.join(S, on=['batter', 'pitcher', 'stand']).join(C, on=['batter', 'pitcher', 'stand']).join(h.chase, on='batter').join(prate, on=['pitcher', 'stand'])
    te = te.dropna(subset=['s', 'c_mix', 'chase', 'prate'])
    te['c_all'] = (te.chase - lgc) * (te.prate - lgp)
    te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean'); te['yk'] = te.k - te.groupby('batter').k.transform('mean'); te['ty'] = ty
    rows.append(te)
T = pd.concat(rows); z = lambda v: (v - v.mean()) / v.std()
for c in ['s', 'c_mix', 'c_all']: T[c + '_z'] = z(T[c])
cols = ['s_z', 'c_mix_z', 'c_all_z']
rng = np.random.default_rng(4); days = T.game_date.unique(); idx = T.groupby('game_date').indices
for yv in ['y', 'yk']:
    f = lambda d: np.linalg.lstsq(np.c_[np.ones(len(d)), d[cols].values], d[yv].values, rcond=None)[0][1:]
    b = f(T); B = np.array([f(T.iloc[np.concatenate([idx[d] for d in rng.choice(days, len(days))])]) for _ in range(150)])
    print(f'{yv} (per SD, x1000):', {c: f'{1000*b[i]:+.2f} ({1000*np.percentile(B[:,i],5):+.2f}..{1000*np.percentile(B[:,i],95):+.2f})' for i, c in enumerate(cols)})
    for ty, d in T.groupby('ty'): print('   ', ty, dict(zip(cols, (1000 * f(d)).round(2))))
T[['ty', 'game_pk', 'batter', 'pitcher', 'c_mix', 'c_all', 's']].drop_duplicates(['ty', 'game_pk', 'batter']).to_parquet('/root/eh/chase_T.parquet')
