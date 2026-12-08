"""Temperature x hitter: is there player-specific sensitivity to heat (beyond league, which density already covers)?
Outcomes: actual TB per PA, and carry = actual TB - xSLG-based xTB (temperature shows up in carry, not in EV/LA).
Open-air games 2024-26. Also group test: fly-ball hitters (top-third air rate) in heat vs cold."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *
pa = load(); pa = pa[pa.year >= 2024]
w = pd.read_parquet('/mnt/user-data/uploads/baseball-model/data/weather.parquet'); w['gd'] = pd.to_datetime(w.gd)
print('weather parks not in statcast:', set(w.park) - set(pa.home_team), '| statcast not in weather:', set(pa.home_team) - set(w.park))
w['park'] = w.park.replace({'ARI': 'AZ', 'OAK': 'ATH'})
pa = pa.merge(w[['park', 'gd', 'temp_f_19', 'dome']], left_on=['home_team', 'game_date'], right_on=['park', 'gd'], how='left')
print('matched', pa.temp_f_19.notna().mean().round(3))
pa = pa[(pa.dome == False) & pa.temp_f_19.notna()].copy()
pa['tb_'] = pa.tb; pa['carry'] = pa.tb - pa.xtb
pa['tmp'] = pd.cut(pa.temp_f_19, [-50, 65, 80, 150], labels=['cold', 'mild', 'hot']).astype(str)
for y in ['tb_', 'carry']:
    A = effects(pa[pa.year < 2026], 'tmp', y); B = effects(pa[pa.year == 2026], 'tmp', y); odd = pa.game_pk % 2 == 1
    t1 = tau2(A, B, 'tmp'); t2 = tau2(effects(pa[odd], 'tmp', y), effects(pa[~odd], 'tmp', y), 'tmp')
    print(y, f'time sd {np.sqrt(max(t1[0],0)):.3f} r {t1[1]:.3f} n {t1[2]} | odd/even sd {np.sqrt(max(t2[0],0)):.3f} r {t2[1]:.3f} n {t2[2]}')
# group: fly-ball hitters
b = pa[(pa.k == 0) & (pa.bb == 0) & pa.launch_angle.notna()]
air = (b.launch_angle >= 25).groupby(b.batter).mean(); n = b.groupby('batter').size(); air = air[n >= 150]
pa['fbh'] = pa.batter.map(pd.qcut(air, 3, labels=['gb', 'mid', 'fly']).astype(str))
t = pa[pa.fbh.notna()].groupby(['fbh', 'tmp']).carry.agg(['mean', 'size']).unstack()
print(t.round(4))
