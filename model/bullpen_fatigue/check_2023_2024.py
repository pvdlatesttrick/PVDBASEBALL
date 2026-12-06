"""Out-of-sample look at the one lead (dq = available-arm quality drop) on 2023-2024, seasons no TB model has
touched. No Mbase exists for those years, so the base is crude: the hitter's prior TB>=2 rate in starts with >=3 PA
(games before d only, shrunk to league with 40 games). Residual = hit - base, by dq bucket, day-clustered bootstrap.
Usage: python check_2023_2024.py <statcast dir> <fat.parquet>
"""
import sys, glob, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from build_fatigue import load, pa_table
sc, fat = sys.argv[1:3]
F = pd.read_parquet(fat).drop(columns=['gd'])
out = []
for yr in (2023, 2024):
    f = glob.glob(os.path.join(sc, '**', f'statcast_{yr}.parquet'), recursive=True)[0]
    D = load(f); D = D[D.game_type == 'R']; P = pa_table(D)
    H = P.groupby(['game_pk', 'batter', 'gd', 'dfn']).agg(tb=('tb', 'sum'), npa=('tb', 'size')).reset_index()
    H = H[H.npa >= 3].sort_values(['batter', 'gd']); H['hit'] = (H.tb >= 2).astype(float)
    LG = H.hit.mean(); K = 40
    H['base'] = (H.groupby('batter').hit.cumsum() - H.hit + K * LG) / (H.groupby('batter').cumcount() + K)
    H = H[H.gd.dt.month >= 4].merge(F, on=['game_pk', 'dfn'])
    H['yr'] = yr; out.append(H)
A = pd.concat(out); A['r'] = A.hit - A.base
A['top'] = A.base >= A.groupby('yr').base.transform(lambda s: s.quantile(.85))
q90, q95 = A.dq.quantile(.9), A.dq.quantile(.95)
def boot(df, f, B=500, seed=3):
    rng = np.random.default_rng(seed); g = df.assign(_f=f).groupby(['gd', '_f']).r.agg(['sum', 'count']).unstack(fill_value=0)
    s1, n1 = g[('sum', True)].values, g[('count', True)].values; s0, n0 = g[('sum', False)].values, g[('count', False)].values
    o = []
    for _ in range(B):
        i = rng.integers(0, len(g), len(g)); o.append(s1[i].sum() / n1[i].sum() - s0[i].sum() / n0[i].sum())
    return s1.sum() / n1.sum() - s0.sum() / n0.sum(), np.quantile(o, .025), np.quantile(o, .975)
for scope, D in (('all', A), ('top 15% of base', A[A.top])):
    for nm, thr, col in (('dq top decile', q90, 'dq'), ('dq top 5%', q95, 'dq'), ('b2b >= 2', 2, 'b2b'), ('pit1 >= 75', 75, 'pit1')):
        for yr in (2023, 2024, 'both'):
            E = D if yr == 'both' else D[D.yr == yr]; fl = (E[col] >= thr).values
            e, lo, hi = boot(E, fl)
            print('%-16s %-14s %-4s n=%5d hit %.1f%% base %.1f%% resid vs rest %+5.2fpp [%+.2f, %+.2f]' % (
                scope, nm, yr, fl.sum(), 100 * E[fl].hit.mean(), 100 * E[fl].base.mean(), 100 * e, 100 * lo, 100 * hi))
