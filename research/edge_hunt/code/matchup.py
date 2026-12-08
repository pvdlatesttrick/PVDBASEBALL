"""Does a hitter's shrunk profile (by pitch type / location / class x location / platoon) turn into a
pre-game matchup edge vs the TRUE starter?  Score built only from data before the test season:
   s = sum_c (u[starter,stand,c] - u_league[stand,c]) * post[hitter,c]
u = starter's pitch share by category vs that batter side, PRIOR season only. post = shrunk hitter effect from
seasons before the test season. Test: PAs vs the starter in the test season, slope of (xtb - hitter mean) on s
(1.0 = score fully real, 0 = noise), with game-day-clustered bootstrap CI.
"""
import pandas as pd, numpy as np
from lib import *
pa = load()
pit = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['pitcher', 'year', 'stand', 'pg', 'cell'])
pit['pcls'] = np.select([pit.pg.isin(HARD), pit.pg.isin(BRK), pit.pg.isin(OFF)], ['hard', 'brk', 'off'], None)
pit['pgcell'] = np.where(pit.pcls.notna() & pit.cell.notna(), pit.pcls + ':' + pit.cell, None)
pa['pgcell'] = np.where(pa.pcls.notna() & pa.cell.notna(), pa.pcls + ':' + pa.cell, None)
rng = np.random.default_rng(7)


def usage(y, f):
    u = pit[(pit.year == y) & pit[f].notna()]
    n = u.groupby(['pitcher', 'stand']).size()
    s = u.groupby(['pitcher', 'stand'])[f].value_counts(normalize=True).rename('u').reset_index()
    s = s[s.set_index(['pitcher', 'stand']).index.map(n) >= 300]
    lg = u.groupby('stand')[f].value_counts(normalize=True).rename('ul').reset_index()
    s = s.merge(lg, on=['stand', f]); s['lift'] = s.u - s.ul
    return s


def run(f, test_year, train_years, uy=None):
    tr = pa[pa.year.isin(train_years)]
    odd = tr.game_pk % 2 == 1
    t2, _, _ = tau2(effects(tr[odd], f), effects(tr[~odd], f), f)
    P = shrink(effects(tr, f), t2)[['batter', f, 'post']]
    U = usage(uy or test_year - 1, f)
    te = pa[(pa.year == test_year) & (pa.vs_st == 1)].copy()
    sc = te[['batter', 'pitcher', 'stand']].drop_duplicates().merge(U, on=['pitcher', 'stand']).merge(P, on=['batter', f])
    sc['c'] = sc.lift * sc.post
    S = sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s').reset_index()
    te = te.merge(S, on=['batter', 'pitcher', 'stand'])
    te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean')
    te['yt'] = te.tb - te.groupby('batter').tb.transform('mean')
    def slope(d, col):
        x = d.s - d.s.mean(); return (x * d[col]).sum() / (x * x).sum()
    days = te.game_date.unique(); idx = {d: te.index[te.game_date == d] for d in days}
    bs = []
    for _ in range(200):
        pick = rng.choice(days, len(days)); ii = np.concatenate([idx[d] for d in pick])
        bs.append(slope(te.loc[ii], 'y'))
    # what the score is worth: sd of per-game score over ~2.6 starter PAs
    return dict(family=f, test=test_year, tau=np.sqrt(max(t2, 0)), pas=len(te), sd_s=te.s.std(),
                slope_xtb=slope(te, 'y'), lo=np.percentile(bs, 5), hi=np.percentile(bs, 95), slope_tb=slope(te, 'yt'))


rows = []
if __name__ == '__main__':
  for f in ['pgcell', 'cell', 'pg']:
    for ty, tr, uy in [(2023, [2022], 2022), (2024, [2022, 2023], 2023), (2025, [2022, 2023, 2024], 2024), (2026, [2022, 2023, 2024, 2025], 2025)]:
        r = run(f, ty, tr, uy); r['train'] = str(tr); rows.append(r); print(r, flush=True)
pd.set_option('display.width', 250)
if rows:
  R = pd.DataFrame(rows); print(R.round(4))
  R.to_csv('/mnt/project-files/edge_hunt/matchup_transfer.csv', index=False)
