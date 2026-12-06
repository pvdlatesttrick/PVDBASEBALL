"""Step 3: does the hitter spray x park adjustment beat the generic park factor?

Usage: python model/spray_park/evaluate.py <work_dir> <rebuild_dir> [scheme]
  <rebuild_dir> = the local model folder with mbase_raw_2025.parquet and frame_true.parquet.

Plugs the ratios into the local mechanistic base, unfitted, by rescaling its per-PA single and 2+ base
probabilities:  b' = m_b * r1,  e' = m_e * r2,  then recomputing P(TB>=2) with the same PA-count mix.
(The PA mix isn't stored, so it's recovered as the two-point mix of n and n+1 PAs that reproduces the stored base
exactly; with r = 1 the base comes back unchanged.)

Rankers compared, nothing fitted unless it says so:
  base          the stored base with no park at all (2025 Mbase / 2026 Mwk)
  base x park   r = league ratio for today's park (generic park factor, same machinery)
  base x spray  r = hitter's own ratio for today's park (spray chart x park)
2026 also runs the production logistic (Mwk + log pkf + log density + p4p30, fit Mar-Jun, test Jul-Oct) against the
same with the spray-adjusted base, and with an extra term log(r2_h / r2_lg). One look at the worn holdout.
Judged on top-500 / top-1000 hit rate and distinct hitters, with a day-clustered bootstrap.
"""
import sys, json, numpy as np, pandas as pd

NMAX = 8


def f_n(a, b, n):
    return 1 - a ** n - n * b * a ** np.maximum(n - 1, 0)


def adjust(M, mb, me, r1, r2):
    a = 1 - mb - me
    ns = np.arange(NMAX + 1)
    F = f_n(a[:, None], mb[:, None], ns[None, :])                 # P(TB>=2 | n PAs), increasing in n
    k = np.clip((F < M[:, None]).sum(1) - 1, 0, NMAX - 1)
    lo, hi = F[np.arange(len(M)), k], F[np.arange(len(M)), k + 1]
    w = np.clip((M - lo) / np.where(hi > lo, hi - lo, 1), 0, 1)
    b2, e2 = mb * r1, me * r2
    a2 = 1 - b2 - e2
    return (1 - w) * f_n(a2, b2, k) + w * f_n(a2, b2, k + 1)


def topn(df, col, ns=(500, 1000)):
    s = df.sort_values(col, ascending=False)
    return [s.head(n).hit.mean() for n in ns] + [s.head(1000).batter.nunique()]


def auc(y, p):
    o = np.argsort(p); ys = np.asarray(y)[o]; n1 = ys.sum(); n0 = len(ys) - n1
    return (np.arange(1, len(ys) + 1)[ys == 1].sum() - n1 * (n1 + 1) / 2) / (n0 * n1)


def boot(df, ca, cb, n, B=600, seed=29):
    rng = np.random.default_rng(seed)
    bd = [g for _, g in df.groupby('gd')]; out = []
    for _ in range(B):
        s = pd.concat([bd[i] for i in rng.integers(0, len(bd), len(bd))])
        out.append(s.nlargest(n, cb).hit.mean() - s.nlargest(n, ca).hit.mean())
    o = np.array(out)
    return dict(diff=o.mean(), lo=np.quantile(o, .025), hi=np.quantile(o, .975), p_gt0=(o > 0).mean())


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6); return np.log(p / (1 - p))


def fit(df, X):
    y = df.hit.values.astype(float); b = np.zeros(X.shape[1])
    for _ in range(100):
        q = 1 / (1 + np.exp(-(X @ b))); w = q * (1 - q) + 1e-9
        s = np.linalg.solve((X * w[:, None]).T @ X + 1e-9 * np.eye(len(b)), X.T @ (q - y)); b -= s
        if np.abs(s).max() < 1e-12: break
    return b


