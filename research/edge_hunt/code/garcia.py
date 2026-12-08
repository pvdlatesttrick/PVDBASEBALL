import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *
B = 671277
pa = load(); pa['pgcell'] = np.where(pa.pcls.notna() & pa.cell.notna(), pa.pcls + ':' + pa.cell, None)
g = pa[pa.batter == B].copy()
print('PAs by year', g.groupby('year').size().to_dict(), 'stand', g.stand.value_counts().to_dict())
print('overall xTB/PA', round(g.xtb.mean(), 3), 'TB/PA', round(g.tb.mean(), 3), 'K', round(g.k.mean(), 3))
lgL = pa[pa.stand == 'L']
# 1) heat map: his xTB per PA by cell (terminal pitch) vs league LHB, old vs new
print('\n== heat map: xTB per PA ending on that pitch, Garcia vs league LHB ==')
for f in ['pcls', 'cell', 'pgcell']:
    a = g.groupby(f).agg(n=('xtb', 'size'), g=('xtb', 'mean'))
    a['lg'] = lgL.groupby(f).xtb.mean()
    a['old'] = g[g.year <= 2024].groupby(f).xtb.mean(); a['new'] = g[g.year >= 2025].groupby(f).xtb.mean()
    a['n_old'] = g[g.year <= 2024].groupby(f).size(); a['n_new'] = g[g.year >= 2025].groupby(f).size()
    a['diff'] = a.g - a.lg
    print(a.sort_values('diff', ascending=False).round(3).to_string())
# 2) by pitcher traits (the pitcher's season profile), vs his own norm; old vs new halves
pit = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['pitcher', 'year', 'stand', 'pg', 'cell', 'release_speed', 'arm_angle', 'p_throws'])
pit['pcls'] = np.select([pit.pg.isin(HARD), pit.pg.isin(BRK), pit.pg.isin(OFF)], ['hard', 'brk', 'off'], None)
L = pit[pit.stand == 'L']
prof = pd.DataFrame({
  'fbv': L[L.pg.isin(['FF', 'SI'])].groupby(['pitcher', 'year']).release_speed.mean(),
  'arm': L.groupby(['pitcher', 'year']).arm_angle.median(),
  'hard_share': L.groupby(['pitcher', 'year']).pcls.apply(lambda s: (s == 'hard').mean()),
  'brk_share': L.groupby(['pitcher', 'year']).pcls.apply(lambda s: (s == 'brk').mean()),
  'off_share': L.groupby(['pitcher', 'year']).pcls.apply(lambda s: (s == 'off').mean()),
  'up_share': L.groupby(['pitcher', 'year']).cell.apply(lambda s: s.str.startswith('hi').mean()),
  'down_share': L.groupby(['pitcher', 'year']).cell.apply(lambda s: s.str.startswith('lo').mean()),
  'in_share': L.groupby(['pitcher', 'year']).cell.apply(lambda s: s.str.endswith('-in').mean()),
  'away_share': L.groupby(['pitcher', 'year']).cell.apply(lambda s: s.str.endswith('-aw').mean()),
  'n': L.groupby(['pitcher', 'year']).size()})
prof = prof[prof.n >= 150]
prof.to_parquet('/root/eh/prof_vsL.parquet')
g = g.join(prof, on=['pitcher', 'year'])
print('\n== Garcia xTB/PA vs his own mean by pitcher-trait tercile (league LHB same split for reference) ==')
pl = lgL.join(prof, on=['pitcher', 'year'])
for t in ['fbv', 'arm', 'hard_share', 'brk_share', 'off_share', 'up_share', 'down_share', 'in_share', 'away_share']:
    q = prof[t].quantile([1/3, 2/3]).values
    for d in (g, pl): d['b'] = np.digitize(d[t], q).astype(float); d.loc[d[t].isna(), 'b'] = np.nan
    a = g.groupby('b').agg(n=('xtb', 'size'), x=('xtb', 'mean'))
    a['old'] = g[g.year <= 2024].groupby('b').xtb.mean(); a['new'] = g[g.year >= 2025].groupby('b').xtb.mean()
    a['lg'] = pl.groupby('b').xtb.mean()
    a['rel'] = (a.x - g.xtb.mean()) - (a.lg - pl.xtb.mean())
    print(t, 'cuts', q.round(2)); print(a.round(3).to_string())
g[['pitcher','year','xtb','tb','p_throws','player_name','pgcell','game_date']].to_parquet('/root/eh/garcia_pa.parquet')
