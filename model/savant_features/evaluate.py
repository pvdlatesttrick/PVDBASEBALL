"""Score the four Savant features on one season against the park-neutral mechanistic base (mbase_raw_Y).

Unfitted: each feature moves the base's per-PA single (b) and 2+ base (e) probabilities, P(TB>=2) recomputed with
the same PA-count mix (same machinery as edge_hunt/dirq.py and spray_park/evaluate.py).  Nothing fitted on Y.
Fitted (bat tracking has no a-priori scale): logistic hit ~ logit(ranker) + z-terms, cross-fit by halves of the
season (fit Apr-Jun -> score Jul-Oct, and back), predictions pooled.  Same cross-fit applied to the comparison
ranker so the fit itself is not what's being credited.
Top-500 / top-1000 hit rate, distinct hitters, day-clustered bootstrap of the difference (1000 draws).
usage: python3 evaluate.py 2025
"""
import sys, json, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
Y = int(sys.argv[1]); W = '/home/user/work'
R = '/mnt/user-data/uploads/baseball-model/rebuild-2026-12-05/'
M = pd.read_parquet(R + ('mbase_raw_2026_wk.parquet' if Y == 2026 else f'mbase_raw_{Y}.parquet'))
M = M.astype({'game_pk': 'int64', 'batter': 'int64'})
if Y == 2026: M = M[M.npa >= 3]          # same frame rule as production (starters with >= 3 PA)
M = M[M.gd >= f'{Y}-04-01'].reset_index(drop=True)
F = pd.read_parquet(f'{W}/feat_{Y}.parquet')
M = M.merge(F, on=['game_pk', 'batter'], how='left')
print(f'{Y}: {len(M):,} hitter-games from {M.gd.min()}, feature rows missing {M.d2_dir.isna().mean():.3%}')
M = M.fillna({c: 0 for c in ['d1_dir', 'd2_dir', 'd1_spd', 'd2_spd']}).fillna({c: 1 for c in ['r1_p', 'r2_p', 'r1_ps', 'r2_ps']})
for c in ['pullair', 'blast', 'sq', 'bspd']: M[c] = M[c].fillna(M[c].mean())


def P(bb, e, n):
    a = 1 - bb - e; f = lambda k: 1 - a ** k - k * bb * a ** (k - 1); lo = np.floor(n); fr = n - lo
    return (1 - fr) * f(lo) + fr * f(lo + 1)


P0 = P(M.m_b, M.m_e, M.m_xpa)
def adj(r1=1, r2=1, d1=0, d2=0):
    bb = M.m_b * r1 + M.m_bip * d1; e = M.m_e * r2 + M.m_bip * d2
    return np.clip(M.Mbase + P(bb, e, M.m_xpa) - P0, 1e-4, 1 - 1e-4)


M['base'] = M.Mbase
M['park1'] = adj(M.r1_p, M.r2_p)
M['parkLR'] = adj(M.r1_ps, M.r2_ps)
M['parkLR+dir'] = adj(M.r1_ps, M.r2_ps, M.d1_dir, M.d2_dir)
M['parkLR+spd'] = adj(M.r1_ps, M.r2_ps, M.d1_spd, M.d2_spd)
M['parkLR+dir+spd'] = adj(M.r1_ps, M.r2_ps, M.d1_dir + M.d1_spd, M.d2_dir + M.d2_spd)
DS = 0.5   # direction shift overstates ~2x on next-season balls (mech_check.py slopes .26-.65): halve it, a priori
M['park1+spd'] = adj(M.r1_p, M.r2_p, M.d1_spd, M.d2_spd)
M['park1+spd12'] = adj(M.r1_p, M.r2_p, M.d1_spdf, M.d2_spdf)
M['park1+dir/2'] = adj(M.r1_p, M.r2_p, DS * M.d1_dir, DS * M.d2_dir)
M['park1+spd+dir/2'] = adj(M.r1_p, M.r2_p, M.d1_spd + DS * M.d1_dir, M.d2_spd + DS * M.d2_dir)

lg = lambda p: np.log(p / (1 - p))
M['h1'] = (M.gd < f'{Y}-07-01').astype(int)
def fitlogit(X, y):
    b = np.zeros(X.shape[1])
    for _ in range(100):
        q = 1 / (1 + np.exp(-(X @ b))); w = q * (1 - q) + 1e-9
        s = np.linalg.solve((X * w[:, None]).T @ X + 1e-8 * np.eye(len(b)), X.T @ (q - y)); b -= s
        if np.abs(s).max() < 1e-10: break
    q = 1 / (1 + np.exp(-(X @ b))); w = q * (1 - q)
    return b, np.sqrt(np.diag(np.linalg.pinv((X * w[:, None]).T @ X)))
def crossfit(base, terms, tag):
    Z = [(M[t] - M[t].mean()) / M[t].std() for t in terms]
    X = np.column_stack([np.ones(len(M)), lg(M[base].values)] + [z.values for z in Z])
    out = np.zeros(len(M)); coefs = []
    for h in (1, 0):
        tr = (M.h1 == h).values
        b, se = fitlogit(X[tr], M.hit.values[tr].astype(float)); out[~tr] = 1 / (1 + np.exp(-(X[~tr] @ b)))
        coefs.append(' '.join(f'{t} {b[2+i]:+.3f}({se[2+i]:.3f})' for i, t in enumerate(terms)))
    M[tag] = out
    print(f'  fit {tag}: H1-fit [{coefs[0]}]  H2-fit [{coefs[1]}]')


