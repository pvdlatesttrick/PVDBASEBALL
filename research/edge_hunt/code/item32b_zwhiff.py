"""PVD follow-up to item 32: do high in-zone-whiff hitters whiff more / do less damage vs north-south (tunnel) pitchers?
Part A (group): hitter in-zone whiff rate W (prior seasons) x pitcher tunnel score t (prior season), test 2023-26 vs
true starter. Outcomes: whiff per swing (all swings) and xTB per PA. Interaction coef, day bootstrap.
Part B (per hitter): whiff/swing vs high-tunnel minus vs low-tunnel pitchers; split-half tau2 and 2022-24 -> 2025-26 persistence."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *
P = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['year', 'game_date', 'game_pk', 'pitcher', 'batter', 'stand', 'pg', 'cell', 'swing', 'whiff', 'inzone', 'vs_st'])
P['cls'] = np.select([P.pg.isin(HARD), P.pg.isin(BRK)], ['hard', 'brk'], 'oth'); P['row'] = P.cell.astype(str).str[:2]
hu = P[P.cls == 'hard'].groupby(['pitcher', 'stand', 'year']).row.apply(lambda s: (s == 'hi').mean())
bl = P[P.cls == 'brk'].groupby(['pitcher', 'stand', 'year']).row.apply(lambda s: (s == 'lo').mean())
nb = P[P.cls == 'brk'].groupby(['pitcher', 'stand', 'year']).size(); n = P.groupby(['pitcher', 'stand', 'year']).size()
T = pd.concat([hu.rename('hu'), bl.rename('bl'), nb.rename('nb'), n.rename('n')], axis=1).dropna()
T = T[(T.n >= 300) & (T.nb >= 60)]; T['t'] = T.hu * T.bl
T['tz'] = T.groupby(['stand', 'year']).t.transform(lambda s: (s - s.mean()) / s.std())
T['tun'] = T.groupby(['stand', 'year']).t.transform(lambda s: pd.qcut(s, 3, labels=['lo', 'mid', 'hi']).astype(str))
sw = P[P.swing == 1].copy()
pa = load(); rng = np.random.default_rng(11); rows = []
for TY in (2023, 2024, 2025, 2026):
    pr = sw[(sw.year < TY) & (sw.inzone == 1)].groupby('batter').agg(w=('whiff', 'mean'), ns=('whiff', 'size'))
    pr = pr[pr.ns >= 300]; pr['Wz'] = (pr.w - pr.w.mean()) / pr.w.std()
    tz = T.xs(TY - 1, level='year').tz
    for name, d, ycol in [('whiff/swing', sw[(sw.year == TY) & (sw.vs_st == 1)], 'whiff'), ('xTB/PA', pa[(pa.year == TY) & (pa.vs_st == 1)], 'xtb')]:
        d = d.join(pr.Wz, on='batter').join(tz, on=['pitcher', 'stand']).dropna(subset=['Wz', 'tz']).copy()
        d['y'] = d[ycol] - d.groupby('batter')[ycol].transform('mean') - d.groupby('pitcher')[ycol].transform('mean') + d[ycol].mean()
        d = d.reset_index(drop=True); d['x'] = d.Wz * d.tz
        fit = lambda e: np.linalg.lstsq(np.column_stack([np.ones(len(e)), e.tz, e.x]), e.y.values, rcond=None)[0][2]
        days = d.game_date.unique(); idx = d.groupby('game_date').indices
        bs = [fit(d.loc[np.concatenate([idx[x] for x in rng.choice(days, len(days))])]) for _ in range(150)]
        rows.append(dict(ty=TY, out=name, n=len(d), hitters=d.batter.nunique(), coef=fit(d), lo=np.percentile(bs, 5), hi=np.percentile(bs, 95)))
        print(rows[-1], flush=True)
R = pd.DataFrame(rows); print(R.round(4).to_string()); R.to_csv('/mnt/project-files/edge_hunt/zwhiff_tunnel_group.csv', index=False)
# Part B per hitter
sw = sw.join(T.tun, on=['pitcher', 'stand', 'year']); sw = sw[sw.tun.isin(['lo', 'hi'])]
sw['p_throws'] = 'X'; sw['tcat'] = sw.tun
def eff(d):
    e = effects(d.assign(xtb=d.whiff.astype(float)), 'tcat'); return e[e.tcat == 'hi']
for yrs in ([2022, 2023, 2024], [2025, 2026], list(range(2022, 2027))):
    d = sw[sw.year.isin(yrs)]; o = d.game_pk % 2 == 1
    a, b = eff(d[o]), eff(d[~o]); t2, r, k = tau2(a, b, 'tcat', minn=100)
    print('per-hitter whiff diff hi-vs-lo tunnel', yrs, 'tau', round(np.sqrt(max(t2, 0)), 4), 'split r', round(r, 3), 'hitters', k)
a = eff(sw[sw.year <= 2024]); b = eff(sw[sw.year >= 2025]); m = a.merge(b, on=['batter', 'tcat'], suffixes=('_a', '_b'))
m = m[(m.n_a >= 300) & (m.n_b >= 200)]
print('old->new corr', round(np.corrcoef(m.e_a, m.e_b)[0, 1], 3), 'n', len(m))
names = pd.read_parquet(f'{CACHE}/batter_names.parquet').set_index('batter').name
m['name'] = m.batter.map(names)
pr = sw[sw.inzone == 1].groupby('batter').whiff.mean().rename('zwhiff'); m = m.join(pr, on='batter')
hiW = m[m.zwhiff >= m.zwhiff.quantile(0.75)]
print('high zone-whiff hitters (top quartile):', len(hiW), 'mean old diff', round(hiW.e_a.mean(), 4), 'new diff', round(hiW.e_b.mean(), 4), 'corr', round(np.corrcoef(hiW.e_a, hiW.e_b)[0, 1], 3))
held = m[(np.sign(m.e_a) == np.sign(m.e_b)) & (m.e_a > 0.03) & (m.e_b > 0.03)].sort_values('e_b', ascending=False)
print('worse vs tunnel in BOTH halves (>3pp whiff/swing):', len(held), 'of', len(m))
print(held[['name', 'zwhiff', 'n_a', 'e_a', 'n_b', 'e_b']].round(3).head(15).to_string())
m.to_parquet('/mnt/project-files/edge_hunt/zwhiff_tunnel_hitters.parquet')
