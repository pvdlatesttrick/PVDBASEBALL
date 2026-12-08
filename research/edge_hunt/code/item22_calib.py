"""Calibrate the pp conversion used in scan reports (score x 2.6 starter PAs x 33pp).
(1) Mechanical: dP(TB>=2)/d(expected TB per game) from the Mbase formula, scaling singles and 2+ per PA proportionally.
(2) Empirical: game-level slope of (hit - Mbase) on the handed heat-map score, 2023 and 2025 pooled."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *; from gatelib import load_base, P
pa, pit = Mx.pa, Mx.pit
pit['p_throws'] = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['p_throws']).p_throws.values
for d in (pa, pit): d['hcell'] = np.where(d.pgcell.notna(), d.pgcell.astype(str) + ':' + d.p_throws.astype(str), None)
F = 'hcell'; res = []
for ty in (2023, 2025):
    M = load_base(ty)
    # (1) mechanical derivative: bump TB per PA by eps via proportional scaling of b and e
    tbpa = M.m_b + 2.4 * M.m_e; eps = 0.01; k = 1 + eps / tbpa
    d = (P(M.m_b * k, M.m_e * k, M.m_xpa) - P(M.m_b, M.m_e, M.m_xpa)) / (eps * M.m_xpa)
    print(ty, f'mechanical dP/d(E[TB per game]) = {100*d.mean():.1f}pp per extra base (base model avg P {M.Mbase.mean():.3f})')
    tr = pa[pa.year < ty]; o = tr.game_pk % 2 == 1
    t2, _, _ = tau2(effects(tr[o], F), effects(tr[~o], F), F)
    Pp = shrink(effects(tr, F), t2)[['batter', F, 'post']]; U = Mx.usage(ty - 1, F)
    key = pa[pa.year == ty][['game_pk', 'batter', 'st', 'stand']].drop_duplicates(['game_pk', 'batter']).rename(columns={'st': 'pitcher'})
    sc = key[['batter', 'pitcher', 'stand']].drop_duplicates().merge(U, on=['pitcher', 'stand']).merge(Pp, on=['batter', F]); sc['c'] = sc.lift * sc.post
    key = key.join(sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s'), on=['batter', 'pitcher', 'stand'])
    M = M.merge(key[['game_pk', 'batter', 's']], on=['game_pk', 'batter']).dropna(subset=['s'])
    M['x'] = M.s * 2.6; M['r'] = M.hit - M.Mbase; M['ty'] = ty; res.append(M)
T = pd.concat(res); x = T.x - T.x.mean(); b = (x * T.r).sum() / (x * x).sum()
rng = np.random.default_rng(9); days = T.gd.unique(); ix = T.groupby('gd').indices
B = []
for _ in range(300):
    ii = np.concatenate([ix[d] for d in rng.choice(days, len(days))]); xx = T.x.values[ii] - T.x.values[ii].mean(); B.append((xx * T.r.values[ii]).sum() / (xx * xx).sum())
print(f'empirical pp per unit of (score x 2.6): {100*b:.1f} (90% CI {100*np.percentile(B,5):.1f}..{100*np.percentile(B,95):.1f}); current assumption 33')
for ty, d in T.groupby('ty'):
    xx = d.x - d.x.mean(); print('  ', ty, round(100 * (xx * d.r).sum() / (xx * xx).sum(), 1))
