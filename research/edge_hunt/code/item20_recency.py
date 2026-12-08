"""Recency weighting of hitter heat maps (handed, hcell): weight each training season by 0.5^(age/h).
Compare h = equal, 2, 1 on chronological transfer 2024-26 (predictive corr and slope)."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa, pit = Mx.pa, Mx.pit
pit['p_throws'] = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['p_throws']).p_throws.values
for d in (pa, pit): d['hcell'] = np.where(d.pgcell.notna(), d.pgcell.astype(str) + ':' + d.p_throws.astype(str), None)
F = 'hcell'
def weffects(df, w):
    d = df[df[F].notna()].copy(); d['w'] = w.loc[d.index]
    d['lg'] = d.groupby([F, 'stand', 'p_throws', 'year']).xtb.transform('mean'); d['r'] = d.xtb - d.lg
    d['wr'] = d.w * d.r; d['w2'] = d.w ** 2
    tot = d.groupby('batter')[['wr', 'w', 'w2']].sum().rename(columns=lambda c: c + '_T')
    c = d.groupby(['batter', F])[['wr', 'w', 'w2']].sum().join(tot, on='batter')
    c = c[(c.w_T - c.w) > 0]
    c['e'] = c.wr / c.w - (c.wr_T - c.wr) / (c.w_T - c.w)
    neff = c.w ** 2 / c.w2; neff_o = (c.w_T - c.w) ** 2 / (c.w2_T - c.w2)
    s2 = d.r.var(); c['se'] = np.sqrt(s2 / neff + s2 / neff_o); c['n'] = neff
    return c[['n', 'e', 'se']].reset_index()
out = []
for ty in (2024, 2025, 2026):
    tr = pa[pa.year < ty]; odd = tr.game_pk % 2 == 1
    U = Mx.usage(ty - 1, F); te = pa[(pa.year == ty) & (pa.vs_st == 1)].copy()
    te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean')
    r = {'test': ty}
    for lab, h in [('equal', None), ('half-life 2', 2.0), ('half-life 1', 1.0)]:
        w = pd.Series(1.0 if h is None else 0.5 ** ((ty - 1 - tr.year) / h), index=tr.index)
        t2, _, _ = tau2(weffects(tr[odd], w), weffects(tr[~odd], w), F)
        P = shrink(weffects(tr, w), t2)[['batter', F, 'post']]
        sc = te[['batter', 'pitcher', 'stand']].drop_duplicates().merge(U, on=['pitcher', 'stand']).merge(P, on=['batter', F]); sc['c'] = sc.lift * sc.post
        x = te.join(sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s'), on=['batter', 'pitcher', 'stand']).dropna(subset=['s'])
        xs = x.s - x.s.mean(); r[lab] = f"corr {1000*np.corrcoef(x.s, x.y)[0,1]:.2f}, slope {(xs*x.y).sum()/(xs*xs).sum():.2f}"
    out.append(r); print(r, flush=True)
