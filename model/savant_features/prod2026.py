"""ONE look at the worn 2026 holdout: production stack vs production + the new features.
prod = logit(Mwk) + log(pkf) + log(dens) + p4p30, fit Mar 15-Jun 30, scored Jul 1-Oct 28 (as fit_prod.py), and reversed.
Mechanistic features shift Mwk the same way as on 2023/2025 (per-PA single / 2+ probs, unfitted):
  spd = sprint speed shift; dir/2 = half the direction shift; sc = Statcast one-number park (base is park-neutral,
  prod pkf stays in as its own term).  blast = z-scored as-of blast rate, a fitted term."""
import numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
R = '/mnt/user-data/uploads/baseball-model/rebuild-2026-12-05/'
Z = pd.read_parquet(R + 'frame_true.parquet'); Z['Mwk'] = Z.Mwk.fillna(Z.Mwk.median())
Z = Z.astype({'game_pk': 'int64', 'batter': 'int64'})
mb = pd.read_parquet(R + 'mbase_raw_2026_wk.parquet').astype({'game_pk': 'int64', 'batter': 'int64'})
F = pd.read_parquet('feat_2026.parquet')
Z = Z.merge(mb[['game_pk', 'batter', 'm_b', 'm_e', 'm_bip']], on=['game_pk', 'batter'], how='left').merge(
    F[['game_pk', 'batter', 'r1_p', 'r2_p', 'd1_dir', 'd2_dir', 'd1_spd', 'd2_spd', 'blast', 'sq']], on=['game_pk', 'batter'], how='left')
print('rows %d, missing mbase cols %.2f%%, features %.2f%%' % (len(Z), 100 * Z.m_b.isna().mean(), 100 * Z.d2_spd.isna().mean()))
Z = Z.fillna({'d1_dir': 0, 'd2_dir': 0, 'd1_spd': 0, 'd2_spd': 0, 'r1_p': 1, 'r2_p': 1}); Z['blast'] = Z.blast.fillna(Z.blast.mean())
ok = Z.m_b.notna()
def P(bb, e, n):
    a = 1 - bb - e; f = lambda k: 1 - a ** k - k * bb * a ** (k - 1); lo = np.floor(n); fr = n - lo
    return (1 - fr) * f(lo) + fr * f(lo + 1)
P0 = P(Z.m_b, Z.m_e, Z.m_xpa)
def adj(r1=1, r2=1, d1=0, d2=0):
    v = Z.Mwk + P(Z.m_b * r1 + Z.m_bip * d1, Z.m_e * r2 + Z.m_bip * d2, Z.m_xpa) - P0
    return np.clip(v.where(ok, Z.Mwk), 1e-4, 1 - 1e-4)
Z['M_spd'] = adj(1, 1, Z.d1_spd, Z.d2_spd)
Z['M_core'] = adj(1, 1, Z.d1_spd + .5 * Z.d1_dir, Z.d2_spd + .5 * Z.d2_dir)
Z['M_sc'] = adj(Z.r1_p, Z.r2_p)
Z['M_all'] = adj(Z.r1_p, Z.r2_p, Z.d1_spd + .5 * Z.d1_dir, Z.d2_spd + .5 * Z.d2_dir)
Z['lpk'] = np.log(Z.pkf); Z['ldn'] = np.log(Z.dens); Z['zbl'] = (Z.blast - Z.blast.mean()) / Z.blast.std()
lg = lambda p: np.log(p / (1 - p))
def fit(X, y):
    b = np.zeros(X.shape[1])
    for _ in range(100):
        q = 1 / (1 + np.exp(-(X @ b))); w = q * (1 - q) + 1e-9
        s = np.linalg.solve((X * w[:, None]).T @ X + 1e-9 * np.eye(len(b)), X.T @ (q - y)); b -= s
        if np.abs(s).max() < 1e-12: break
    return b
specs = {'prod (Mwk+pkf+dens+p4p30)': ('Mwk', []), '+ speed': ('M_spd', []), '+ speed + dir/2': ('M_core', []),
         '+ Statcast park': ('M_sc', []), '+ speed + dir/2 + Statcast park': ('M_all', []),
         '+ speed + dir/2 + Statcast park + blast': ('M_all', ['zbl']), '+ blast only': ('Mwk', ['zbl'])}
rng = np.random.default_rng(29)
for fitset, evset, lab in ((0, 1, 'fit Mar-Jun -> score Jul-Oct (production direction)'), (1, 0, 'fit Jul-Oct -> score Mar-Jun (reverse)')):
    CA = Z[Z.oos == fitset]; EV = Z[Z.oos == evset].copy()
    for k, (base, extra) in specs.items():
        cols = lambda D: np.column_stack([np.ones(len(D)), lg(D[base].values), D.lpk, D.ldn, D.p4p30] + [D[c] for c in extra])
        b = fit(cols(CA), CA.hit.values.astype(float)); EV[k] = 1 / (1 + np.exp(-(cols(EV) @ b)))
    days = EV.gd.unique(); G = {d: g.index.values for d, g in EV.groupby('gd')}
    draws = [np.concatenate([G[d] for d in rng.choice(days, len(days))]) for _ in range(600)]
    print('\n' + lab)
    ref = 'prod (Mwk+pkf+dens+p4p30)'
    for k in specs:
        s = EV.sort_values(k, ascending=False); t5, t10, nh = s.head(500).hit.mean(), s.head(1000).hit.mean(), s.head(1000).batter.nunique()
        line = f'  {k:42s} top500 {100*t5:5.1f}%  top1000 {100*t10:5.1f}%  hitters {nh}'
        if k != ref:
            for n in (500, 1000):
                d = np.array([EV.loc[ix].nlargest(n, k).hit.mean() - EV.loc[ix].nlargest(n, ref).hit.mean() for ix in draws])
                line += f' | d{n} {100*d.mean():+.1f} ({100*np.quantile(d,.025):+.1f}..{100*np.quantile(d,.975):+.1f})'
        print(line)
