"""Unfitted check (spends no holdout): does the hitter's actual over-1.5-TB rate beat the raw mechanistic base
(Mbase 2025, Mwk 2026 - neither fitted on fatigue) when the opposing pen is tired?  Residual = hit - base,
by feature bucket, with a day-clustered bootstrap of (bucket residual - all-other residual).
Usage: python residual_check.py <rebuild dir> <statcast dir> <fat.parquet>
"""
import sys, numpy as np, pandas as pd
reb, sc, fat = sys.argv[1:4]
F = pd.read_parquet(fat).drop(columns=['gd'])
def side(yr):
    d = pd.read_parquet(f'{sc}/statcast_{yr}.parquet', columns=['game_pk', 'batter', 'inning_topbot', 'home_team', 'away_team'])
    s = d.groupby(['game_pk', 'batter']).first().reset_index()
    s['dfn'] = np.where(s.inning_topbot == 'Top', s.home_team, s.away_team); return s[['game_pk', 'batter', 'dfn']]
M = pd.read_parquet(f'{reb}/mbase_raw_2025.parquet'); M = M[M.gd >= '2025-04-01'].merge(side(2025), on=['game_pk', 'batter'])
M['base'] = M.Mbase
Z = pd.read_parquet(f'{reb}/frame_true.parquet'); Z = Z[Z.Mwk.notna()].copy(); Z['base'] = Z.Mwk
A = pd.concat([M[['gd', 'game_pk', 'dfn', 'hit', 'base']], Z[['gd', 'game_pk', 'dfn', 'hit', 'base']]])
A = A.merge(F, on=['game_pk', 'dfn'], how='inner'); A['r'] = A.hit - A.base; A['yr'] = A.gd.astype(str).str[:4]
A['top'] = A.base >= A.groupby('yr').base.transform(lambda s: s.quantile(.85))   # the slice we actually bet
print('hitter-games: %d (2025 %d, 2026 %d)' % (len(A), (A.yr == '2025').sum(), (A.yr == '2026').sum()))
def boot(df, f, B=500, seed=3):
    rng = np.random.default_rng(seed); g = df.groupby(['gd', f]).r.agg(['sum', 'count']).unstack(fill_value=0)
    s1, n1 = g[('sum', True)].values, g[('count', True)].values
    s0, n0 = g[('sum', False)].values, g[('count', False)].values
    o = []
    for _ in range(B):
        i = rng.integers(0, len(g), len(g)); o.append(s1[i].sum() / n1[i].sum() - s0[i].sum() / n0[i].sum())
    return s1.sum() / n1.sum() - s0.sum() / n0.sum(), np.quantile(o, .025), np.quantile(o, .975)
for scope, D in (('all hitter-games', A), ('top 15% of base (bettable slice)', A[A.top])):
    print('\n--', scope)
    for nm, f in (('pit1 >= 75', D.pit1 >= 75), ('pit3 top quintile', D.pit3 >= A.pit3.quantile(.8)), ('b2b >= 2', D.b2b >= 2),
                  ('hl_out >= 2', D.hl_out >= 2), ('tired_sh >= .25', D.tired_sh >= .25), ('dq top decile', D.dq >= A.dq.quantile(.9)),
                  ('dq top 5%', D.dq >= A.dq.quantile(.95)), ('short starter (st_bf<21) & dq top decile', (D.st_bf < 21) & (D.dq >= A.dq.quantile(.9)))):
        D = D.assign(_f=f.values)
        for yr in ('2025', '2026', 'both'):
            E = D if yr == 'both' else D[D.yr == yr]
            e, lo, hi = boot(E, '_f')
            print('  %-42s %-4s n=%5d  hit %.1f%% base %.1f%%  resid vs rest %+5.2fpp [%+.2f, %+.2f]' % (
                nm, yr, E._f.sum(), 100 * E[E._f].hit.mean(), 100 * E[E._f].base.mean(), 100 * e, 100 * lo, 100 * hi))
