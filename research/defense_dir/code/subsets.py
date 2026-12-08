"""Focus tests pooled over 2023-2025 (each season scored with ratings/mixes from prior seasons only)."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
OUT = '/mnt/project-files/defense_dir'; YS = [2023, 2024, 2025]; rng = np.random.default_rng(11)
T = pd.concat([pd.read_parquet(f'/tmp/te_{y}.parquet').assign(yr=y) for y in YS])
G = pd.concat([pd.read_parquet(f'{OUT}/games_{y}.parquet').assign(yr=y) for y in YS])
def sl(x, y):
    x = x - x.mean(); return (x * y).sum() / (x * x).sum(), np.sqrt(y.var() / (x * x).sum())
print('== A. Ball level: does the prior fielder rating predict 2+ bases (q, park & EV/LA/dir removed)? slope, 1 = full ==')
T['pullair'] = T.air & (T.cd >= 3); T['dq'] = T.groupby('yr').dir.transform(lambda s: pd.qcut(s.rank(method='first'), 5, labels=False))
for lab, m in [('all', T.index == T.index), ('pulled air', T.pullair), ('other air', T.air & ~T.pullair), ('grounders', ~T.air)]:
    d = T[m]; s, e = sl(d.rtx2, d.qx2); s2, e2 = sl(d.rtxh, d.qxh)
    print(f'  {lab:11s} n={len(d):7d}  2+: {s:.2f}+-{e:.2f}   hit: {s2:.2f}+-{e2:.2f}')
for z in ['LF', 'CF', 'RF', '3B', 'SS', '2B', '1B']:
    d = T[T.zone == z]; s, e = sl(d.rtx2, d.qx2); s2, e2 = sl(d.rtxh, d.qxh)
    print(f'  zone {z}: 2+ {s:.2f}+-{e:.2f}  hit {s2:.2f}+-{e2:.2f}   rating sd 2+ {100*d.rtx2.std():.2f}pp hit {100*d.rtxh.std():.2f}pp')
print('  by hitter direction quintile (4 = most direction value):')
for q in range(5):
    d = T[T.dq == q]; s, e = sl(d.rtx2, d.qx2); print(f'    q{q}: 2+ slope {s:.2f}+-{e:.2f}')
# pulled-air balls of high-direction hitters into WEAK fielders: realized 2+ vs expectation
for lab, m in [('top-direction hitters, pulled air', T.pullair & (T.dq == 4)), ('everyone else, pulled air', T.pullair & (T.dq < 4))]:
    d = T[m].copy(); d['w'] = pd.qcut(d.rtx2.rank(method='first'), 5, labels=False)
    g = d.groupby('w').agg(n=('qx2', 'size'), rating=('rtx2', 'mean'), q=('qx2', 'mean'))
    print(f'  {lab}: 2+ above expectation by fielder rating quintile (4 = weakest):'); print('   ' + (100 * g[['rating', 'q']]).round(2).assign(n=g.n).to_string().replace('\n', '\n   '))
print('\n== B. Game level, pooled 2023-25 ==')
G['res'] = G.hit - G.Mbase
def bootdiff(a, b_, B=500):   # day-clustered mean(a.res) - mean(b.res)
    days = pd.concat([a.gd, b_.gd]).unique(); ga = dict(list(a.groupby('gd'))); gb = dict(list(b_.groupby('gd'))); out = []
    for _ in range(B):
        ds = rng.choice(days, len(days)); A = pd.concat([ga[k] for k in ds if k in ga]); Bb = pd.concat([gb[k] for k in ds if k in gb])
        out.append(A.res.mean() - Bb.res.mean())
    return np.percentile(out, [5, 95])
G['dq'] = G.groupby('yr').dir.transform(lambda s: pd.qcut(s.rank(method='first'), 10, labels=False))
G['excq'] = G.groupby('yr').exc_x2.transform(lambda s: pd.qcut(s.rank(method='first'), 50, labels=False))
G['genq'] = G.groupby('yr').gen_x2.transform(lambda s: pd.qcut(s.rank(method='first'), 10, labels=False))
G['pfq'] = G.groupby('yr').pfx_x2.transform(lambda s: pd.qcut(s.rank(method='first'), 10, labels=False))
G['spq'] = G.groupby('yr').A_spec.transform(lambda s: s) - G.Mbase
G['spq'] = G.groupby('yr').spq.transform(lambda s: pd.qcut(s.rank(method='first'), 20, labels=False))
def rep(lab, m, ctrl):
    a = G[m]; c = G[ctrl]; lo, hi = bootdiff(a, c)
    pred = (a.A_spec - a.Mbase).mean() - (c.A_spec - c.Mbase).mean()
    print(f'  {lab}: n={len(a)}  actual-Mbase {100*a.res.mean():+.2f}pp vs control {100*c.res.mean():+.2f}pp  diff {100*(a.res.mean()-c.res.mean()):+.2f}pp (90% CI {100*lo:+.1f}..{100*hi:+.1f})  defense model predicted {100*pred:+.2f}pp')
    for y in YS: aa = a[a.yr == y]; cc = c[c.yr == y]; print(f'      {y}: n={len(aa)} diff {100*(aa.res.mean()-cc.res.mean()):+.2f}pp')
top = G.dq == 9
rep('Weak D where he hits: top-10% direction hitters, top-2% hitter-specific weak-D exposure', top & (G.exc_x2 >= G.groupby('yr').exc_x2.transform(lambda s: s.quantile(.9))), top & (G.exc_x2 < G.groupby('yr').exc_x2.transform(lambda s: s.quantile(.5))))
rep('Extreme hitter-specific weak D (top 2% exc, any hitter)', G.excq == 49, G.excq.between(10, 39))
rep('Worst overall defense faced (top 10% gen) ', G.genq == 9, G.genq.between(2, 7))
rep('Best overall defense faced (bottom 10% gen)', G.genq == 0, G.genq.between(2, 7))
rep('Total defense shift top 5% (spec, incl. generic)', G.spq == 19, G.spq.between(5, 14))
rep('Pull-air park fit: top-10% direction hitters in top-10% park-fit games', top & (G.pfq == 9), top & G.pfq.between(2, 7))
rep('Park fit top 10% (any hitter)', G.pfq == 9, G.pfq.between(2, 7))
G.to_parquet('/tmp/G_pooled.parquet'); T.to_parquet('/tmp/T_pooled.parquet')
