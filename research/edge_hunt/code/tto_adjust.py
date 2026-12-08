"""PVD: just adjust the 3rd-time rating for the anomalous players. Chronological test: pick hitters whose 3rd-time K gap
repeated every season in the TRAIN years (|gap|>=.05), give each a shrunk adjustment (EB, tau2 from odd/even games in
train), then score TEST years: does the adjustment beat no adjustment on their 3rd-time Ks / xTB? Folds: 22-23->24, 22-24->25-26."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *; from indiv import names, flip
pa = load(); p = pa[pa.vs_st == 1].sort_values(['game_pk', 'batter', 'at_bat_number']).copy()
p['late'] = p.groupby(['game_pk', 'batter']).cumcount() >= 2
for v in ('k', 'xtb'):
    y = p[v].astype(float) - p.groupby(['pitcher', 'year'])[v].transform('mean')
    p[f'r_{v}'] = y - p.assign(y=y).groupby(['late', 'stand', 'p_throws', 'year']).y.transform('mean')
def gap(d, v):
    g = d.groupby(['batter', 'late'])[f'r_{v}'].agg(['mean', 'size']).unstack()
    out = pd.DataFrame({'g': g[('mean', True)] - g[('mean', False)], 'nl': g[('size', True)], 'nE': g[('size', False)]}).dropna()
    out['se2'] = d[f'r_{v}'].var() * (1 / out.nl + 1 / out.nE); return out
rows = []
for tr, te in [([2022, 2023], [2024]), ([2022, 2023, 2024], [2025, 2026])]:
    T = p[p.year.isin(tr)]; E = p[p.year.isin(te)]
    for v, big in (('k', .05), ('xtb', .06)):
        A, B = gap(T[T.game_pk % 2 == 1], v), gap(T[T.game_pk % 2 == 0], v); m = A.join(B, rsuffix='b').dropna()
        m = m[(m.nl >= 30) & (m.nlb >= 30)]; t2 = max(np.cov(m.g, m.gb)[0, 1], 0)
        # season repeat within train
        sg = T.groupby(['batter', 'year']).apply(lambda d: gap(d.assign(batter=0), v).g.iloc[0] if d.late.sum() >= 25 and (~d.late).sum() >= 25 else np.nan).dropna().unstack()
        G = gap(T, v); G['post'] = G.g * t2 / (t2 + G.se2)
        rep = sg.dropna(thresh=len(tr)).apply(lambda r: (np.sign(r.dropna()) == np.sign(r.dropna().mean())).all(), axis=1)
        sel = G.loc[G.index.intersection(rep[rep].index)]; sel = sel[sel.g.abs() >= big]
        R = gap(E, v).join(sel[['g', 'post']], rsuffix='_tr', how='inner')
        for b, r in R.iterrows():
            rows.append(dict(fold=f'{tr[0]}-{tr[-1]}->{te[-1]}', v=v, name=flip(names.get(b)), train_gap=r.g_tr, shrunk_adj=r.post, tau=np.sqrt(t2), test_gap=r.g, n_late=r.nl,
                             err0=r.g ** 2, err1=(r.g - r.post) ** 2, w=1 / r.se2))
D = pd.DataFrame(rows)
for (f, v), g in D.groupby(['fold', 'v']):
    imp = np.average(g.err0 - g.err1, weights=g.w); same = (np.sign(g.test_gap) == np.sign(g.shrunk_adj)).mean()
    print(f'\n{f} {v}: hitters {len(g)}, tau {g.tau.iloc[0]:.4f}, same sign in test {same:.0%}, weighted sq-err gain {imp:+.6f} (positive = adjustment helps), realized/shrunk ratio {np.average(g.test_gap, weights=g.w * g.shrunk_adj ** 2 / np.maximum(g.shrunk_adj ** 2, 1e-9)) if False else (g.test_gap * g.shrunk_adj * g.w).sum() / (g.shrunk_adj ** 2 * g.w).sum():.2f}')
    print(g[['name', 'train_gap', 'shrunk_adj', 'test_gap', 'n_late']].round(3).to_string(index=False))
D.to_csv('/mnt/project-files/edge_hunt/tto_adjust.csv', index=False)
