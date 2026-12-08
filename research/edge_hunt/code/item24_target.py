"""Target-aligned heat map: build hitter cell effects on (a) xTB (current), (b) actual 2+ bases per PA,
(c) expected 2+ bases per PA = P(2+ | EV, LA) on contact, 0 for K/BB. Predict test-season 2+ base rate per PA
(vs the true starter) and gate on 2023/2025 games vs Mbase."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *; from gatelib import gate, load_base
pa, pit = Mx.pa, Mx.pit
pit['p_throws'] = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['p_throws']).p_throws.values
for d in (pa, pit): d['hcell'] = np.where(d.pgcell.notna(), d.pgcell.astype(str) + ':' + d.p_throws.astype(str), None)
F = 'hcell'
bip = pa.launch_speed.notna() & pa.launch_angle.notna() & (pa.k == 0) & (pa.bb == 0)
ce = np.digitize(pa.launch_speed.fillna(0), np.arange(40, 125, 3)); cl = np.digitize(pa.launch_angle.fillna(0), np.arange(-60, 80, 4))
pa['ce'] = ce; pa['cl'] = cl
grid = pa[bip].groupby(['ce', 'cl']).xbh.mean()       # uses all seasons for the league grid only (no hitter info)
pa['x2'] = np.where(bip, pa.set_index(['ce', 'cl']).index.map(grid).astype(float), np.where(pa.k + pa.bb > 0, 0.0, pa.xbh))
pa['x2'] = pa.x2.fillna(pa.xbh)
U_cache = {}
def score(ycol, ty, keys):
    tr = pa[pa.year < ty]; o = tr.game_pk % 2 == 1
    t2, _, _ = tau2(effects(tr[o], F, ycol), effects(tr[~o], F, ycol), F)
    P = shrink(effects(tr, F, ycol), t2)[['batter', F, 'post']]
    U = U_cache.setdefault(ty, Mx.usage(ty - 1, F))
    sc = keys[['batter', 'pitcher', 'stand']].drop_duplicates().merge(U, on=['pitcher', 'stand']).merge(P, on=['batter', F]); sc['c'] = sc.lift * sc.post
    return sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s_' + ycol), np.sqrt(max(t2, 0))
for ty in (2023, 2024, 2025, 2026):
    te = pa[(pa.year == ty) & (pa.vs_st == 1)].copy(); r = {'test': ty}
    for yc in ['xtb', 'xbh', 'x2']:
        s, t = score(yc, ty, te); te = te.join(s, on=['batter', 'pitcher', 'stand'])
    te = te.dropna(subset=['s_xtb', 's_xbh', 's_x2']); te['y'] = te.xbh - te.groupby('batter').xbh.transform('mean')
    for yc in ['xtb', 'xbh', 'x2']:
        r[yc] = round(1000 * np.corrcoef(te['s_' + yc], te.y)[0, 1], 2)
    print('corr x1000 with actual 2+ bases per PA:', r, flush=True)
for ty in (2023, 2025):
    key = pa[pa.year == ty][['game_pk', 'batter', 'st', 'stand']].drop_duplicates(['game_pk', 'batter']).rename(columns={'st': 'pitcher'})
    M = load_base(ty)
    s1, _ = score('xtb', ty, key); s2, _ = score('x2', ty, key)
    k = key.join(s1, on=['batter', 'pitcher', 'stand']).join(s2, on=['batter', 'pitcher', 'stand']).fillna(0)
    gate(M, k.assign(d=k.s_xtb * 2.6 * 0.28)[['game_pk', 'batter', 'd']], f'{ty} xTB map', ty=ty, kind='p')
    # x2 map is in 2+ per PA units: d P(TB>=2) ~ 2.6 PAs x d(2+ per PA) x ~0.9 (an extra 2+ PA nearly guarantees TB>=2 when it happens)
    gate(M, k.assign(d=k.s_x2 * 2.6 * 0.9)[['game_pk', 'batter', 'd']], f'{ty} expected-2+ map', ty=ty, kind='p')
