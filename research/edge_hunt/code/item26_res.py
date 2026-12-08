"""Heat-map resolution: handed pitch class x location with 3x3 (current), 4x4 and 5x5 zones (hitter-relative
coordinates, 5x5 = the original heat_true grid). Chronological transfer 2023-26."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa, pit = Mx.pa, Mx.pit
x = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['p_throws', 'relx', 'relz'])
for c in x: pit[c] = x[c].values
GR = {'g3': ([-0.28, 0.28], [1/3, 2/3]), 'g4': ([-0.42, 0, 0.42], [0.25, 0.5, 0.75]), 'g5': ([-0.55, -0.18, 0.18, 0.55], [0.15, 0.40, 0.65, 0.90])}
for d in (pa, pit):
    ok = d.relx.notna() & d.relz.notna() & d.pcls.notna()
    for g, (xb, zb) in GR.items():
        c = d.pcls.astype(str) + ':' + pd.Series(np.digitize(d.relx.fillna(0), xb), index=d.index).astype(str) + pd.Series(np.digitize(d.relz.fillna(0), zb), index=d.index).astype(str) + ':' + d.p_throws.astype(str)
        d[g] = np.where(ok, c, None)
for ty in (2023, 2024, 2025, 2026):
    te = pa[(pa.year == ty) & (pa.vs_st == 1)].copy(); keys = te[['batter', 'pitcher', 'stand']].drop_duplicates(); r = {}
    tr = pa[pa.year < ty]; o = tr.game_pk % 2 == 1
    for g in GR:
        t2, rr, n = tau2(effects(tr[o], g), effects(tr[~o], g), g, 12)
        P = shrink(effects(tr, g), t2)[['batter', g, 'post']]; U = Mx.usage(ty - 1, g)
        sc = keys.merge(U, on=['pitcher', 'stand']).merge(P, on=['batter', g]); sc['c'] = sc.lift * sc.post
        te = te.join(sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s_' + g), on=['batter', 'pitcher', 'stand'])
    te = te.dropna(subset=['s_' + g for g in GR]); te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean')
    print(ty, {g: round(1000 * np.corrcoef(te['s_' + g], te.y)[0, 1], 2) for g in GR}, 'PAs', len(te), flush=True)