def table(lab, df, cols, R):
    dd = sorted(df.gd.unique()); h = len(dd) // 2
    print(f'\n== {lab}: {len(df):,} hitter-games, {len(dd)} days, base rate {100 * df.hit.mean():.1f}%')
    print('  %-22s %7s %8s %8s %8s | %s' % ('ranker', 'AUC', 'top500', 'top1000', 'hitters', 'top500 halves'))
    for c in cols:
        t = topn(df, c); h1 = df[df.gd.isin(dd[:h])].nlargest(500, c).hit.mean(); h2 = df[df.gd.isin(dd[h:])].nlargest(500, c).hit.mean()
        print('  %-22s %.4f %7.1f%% %7.1f%% %8d | %.1f%% / %.1f%%' % (c, auc(df.hit.values, df[c].values), 100 * t[0], 100 * t[1], t[2], 100 * h1, 100 * h2))
        R.setdefault(lab, {})[c] = dict(auc=auc(df.hit.values, df[c].values), top500=t[0], top1000=t[1], hitters=int(t[2]), h1_top500=h1, h2_top500=h2)


def bootrows(lab, df, pairs, R):
    for a, b in pairs:
        for n in (500, 1000):
            r = boot(df, a, b, n)
            print('  top-%-4d %-20s over %-20s %+5.2fpp  95%% [%+.2f, %+.2f]  P(>0) %.0f%%' % (n, b, a, 100 * r['diff'], 100 * r['lo'], 100 * r['hi'], 100 * r['p_gt0']), flush=True)
            R.setdefault(lab + ' bootstrap', []).append(dict(n=n, a=a, b=b, **r))


def attach(Z, S):
    Z = Z.merge(S[['game_pk', 'batter', 'park', 'r1_h', 'r2_h', 'r1_lg', 'r2_lg', 'neff']], on=['game_pk', 'batter'], how='left')
    miss = Z.r2_h.isna().mean()
    for c in ['r1_h', 'r2_h', 'r1_lg', 'r2_lg']:
        Z[c] = Z[c].fillna(1.0)
    return Z, miss


