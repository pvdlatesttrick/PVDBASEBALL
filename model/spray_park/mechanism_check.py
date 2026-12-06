"""Step 4: mechanism check that doesn't touch the TB>=2 target.

Usage: python model/spray_park/mechanism_check.py <work_dir> [scheme]
Question: when a hitter's own spray chart says today's park suits him (x2 = log r2_h/r2_lg > 0), does he
actually get more 2+ base hits per ball in play there than his usual, beyond what the generic park factor says?
Regression on hitter-games with >=1 ball in play, 2025-26, weighted by balls in play:
   2B+ per BIP / hitter-season mean  ~  log r2_lg + x2
If the spray x park idea is right, x2's coefficient should be near 1 (same scale as the park term).
Features use prior days only; the outcome is that game's balls in play.
"""
import sys, numpy as np, pandas as pd


def main(work, scheme='5x5'):
    S = pd.read_parquet(f'{work}/spray_park_{scheme}.parquet')
    b = pd.read_parquet(f'{work}/bip.parquet')
    g = b.groupby(['game_pk', 'batter']).agg(nbip=('tb', 'size'), n2=('tb', lambda t: (t >= 2).sum()), n1=('tb', lambda t: (t == 1).sum())).reset_index()
    d = S.merge(g, on=['game_pk', 'batter'])
    d = d[d.neff >= 50].copy()   # hitters with a real prior spray chart
    d['season'] = d.game_date.str[:4]
    out = {}
    for k, nk in (('2', 'n2'), ('1', 'n1')):
        hm = d.groupby(['batter', 'season']).apply(lambda x: x[nk].sum() / x.nbip.sum(), include_groups=False).rename('hm')
        e = d.join(hm, on=['batter', 'season'])
        e = e[e.hm > 0]
        y = (e[nk] / e.nbip) / e.hm
        X = np.column_stack([np.ones(len(e)), np.log(e[f'r{k}_lg']), np.log(e[f'r{k}_h'] / e[f'r{k}_lg'])])
        w = e.nbip.values
        XtW = X.T * w
        beta = np.linalg.solve(XtW @ X, XtW @ y.values)
        # cluster-robust SE by hitter-season
        res = y.values - X @ beta
        A = np.linalg.inv(XtW @ X)
        cl = (e.batter.astype(str) + e.season).values
        U = pd.DataFrame(X * (w * res)[:, None]).groupby(cl).sum().values
        V = A @ (U.T @ U) @ A
        se = np.sqrt(np.diag(V))
        print(f'P({k}{"+" if k == "2" else ""} base | BIP): n={len(e):,} hitter-games | park term {beta[1]:.2f} (se {se[1]:.2f}) | spray x park term {beta[2]:.2f} (se {se[2]:.2f})')
        # deciles of x for display
        e = e.assign(y=y, x=np.log(e[f'r{k}_h'] / e[f'r{k}_lg']), lp=np.log(e[f'r{k}_lg']))
        e['dec'] = pd.qcut(e.x, 5, labels=False)
        t = e.groupby('dec').apply(lambda x: pd.Series(dict(x_mean=x.x.mean(), actual=np.average(x.y, weights=x.nbip), park_pred=np.average(np.exp(x.lp), weights=x.nbip))), include_groups=False)
        print(t.round(3).to_string())
        out[k] = dict(beta=beta.tolist(), se=se.tolist(), n=len(e))
    return out


if __name__ == '__main__':
    main(*sys.argv[1:3])
