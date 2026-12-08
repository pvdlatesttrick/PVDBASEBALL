"""Bullpen extension: score the hitter's handed heat map against the opponent's likely relievers (each reliever's
share of that team's relief PAs over the prior 30 days, his prior-season usage to that batter side), pre-game only.
Test on relief PAs (2024-26), then gate starter+bullpen vs starter-only on 2025 (and 2023 with 2022 usage) vs Mbase."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *; from gatelib import gate, load_base
pa, pit = Mx.pa, Mx.pit
pit['p_throws'] = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['p_throws']).p_throws.values
for d in (pa, pit): d['hcell'] = np.where(d.pgcell.notna(), d.pgcell.astype(str) + ':' + d.p_throws.astype(str), None)
F = 'hcell'
teams = pa.groupby('game_pk').bat_team.unique()
pa['fld'] = [t[0] if len(t) == 2 and t[1] == bt else (t[1] if len(t) == 2 else None) for t, bt in zip(pa.game_pk.map(teams), pa.bat_team)]
def usage(y, minn):
    u = pit[(pit.year == y) & pit[F].notna()]; n = u.groupby(['pitcher', 'stand']).size()
    s = u.groupby(['pitcher', 'stand'])[F].value_counts(normalize=True).rename('u').reset_index()
    s = s[s.set_index(['pitcher', 'stand']).index.map(n) >= minn]
    lg = u.groupby('stand')[F].value_counts(normalize=True).rename('ul').reset_index()
    s = s.merge(lg, on=['stand', F]); s['lift'] = s.u - s.ul; return s
f = 2.6 * 0.28; fb = 1.6 * 0.28
for ty in (2023, 2025, 2026):
    tr = pa[pa.year < ty]; o = tr.game_pk % 2 == 1
    t2, _, _ = tau2(effects(tr[o], F), effects(tr[~o], F), F)
    P = shrink(effects(tr, F), t2)[['batter', F, 'post']]
    Ur = usage(ty - 1, 150)
    # hitter x pitcher score table for all pitchers with usage
    cur = pa[pa.year == ty]
    pairs = cur[['batter', 'stand']].drop_duplicates().merge(Ur, on='stand').merge(P, on=['batter', F])
    pairs['c'] = pairs.lift * pairs.post; S = pairs.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('sp').reset_index()
    # bullpen mix per team-day: relief PAs over prior 30 days
    rel = cur[cur.vs_st == 0].groupby(['fld', 'game_date', 'pitcher']).size().rename('n').reset_index()
    days = sorted(cur.game_date.unique()); mix = []
    for dday in days:
        w = rel[(rel.game_date < dday) & (rel.game_date >= dday - pd.Timedelta(days=30))]
        if w.empty: continue
        m = w.groupby(['fld', 'pitcher']).n.sum().reset_index(); m['w'] = m.n / m.groupby('fld').n.transform('sum'); m['game_date'] = dday; mix.append(m)
    MX = pd.concat(mix)
    g = cur[['game_pk', 'game_date', 'batter', 'stand', 'fld']].drop_duplicates(['game_pk', 'batter'])
    bp = g.merge(MX, on=['fld', 'game_date']).merge(S, on=['batter', 'pitcher', 'stand'])
    bp['wc'] = bp.w * bp.sp; BP = bp.groupby(['game_pk', 'batter']).agg(sbp=('wc', 'sum'), wcov=('w', 'sum')).reset_index()
    BP['sbp'] = BP.sbp / BP.wcov.where(BP.wcov > 0)          # renormalise over relievers with usage
    rp = cur[cur.vs_st == 0].merge(BP, on=['game_pk', 'batter']).dropna(subset=['sbp'])
    rp['y'] = rp.xtb - rp.groupby('batter').xtb.transform('mean'); x = rp.sbp - rp.sbp.mean()
    print(ty, f'relief PAs {len(rp)}: slope of xTB on pre-game bullpen score {(x*rp.y).sum()/(x*x).sum():.2f}, sd score {rp.sbp.std():.4f}')
    if ty in (2023, 2025):
        st = g.merge(cur[['game_pk', 'batter', 'st']].drop_duplicates(['game_pk', 'batter']), on=['game_pk', 'batter']).merge(S.rename(columns={'pitcher': 'st'}), on=['batter', 'st', 'stand'], how='left')
        st = st.merge(BP[['game_pk', 'batter', 'sbp']], on=['game_pk', 'batter'], how='left').fillna({'sp': 0, 'sbp': 0})
        M = load_base(ty)
        gate(M, st.assign(d=st.sp * f)[['game_pk', 'batter', 'd']], f'{ty} starter only', ty=ty, kind='p')
        gate(M, st.assign(d=st.sp * f + st.sbp * fb)[['game_pk', 'batter', 'd']], f'{ty} starter + bullpen', ty=ty, kind='p')
