"""Defense check: does a team's OAA at a position (prior season, and same season for reference) predict extra-base
hits / hits on balls hit toward that position, beyond exit velo x launch angle x direction?"""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *
pa = load()
teams = pa.groupby('game_pk').bat_team.unique()
pa['fld'] = [t[0] if len(t) == 2 and t[1] == bt else (t[1] if len(t) == 2 else None) for t, bt in zip(pa.game_pk.map(teams), pa.bat_team)]
b = pa[(pa.k == 0) & (pa.bb == 0) & pa.launch_speed.notna() & pa.hc_x.notna() & (pa.year >= 2024)].copy()
b['x2'] = (b.tb >= 2).astype(float); b['h'] = (b.tb >= 1).astype(float)
ang = np.degrees(np.arctan2(b.hc_x - 125.42, 198.27 - b.hc_y)); b['pull'] = np.where(b.stand == 'R', -ang, ang)
b['cd'] = np.digitize(b.pull, [-27, -9, 9, 27]); b['tr'] = np.where(b.launch_angle < 10, 'gb', 'air')
b['ce'] = np.digitize(b.launch_speed, np.arange(40, 125, 3)); b['cl'] = np.digitize(b.launch_angle, np.arange(-60, 80, 4))
for v in ['x2', 'h']:
    g = b.groupby(['ce', 'cl', 'cd'])[v].transform('mean'); b['r_' + v] = b[v] - g
R = {0: ('2B', 'RF'), 1: ('2B', 'RF'), 2: ('SS', 'CF'), 3: ('SS', 'LF'), 4: ('3B', 'LF')}
L = {0: ('SS', 'LF'), 1: ('SS', 'LF'), 2: ('2B', 'CF'), 3: ('2B', 'RF'), 4: ('1B', 'RF')}
b['pos'] = [ (R if s == 'R' else L)[d][0 if t == 'gb' else 1] for s, d, t in zip(b.stand, b.cd, b.tr)]
o = pd.read_parquet('/mnt/user-data/uploads/baseball-model/data/lb_oaa.parquet'); o = o[o.display_team_name != '---']
TEAM = {'Nationals': 'WSH', 'Red Sox': 'BOS', 'Brewers': 'MIL', 'Angels': 'LAA', 'Braves': 'ATL', 'Mets': 'NYM', 'Astros': 'HOU',
        'Marlins': 'MIA', 'Cardinals': 'STL', 'Blue Jays': 'TOR', 'Cubs': 'CHC', 'White Sox': 'CWS', 'Reds': 'CIN', 'Dodgers': 'LAD',
        'Athletics': 'ATH', 'Padres': 'SD', 'Phillies': 'PHI', 'Guardians': 'CLE', 'Twins': 'MIN', 'Tigers': 'DET', 'Rays': 'TB',
        'Yankees': 'NYY', 'D-backs': 'AZ', 'Rockies': 'COL', 'Giants': 'SF', 'Orioles': 'BAL', 'Mariners': 'SEA', 'Pirates': 'PIT',
        'Rangers': 'TEX', 'Royals': 'KC'}
o['team'] = o.display_team_name.map(TEAM)
D = o.groupby(['year', 'team', 'primary_pos_formatted']).outs_above_average.sum().rename('oaa').reset_index().rename(columns={'primary_pos_formatted': 'pos', 'team': 'fld'})
D_prior = D.assign(year=D.year + 1).rename(columns={'oaa': 'oaa_prior'})
b = b.merge(D, on=['year', 'fld', 'pos'], how='left').merge(D_prior, on=['year', 'fld', 'pos'], how='left')
rng = np.random.default_rng(5)
for col, yrs in [('oaa', [2024, 2025, 2026]), ('oaa_prior', [2025, 2026])]:
    d = b[b.year.isin(yrs) & b[col].notna()]
    for v in ['r_x2', 'r_h']:
        for t in ['gb', 'air']:
            dd = d[d.tr == t]; x = dd[col] - dd[col].mean()
            sl = (x * dd[v]).sum() / (x * x).sum()
            days = dd.game_date.unique(); ix = dd.groupby('game_date').indices; xs = x.values; ys = dd[v].values
            bs = []
            for _ in range(150):
                ii = np.concatenate([ix[k] for k in rng.choice(days, len(days))]); xx = xs[ii] - xs[ii].mean(); bs.append((xx * ys[ii]).sum() / (xx * xx).sum())
            print(f'{col:9s} {v:5s} {t:3s}: per 10 OAA {1000*sl:+.2f} per 100 BIP x10 ({1000*np.percentile(bs,5):+.2f}..{1000*np.percentile(bs,95):+.2f}), n {len(dd)}')
print('sd of team-position OAA', round(D.oaa.std(), 1))
