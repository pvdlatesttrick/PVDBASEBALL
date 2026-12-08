"""Family-level reliability: is there ANY real player-specific signal in each family of splits?
Two independent splits: (1) 2024-25 vs 2026 (time), (2) odd vs even game_pk (all years, more power).
sd_true = sqrt(signal variance) in xTB per PA. Retention = how much of the top-30 2024-25 shrunk effects show up in 2026.
"""
import pandas as pd, numpy as np, json, sys
from lib import *
pa = load()
prof = pitcher_profiles(pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['pitcher','year','arm_angle','pg','release_speed']))
pa = pa.join(prof[['arm_b', 'fbv_b', 'sec']], on=['pitcher', 'year'])
pa['pgcell'] = np.where(pa.pcls.notna() & pa.cell.notna(), pa.pcls + ':' + pa.cell, None)
pa['velo_b'] = np.where(pa.pg.isin({'FF', 'SI'}), pd.cut(pa.release_speed, [0, 92.5, 95.5, 120], labels=['<92.5', '92.5-95.5', '95.5+']).astype(str), None)
pa['ride'] = np.where(pa.pg == 'FF', np.where(pa.pfx_z >= 1.45, 'riding', np.where(pa.pfx_z < 1.15, 'flat', 'mid')), None)
pa['bvp'] = pa.pitcher.astype(str)
FAM = {'pg': 'terminal pitch type', 'cell': 'location (3x3 heat map)', 'pgcell': 'pitch class x location',
       'velo_b': 'fastball velo band', 'ride': '4-seam ride (IVB)', 'arm_b': "pitcher's arm angle",
       'fbv_b': "pitcher's FB velo", 'sec': "pitcher's main secondary", 'p_throws': 'pitcher hand (platoon)',
       'bvp': 'specific pitcher (BvP)'}
rows = []
for f, lab in FAM.items():
    A = effects(pa[pa.year < 2026], f); B = effects(pa[pa.year == 2026], f)
    odd = pa.game_pk % 2 == 1
    O = effects(pa[odd], f); E = effects(pa[~odd], f)
    mn = 8 if f == 'bvp' else 20
    t_time, r_time, n_time = tau2(A, B, f, mn)
    t_oe, r_oe, n_oe = tau2(O, E, f, mn)
    # retention: shrink A with odd/even tau, take top 30 by |post| (n>=40), see 2026 raw effect
    sA = shrink(A, t_oe if t_oe == t_oe else 0)
    m = sA.merge(B, on=['batter', f], suffixes=('', '_b'))
    m = m[(m.n >= 40) & (m.n_b >= 15)]
    top = m.reindex(m.post.abs().sort_values(ascending=False).index).head(30)
    sgn = np.sign(top.post)
    ret = (sgn * top.e_b).mean() / (sgn * top.post).mean() if len(top) else np.nan
    raw_ret = (sgn * top.e_b).mean() / (sgn * top.e).mean() if len(top) else np.nan
    rows.append(dict(family=f, label=lab, sd_true_time=np.sqrt(max(t_time, 0)) if t_time == t_time else np.nan,
                     r_time=r_time, cells_time=n_time, sd_true_oe=np.sqrt(max(t_oe, 0)) if t_oe == t_oe else np.nan,
                     r_oe=r_oe, cells_oe=n_oe, top30_shrunk_kept=ret, top30_raw_kept=raw_ret,
                     top30_same_sign=(np.sign(top.e_b) == sgn).mean() if len(top) else np.nan))
    print(rows[-1], flush=True)
R = pd.DataFrame(rows)
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)
print(R.round(3))
R.to_csv('/mnt/project-files/edge_hunt/family_reliability.csv', index=False)
