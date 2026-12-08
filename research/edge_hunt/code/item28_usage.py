"""Pitcher usage recency: prior-season usage only vs blended with same-season usage to date (snapshots at the start
of each month, pitches strictly before that month; blend weight n_cur/(n_cur+600)). Handed hitter map trained on
seasons before the test season. Test PAs vs the true starter, 2024-26."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa, pit = Mx.pa, Mx.pit
x = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['p_throws', 'game_date'])
for c in x: pit[c] = x[c].values
for d in (pa, pit): d['hcell'] = np.where(d.pgcell.notna(), d.pgcell.astype(str) + ':' + d.p_throws.astype(str), None)
F = 'hcell'
def shares(u):
    n = u.groupby(['pitcher', 'stand']).size().rename('n')
    s = u.groupby(['pitcher', 'stand'])[F].value_counts(normalize=True).rename('u').reset_index()
    return s.join(n, on=['pitcher', 'stand'])
for ty in (2024, 2025, 2026):
    tr = pa[pa.year < ty]; o = tr.game_pk % 2 == 1
    t2, _, _ = tau2(effects(tr[o], F), effects(tr[~o], F), F)
    P = shrink(effects(tr, F), t2)[['batter', F, 'post']]
    prev = pit[(pit.year == ty - 1) & pit[F].notna()]; Sp = shares(prev).rename(columns={'u': 'up', 'n': 'np'})
    lg = prev.groupby('stand')[F].value_counts(normalize=True).rename('ul').reset_index()
    cur = pit[(pit.year == ty) & pit[F].notna()]
    te = pa[(pa.year == ty) & (pa.vs_st == 1)].copy(); te['m'] = te.game_date.dt.month
    parts = []
    for m, tm in te.groupby('m'):
        start = pd.Timestamp(ty, m, 1)
        Sc = shares(cur[cur.game_date < start]).rename(columns={'u': 'uc', 'n': 'nc'})
        A = Sp.merge(Sc, on=['pitcher', 'stand', F], how='outer')
        nps = A.groupby(['pitcher', 'stand']).np.transform('max').fillna(0); ncs = A.groupby(['pitcher', 'stand']).nc.transform('max').fillna(0)
        A['up'] = A.up.fillna(0); A['uc'] = A.uc.fillna(0)
        w = ncs / (ncs + 600)
        A['u_prior'] = np.where(nps >= 300, A.up, np.nan)
        A['u_blend'] = np.where(nps + ncs >= 300, np.where(nps > 0, (1 - w) * A.up + w * A.uc, A.uc), np.nan)
        A = A.merge(lg, on=['stand', F], how='left').fillna({'ul': 0})
        keys = tm[['batter', 'pitcher', 'stand']].drop_duplicates()
        sc = keys.merge(A, on=['pitcher', 'stand']).merge(P, on=['batter', F])
        for v in ['u_prior', 'u_blend']: sc['c_' + v] = (sc[v] - sc.ul) * sc.post
        S = sc.groupby(['batter', 'pitcher', 'stand'])[['c_u_prior', 'c_u_blend']].sum(min_count=1)
        parts.append(tm.join(S, on=['batter', 'pitcher', 'stand']))
    T = pd.concat(parts); T['y'] = T.xtb - T.groupby('batter').xtb.transform('mean')
    both = T.dropna(subset=['c_u_prior', 'c_u_blend']); bl = T.dropna(subset=['c_u_blend'])
    print(ty, f"same PAs (n {len(both)}): prior corr x1000 {1000*np.corrcoef(both.c_u_prior, both.y)[0,1]:.2f} vs blended {1000*np.corrcoef(both.c_u_blend, both.y)[0,1]:.2f} | blended covers {len(bl)} PAs (+{len(bl)-len(both)} new pitchers), corr {1000*np.corrcoef(bl.c_u_blend, bl.y)[0,1]:.2f}", flush=True)
