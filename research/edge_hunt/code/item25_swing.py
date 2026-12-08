"""Pitch-level heat map: hitter's run value per pitch SEEN in each handed class x location cell (all pitches, not just
the PA-ending one; ~3.7 pitches per PA so far more data). Compare with the PA-ending xTB map on 2023-26 transfer."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa, pit = Mx.pa, Mx.pit
x = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['p_throws', 'batter', 'delta_run_exp', 'game_pk'])
for c in x: pit[c] = x[c].values
for d in (pa, pit): d['hcell'] = np.where(d.pgcell.notna(), d.pgcell.astype(str) + ':' + d.p_throws.astype(str), None)
pit['rv'] = pit.delta_run_exp.astype(float)
pit = pit[pit.rv.notna()]
F = 'hcell'
for ty in (2023, 2024, 2025, 2026):
    U = Mx.usage(ty - 1, F); te = pa[(pa.year == ty) & (pa.vs_st == 1)].copy(); keys = te[['batter', 'pitcher', 'stand']].drop_duplicates()
    out = {}
    for lab, src, yc in [('PA xTB map', pa[pa.year < ty], 'xtb'), ('pitch run-value map', pit[pit.year < ty], 'rv')]:
        o = src.game_pk % 2 == 1
        t2, r, n = tau2(effects(src[o], F, yc), effects(src[~o], F, yc), F, 50 if yc == 'rv' else 20)
        P = shrink(effects(src, F, yc), t2)[['batter', F, 'post']]
        sc = keys.merge(U, on=['pitcher', 'stand']).merge(P, on=['batter', F]); sc['c'] = sc.lift * sc.post
        out[lab] = (sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename(lab), r)
    for k, (s, r) in out.items(): te = te.join(s, on=['batter', 'pitcher', 'stand'])
    te = te.dropna(subset=list(out)); te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean')
    X = np.c_[np.ones(len(te)), te[list(out)].apply(lambda v: (v - v.mean()) / v.std()).values]; b = np.linalg.lstsq(X, te.y, rcond=None)[0]
    print(ty, {k: f'corr {1000*np.corrcoef(te[k], te.y)[0,1]:.2f}, split r {r:.2f}' for k, (s, r) in out.items()}, '| together per SD x1000:', (1000 * b[1:]).round(2), flush=True)