def main(work, rebuild, scheme='5x5'):
    S = pd.read_parquet(f'{work}/spray_park_{scheme}.parquet')
    R = {}
    # ---------------- 2025: clean season, nothing tuned on it ----------------
    Z = pd.read_parquet(f'{rebuild}/mbase_raw_2025.parquet')
    Z = Z[Z.gd >= '2025-04-01'].reset_index(drop=True)
    Z, miss = attach(Z, S); print('2025 rows without a spray row (filled with 1.0): %.2f%%' % (100 * miss))
    Z['base'] = Z.Mbase
    Z['base x park'] = adjust(Z.Mbase.values, Z.m_b.values, Z.m_e.values, Z.r1_lg.values, Z.r2_lg.values)
    Z['base x spray'] = adjust(Z.Mbase.values, Z.m_b.values, Z.m_e.values, Z.r1_h.values, Z.r2_h.values)
    Z['base x spray 2B+ only'] = adjust(Z.Mbase.values, Z.m_b.values, Z.m_e.values, Z.r1_lg.values, Z.r2_h.values)
    assert np.allclose(adjust(Z.Mbase.values, Z.m_b.values, Z.m_e.values, np.ones(len(Z)), np.ones(len(Z))), Z.Mbase.values, atol=1e-9)
    cols = ['base', 'base x park', 'base x spray', 'base x spray 2B+ only']
    table('2025 full season (Apr-Sep)', Z, cols, R)
    bootrows('2025 full season (Apr-Sep)', Z, [('base', 'base x park'), ('base x park', 'base x spray')], R)
    J = Z[Z.gd >= '2025-07-01']
    table('2025 Jul-Sep', J, cols, R)
    bootrows('2025 Jul-Sep', J, [('base x park', 'base x spray')], R)
    Z.assign(season=2025)[['season', 'gd', 'game_pk', 'batter', 'park', 'hit', 'neff', 'r1_h', 'r2_h', 'r1_lg', 'r2_lg'] + cols].to_parquet(f'{work}/scored_2025.parquet')
    # ---------------- 2026: worn holdout, one look ----------------
    Z = pd.read_parquet(f'{rebuild}/frame_true.parquet')
    Z['Mwk'] = Z.Mwk.fillna(Z.Mwk.median())
    M = pd.read_parquet(f'{rebuild}/mbase_raw_2026_wk.parquet')[['game_pk', 'batter', 'm_b', 'm_e', 'Mbase']]
    Z = Z.drop(columns=[c for c in ['m_b', 'm_e'] if c in Z]).merge(M, on=['game_pk', 'batter'], how='left')
    Z, miss = attach(Z, S); print('\n2026 rows without a spray row (filled with 1.0): %.2f%%' % (100 * miss))
    ok = Z.m_b.notna()
    Z['base'] = Z.Mwk
    for c, r1, r2 in (('base x park', 'r1_lg', 'r2_lg'), ('base x spray', 'r1_h', 'r2_h')):
        Z[c] = Z.Mwk
        Z.loc[ok, c] = adjust(Z.Mwk[ok].values, Z.m_b[ok].values, Z.m_e[ok].values, Z.loc[ok, r1].values, Z.loc[ok, r2].values)
    Z['base x pkf'] = 1 / (1 + np.exp(-(logit(Z.Mwk.values) + np.log(Z.pkf.values))))
    cols = ['base', 'base x pkf', 'base x park', 'base x spray']
    table('2026 full season (unfitted)', Z, cols, R)
    bootrows('2026 full season (unfitted)', Z, [('base x pkf', 'base x park'), ('base x park', 'base x spray')], R)
    EV = Z[Z.oos == 1].copy()
    # production logistic and variants, fit Mar-Jun, test Jul-Oct
    Z['lpk'] = np.log(Z.pkf); Z['ldn'] = np.log(Z.dens); Z['x2'] = np.log(Z.r2_h / Z.r2_lg)
    Z['lsp'] = logit(Z['base x spray'].values); Z['lgp'] = logit(Z['base x park'].values); Z['lmw'] = logit(Z.Mwk.values)
    variants = {'PROD (Mwk+pkf+dens+p4p30)': ['lmw', 'lpk', 'ldn', 'p4p30'],
                'PROD + spray term': ['lmw', 'lpk', 'ldn', 'p4p30', 'x2'],
                'Mwk x park, no pkf': ['lgp', 'ldn', 'p4p30'],
                'Mwk x spray, no pkf': ['lsp', 'ldn', 'p4p30'],
                'Mwk x park + pkf': ['lgp', 'lpk', 'ldn', 'p4p30'],
                'Mwk x spray + pkf': ['lsp', 'lpk', 'ldn', 'p4p30']}
    for nm, F in variants.items():
        X = np.column_stack([np.ones(len(Z))] + [Z[c].values for c in F])
        b = fit(Z[Z.oos == 0], X[Z.oos.values == 0]); Z[nm] = 1 / (1 + np.exp(-(X @ b)))
        R.setdefault('2026 coefficients', {})[nm] = dict(zip(['const'] + F, b.round(4).tolist()))
        print('  fit %-28s %s' % (nm, ' '.join('%s=%.3f' % (k, v) for k, v in zip(['c'] + F, b))))
    EV = Z[Z.oos == 1].copy()
    table('2026 holdout Jul-Oct', EV, cols + list(variants), R)
    bootrows('2026 holdout Jul-Oct', EV, [('base x pkf', 'base x park'), ('base x park', 'base x spray'),
                                          ('PROD (Mwk+pkf+dens+p4p30)', 'Mwk x park + pkf'), ('Mwk x park + pkf', 'Mwk x spray + pkf'), ('PROD (Mwk+pkf+dens+p4p30)', 'PROD + spray term'),
                                          ('PROD (Mwk+pkf+dens+p4p30)', 'Mwk x spray, no pkf'), ('Mwk x park, no pkf', 'Mwk x spray, no pkf')], R)
    json.dump(R, open(f'{work}/spray_park_eval_{scheme}.json', 'w'), indent=1, default=float)


if __name__ == '__main__':
    main(*sys.argv[1:4])
