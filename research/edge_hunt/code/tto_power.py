"""PVD: are the 'more Ks 3rd time, same damage' hitters power hitters? Per hitter: TTO gaps (K and xTB, net of starter
quality) vs power (barrel-ish rate, XBH/PA, air EV, overall K rate). Weighted correlations, hitter bootstrap;
also out-of-sample: power from 2022-24 vs gap in 2025-26."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *; from indiv import names, flip
pa = load(); allpa = pa.copy()
p = pa[pa.vs_st == 1].sort_values(['game_pk', 'batter', 'at_bat_number']).copy()
p['late'] = (p.groupby(['game_pk', 'batter']).cumcount() >= 2)
def gaps(d):
    out = {}
    for v in ('k', 'xtb'):
        y = d[v].astype(float) - d.groupby(['pitcher', 'year'])[v].transform('mean')
        r = y - d.assign(y=y).groupby(['late', 'stand', 'p_throws', 'year']).y.transform('mean')
        g = d.assign(r=r).groupby(['batter', 'late']).r.agg(['mean', 'size']).unstack()
        out[v] = g[('mean', True)] - g[('mean', False)]
        out['w'] = 1 / (1 / g[('size', True)] + 1 / g[('size', False)])
    return pd.DataFrame(out).dropna()
def power(d):
    bip = d[d.launch_speed.notna()]
    brl = (bip.launch_speed >= 98) & bip.launch_angle.between(26 - (bip.launch_speed - 98), 30 + (bip.launch_speed - 98) * 1.2)
    air = bip[bip.launch_angle.between(10, 50)]
    return pd.DataFrame({'barrel_pa': brl.groupby(bip.batter).sum() / d.groupby('batter').size(),
        'xbh_pa': d.groupby('batter').xbh.mean(), 'air_ev': air.groupby('batter').launch_speed.mean(),
        'k_rate': d.groupby('batter').k.mean(), 'n': d.groupby('batter').size()})
def wcorr(a, b, w):
    a = a - np.average(a, weights=w); b = b - np.average(b, weights=w)
    return np.average(a * b, weights=w) / np.sqrt(np.average(a * a, weights=w) * np.average(b * b, weights=w))
rng = np.random.default_rng(2)
for lab, G, Pw in [('all 2022-26', gaps(p), power(allpa)), ('power 22-24 -> gap 25-26', gaps(p[p.year >= 2025]), power(allpa[allpa.year <= 2024]))]:
    D = G.join(Pw).dropna(); D = D[(D.n >= 800) & (D.w >= 60)]
    print(f'\n{lab}: hitters {len(D)}')
    for v in ('k', 'xtb'):
        for f in ('barrel_pa', 'xbh_pa', 'air_ev', 'k_rate'):
            r0 = wcorr(D[f], D[v], D.w); bs = [wcorr(*(lambda s: (s[f], s[v], s.w))(D.sample(len(D), replace=True, random_state=int(rng.integers(1e9))))) for _ in range(300)]
            print(f'  {v} gap vs {f}: r {r0:+.3f} (90% {np.percentile(bs, 5):+.3f}..{np.percentile(bs, 95):+.3f})')
    if lab.startswith('all'):
        D['pow_q'] = pd.qcut(D.barrel_pa, 4, labels=['low', 'q2', 'q3', 'top'])
        print(D.groupby('pow_q').apply(lambda g: pd.Series({'hitters': len(g), 'K gap pp': 100 * np.average(g.k, weights=g.w), 'xTB gap': np.average(g.xtb, weights=g.w)})).round(3))
        D['name'] = D.index.map(names).map(flip)
        for who in ['Andrés Giménez', 'Aaron Judge', 'Rafael Devers', 'Joc Pederson', 'Leody Taveras', 'Ramón Laureano', 'Kerry Carpenter']:
            r = D[D.name == who]
            if len(r): r = r.iloc[0]; print(f'  {who}: barrel/PA pct {100 * (D.barrel_pa < r.barrel_pa).mean():.0f}, K rate pct {100 * (D.k_rate < r.k_rate).mean():.0f}, K gap {100 * r.k:+.1f}pp, xTB gap {r.xtb:+.3f}')
        D.to_parquet('/mnt/project-files/edge_hunt/tto_power.parquet')
