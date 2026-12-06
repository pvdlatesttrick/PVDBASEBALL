"""Mechanism check, no target outcome and no holdout spent: in RELIEF plate appearances, does the defending
team's prior-day bullpen fatigue go with (a) worse relievers actually being used and (b) more TB / xwOBA allowed?

Each relief PA on date d is joined to that defending team's fatigue row for d (built from d-1..d-30 only).
Uncertainty: day-clustered bootstrap of the difference between the top fatigue bucket and the rest.
Usage: python mechanism_check.py <statcast dir> <fat.parquet>
"""
import sys, glob, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from build_fatigue import load, pa_table

src, fat = sys.argv[1], sys.argv[2]
files = sorted(glob.glob(os.path.join(src, '**', 'statcast_20[0-9][0-9].parquet'), recursive=True))
D = pd.concat([load(f) for f in files], ignore_index=True)
P = pa_table(D)
F = pd.read_parquet(fat)
# reliever's own prior TB/PA (the quality of who actually pitched) - cumulative before d
pq = P.groupby(['pitcher', 'gd']).agg(tb=('tb', 'sum'), pa=('tb', 'size')).reset_index().sort_values(['pitcher', 'gd'])
LG = P.tb.mean(); K = 150.
pq['rq'] = (pq.groupby('pitcher').tb.cumsum() - pq.tb + K * LG) / (pq.groupby('pitcher').pa.cumsum() - pq.pa + K)
R = P[P.rel].merge(pq[['pitcher', 'gd', 'rq']], on=['pitcher', 'gd'], how='left')
R = R.merge(F[['game_pk', 'dfn', 'pit1', 'pit3', 'b2b', 'hl_out', 'tired_sh', 'dq']], on=['game_pk', 'dfn'], how='left')
R['xw'] = R.estimated_woba_using_speedangle.fillna(R.woba_value)
R['yr'] = R.gd.dt.year
R = R[R.gd.dt.month >= 4]       # skip opening weeks (30-day windows not filled)
print('relief PAs: %d  (%s)' % (len(R), ', '.join('%d: %d' % (y, (R.yr == y).sum()) for y in sorted(R.yr.unique()))))

def boot(df, flag, col, B=400, seed=7):
    rng = np.random.default_rng(seed)
    g = df.groupby(['gd', flag])[col].agg(['sum', 'count']).unstack(fill_value=0)
    s1, n1, s0, n0 = g[('sum', True)].values, g[('count', True)].values, g[('sum', False)].values, g[('count', False)].values
    est = s1.sum() / n1.sum() - s0.sum() / n0.sum(); out = []
    for _ in range(B):
        i = rng.integers(0, len(g), len(g))
        out.append(s1[i].sum() / n1[i].sum() - s0[i].sum() / n0[i].sum())
    return est, np.quantile(out, .025), np.quantile(out, .975)

R['tb2'] = (R.tb >= 2).astype(float)
for nm, flag in (('pit3 top quintile', R.pit3 >= R.pit3.quantile(.8)), ('pit1 >= 60', R.pit1 >= 60),
                 ('b2b >= 3', R.b2b >= 3), ('hl_out >= 2', R.hl_out >= 2), ('tired_sh >= .30', R.tired_sh >= .30),
                 ('dq top decile', R.dq >= R.dq.quantile(.9))):
    R['_f'] = flag.values
    print('\n%-18s share %.1f%% of relief PAs' % (nm, 100 * R._f.mean()))
    for col, lab in (('rq', "reliever's prior TB/PA"), ('tb', 'TB per PA'), ('tb2', 'P(2+ bases) per PA'), ('xw', 'xwOBA')):
        e, lo, hi = boot(R, '_f', col)
        print('   %-24s fatigued %.4f vs rest %.4f   diff %+.4f [%+.4f, %+.4f]' % (
            lab, R.loc[R._f, col].mean(), R.loc[~R._f, col].mean(), e, lo, hi))
