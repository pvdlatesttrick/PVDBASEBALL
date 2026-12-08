"""Generic individual-player repeat test (PVD rule). For a two-level split column `col` (levels A, B) on PA data:
per hitter-season gap = (mean resid in A - mean resid in B), resid = y - league mean for (col level, stand, p_throws, year).
Leave-one-season-out sign repeat; chance .5 per season. Returns per-hitter table and prints the chance check."""
import pandas as pd, numpy as np
from lib import CACHE
names = pd.read_parquet(f'{CACHE}/batter_names.parquet').set_index('batter').name
flip = lambda s: ' '.join(s.split(', ')[::-1]) if isinstance(s, str) and ', ' in s else s
def repeat(pa, col, A, B, y='xtb', minn=15, big=0.06, label=''):
    d = pa[pa[col].isin([A, B])].copy()
    d['r'] = d[y] - d.groupby([col, 'stand', 'p_throws', 'year'])[y].transform('mean')
    c = d.groupby(['batter', 'year', col]).r.agg(['mean', 'size']).unstack(col); c.columns = [f'{a}_{b}' for a, b in c.columns]
    c = c.dropna(); c = c[(c[f'size_{A}'] >= minn) & (c[f'size_{B}'] >= minn)].reset_index()
    c['g'] = c[f'mean_{A}'] - c[f'mean_{B}']; c['w'] = 1 / (1 / c[f'size_{A}'] + 1 / c[f'size_{B}']); c['gw'] = c.g * c.w
    t = c.groupby('batter').agg(G=('gw', 'sum'), W=('w', 'sum'), seasons=('year', 'size')); c = c.join(t, on='batter')
    c = c[c.seasons >= 3]; c['loo'] = (c.G - c.gw) / (c.W - c.w); c['agree'] = np.sign(c.g) == np.sign(c.loo)
    H = c.groupby('batter').agg(seasons=('year', 'size'), agree=('agree', 'sum'), G=('G', 'first'), W=('W', 'first'), nA=(f'size_{A}', 'sum'), nB=(f'size_{B}', 'sum'))
    H['gap'] = H.G / H.W; H = H.reset_index(); H['name'] = H.batter.map(names).map(flip)
    print(f'[{label}] hitters {len(H)}; per-season repeat rate {c.agree.mean():.3f} (chance .5)')
    b = H[H.gap.abs() >= big]; tot_o = tot_e = 0
    for k in (3, 4, 5):
        s = b[b.seasons == k]; o = (s.agree == k).sum(); e = len(s) * 0.5 ** (k - 1); tot_o += o; tot_e += e
        print(f'  {k}-season hitters |gap|>={big}: {len(s)}, repeated every season {o} vs {e:.1f} chance')
    H['every'] = H.agree == H.seasons
    return H, tot_o, tot_e
