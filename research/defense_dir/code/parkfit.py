"""Is the pull-air park-fit signal about the HITTER (his spray x the park) or just the park being a hitters' park?
Within park x side x season fixed effects, regress (hit - Mbase) on the hitter-specific park fit."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
G = pd.read_parquet('/tmp/G_pooled.parquet'); rng = np.random.default_rng(3)
def P(bb, e, n):
    a = 1 - bb - e; f = lambda k: 1 - a ** k - k * bb * a ** (k - 1); lo = np.floor(n); fr = n - lo
    return (1 - fr) * f(lo) + fr * f(lo + 1)
base = P(G.m_b, G.m_e, G.m_xpa)
def sh(d2, dh): return P((G.m_b + G.m_bip * (dh - d2)).clip(.001), (G.m_e + G.m_bip * d2).clip(.001), G.m_xpa) - base
G['x_pfx'] = sh(G.pfx_x2, G.pfx_xh); G['x_pfg'] = sh(G.pfg_x2, G.pfg_xh); G['x_pfs'] = sh(G.pfs_x2, G.pfs_xh)
G['x_exc'] = G.A_exc - G.Mbase; G['x_gen'] = G.A_gen - G.Mbase
G['fe'] = G.park_era + G.stand + G.yr.astype(str)
G['res'] = G.hit - G.Mbase
def fe_slope(d, col):
    y = d.res - d.groupby('fe').res.transform('mean'); x = d[col] - d.groupby('fe')[col].transform('mean')
    return (x * y).sum() / (x * x).sum()
def boot(d, col, B=400):
    days = d.gd.unique(); g = dict(list(d.groupby('gd'))); o = []
    for _ in range(B): o.append(fe_slope(pd.concat([g[k] for k in rng.choice(days, len(days))]), col))
    return np.percentile(o, [5, 95])
def plain(d, col):
    x = d[col] - d[col].mean(); return (x * d.res).sum() / (x * x).sum()
print('slope 1.0 = the predicted size is right; 0 = nothing')
for col in ['x_pfs', 'x_pfg', 'x_pfx']:
    print(f'  {col} (adj sd {100*G[col].std():.2f}pp): plain slope {plain(G, col):.2f}')
for col in ['x_pfx', 'x_exc', 'x_gen']:
    lo, hi = boot(G, col); print(f'  within park x side x season, {col}: slope {fe_slope(G, col):.2f} (90% CI {lo:.2f}..{hi:.2f})')
    for y in (2023, 2024, 2025): print(f'      {y}: {fe_slope(G[G.yr == y], col):.2f}')
# tag diff-in-diff: top-direction hitters in top park-fit games vs OTHER same-side hitters in those same park-games
G['dq'] = G.groupby('yr').dir.transform(lambda s: pd.qcut(s.rank(method='first'), 10, labels=False))
G['pfq'] = G.groupby('yr').pfx_x2.transform(lambda s: pd.qcut(s.rank(method='first'), 10, labels=False))
G['resfe'] = G.res - G.groupby('fe').res.transform('mean')
tag = (G.dq == 9) & (G.pfq == 9)
print(f'\nPull-air park-fit tag, residual after park x side x season mean: tagged n={tag.sum()} {100*G[tag].resfe.mean():+.2f}pp; '
      f'top-dir hitters other games {100*G[(G.dq==9)&~tag].resfe.mean():+.2f}pp')
days = G.gd.unique(); g = dict(list(G.assign(t=tag).groupby('gd'))); o = []
for _ in range(400):
    d = pd.concat([g[k] for k in rng.choice(days, len(days))]); o.append(d[d.t].resfe.mean() - d[(d.dq == 9) & ~d.t].resfe.mean())
print(f'  diff {100*(G[tag].resfe.mean()-G[(G.dq==9)&~tag].resfe.mean()):+.2f}pp (90% CI {100*np.percentile(o,5):+.1f}..{100*np.percentile(o,95):+.1f})')
for y in (2023, 2024, 2025):
    d = G[G.yr == y]; t = tag[G.yr == y]; print(f'    {y}: tagged n={t.sum()} {100*(d[t].resfe.mean()-d[(d.dq==9)&~t].resfe.mean()):+.2f}pp')
# which parks the tag fires in, and outcome
d = G[tag]; print(d.groupby(['park_era', 'stand']).agg(n=('res', 'size'), resfe=('resfe', 'mean'), res=('res', 'mean')).query('n>=40').mul([1, 100, 100]).round(1).sort_values('n', ascending=False).to_string())
G.to_parquet('/tmp/G2.parquet')