print('cross-fit terms (z-scored, logit units, se):')
crossfit('park1+spd+dir/2', [], 'cf: core')
crossfit('park1+spd+dir/2', ['blast'], 'cf: core+blast')
crossfit('park1+spd+dir/2', ['sq'], 'cf: core+sq')
crossfit('park1+spd+dir/2', ['blast', 'sq'], 'cf: core+blast+sq')
crossfit('park1', [], 'cf: park1')
crossfit('parkLR', ['pullair'], 'cf: parkLR+pullair%')
crossfit('parkLR', [], 'cf: parkLR')

rng = np.random.default_rng(29)
days = M.gd.unique(); G = {d: np.where(M.gd.values == d)[0] for d in days}
draws = [np.concatenate([G[d] for d in rng.choice(days, len(days))]) for _ in range(1000)]
hit = M.hit.values
def top(ix, col, n):
    v = M[col].values[ix]; o = np.argpartition(-v, n)[:n]; return hit[ix][o].mean()
def compare(a, b, sub=None, n=1000):
    ix0 = np.arange(len(M)) if sub is None else np.where(sub)[0]
    if sub is not None:
        s = set(ix0); dr = [np.array([i for i in d if i in s]) for d in draws[:400]]
    else: dr = draws
    d = np.array([top(ix, b, n) - top(ix, a, n) for ix in dr])
    return top(ix0, b, n) - top(ix0, a, n), np.quantile(d, .025), np.quantile(d, .975), (d > 0).mean()

cols = ['base', 'park1', 'parkLR', 'parkLR+dir', 'parkLR+spd', 'parkLR+dir+spd', 'park1+spd', 'park1+spd12', 'park1+dir/2', 'park1+spd+dir/2', 'cf: park1', 'cf: parkLR', 'cf: parkLR+pullair%',
        'cf: core', 'cf: core+blast', 'cf: core+sq', 'cf: core+blast+sq']
res = {}
print(f'\n{Y} top-N hit rate (Apr 1 on)               top500  top1000  hitters | Jul-on top500 top1000')
late = (M.gd >= f'{Y}-07-01').values; L = np.where(late)[0]
for c in cols:
    s = M.sort_values(c, ascending=False)
    t5, t10, nh = s.head(500).hit.mean(), s.head(1000).hit.mean(), s.head(1000).batter.nunique()
    l5, l10 = top(L, c, 500), top(L, c, 1000)
    res[c] = dict(top500=t5, top1000=t10, hitters=nh, late500=l5, late1000=l10)
    print(f'  {c:28s} {100*t5:6.1f}% {100*t10:6.1f}%  {nh:4d}   | {100*l5:6.1f}% {100*l10:6.1f}%')
pairs = [('base', 'park1'), ('park1', 'parkLR'), ('parkLR', 'parkLR+dir'), ('parkLR', 'parkLR+spd'), ('parkLR', 'parkLR+dir+spd'),
         ('park1', 'park1+spd'), ('park1', 'park1+spd12'), ('park1+spd', 'park1+spd12'), ('park1', 'park1+dir/2'), ('park1', 'park1+spd+dir/2'), ('cf: parkLR', 'cf: parkLR+pullair%'), ('cf: core', 'cf: core+blast'), ('cf: core', 'cf: core+sq'),
         ('cf: core', 'cf: core+blast+sq'), ('cf: park1', 'cf: core'), ('cf: park1', 'cf: core+blast'), ('base', 'cf: core+blast')]
print(f'\n{Y} differences, pp (95% day-clustered CI, P>0)')
res['diff'] = {}
for a, b in pairs:
    o = {}
    for n in (500, 1000):
        o[n] = compare(a, b, n=n)
    res['diff'][f'{b} vs {a}'] = {str(k): v for k, v in o.items()}
    print(f'  {b:22s} vs {a:16s} top500 {100*o[500][0]:+5.1f} ({100*o[500][1]:+.1f}..{100*o[500][2]:+.1f}, {o[500][3]:.0%})'
          f'   top1000 {100*o[1000][0]:+5.1f} ({100*o[1000][1]:+.1f}..{100*o[1000][2]:+.1f}, {o[1000][3]:.0%})')
# mechanism checks that don't use the TB target: does each feature predict what it should, per ball, this season?
print('\nParedes avg dir shift (2+ per BIP) %+.4f, avg P(TB>=2) change from dir %+.2fpp' %
      (M.loc[M.batter == 670623, 'd2_dir'].mean(), 100 * (M['parkLR+dir'] - M.parkLR)[M.batter == 670623].mean()))
json.dump(res, open(f'{W}/eval_{Y}.json', 'w'), indent=1, default=float)
M[['game_pk', 'batter', 'gd', 'hit'] + cols].to_parquet(f'{W}/scored_{Y}.parquet')
