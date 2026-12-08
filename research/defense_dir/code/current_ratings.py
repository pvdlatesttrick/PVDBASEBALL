"""Does a hitter's batted-ball direction x the ACTUAL opposing fielders at those spots predict 2+ TB beyond Mbase?
Fielder ratings are built from Statcast outcomes (not OAA): on balls hit into a fielder's zone, actual hit / 2+ bases
minus expectation from an (EV, LA, 5-bin direction) grid, minus the park x zone effect. Prior seasons only, shrunk
with odd/even signal variance. Defense = the team's STARTING fielders (first pitch; lineups are public pre-game).
Hitter zone mix = his prior-season BIP shares by zone. Score year TY; nothing from TY is used except the lineup."""
import pandas as pd, numpy as np, sys, warnings; warnings.filterwarnings('ignore')
TY = 2027; OUT = '/mnt/project-files/defense_dir'
b = pd.read_parquet('/tmp/dd_bip.parquet')
b['x2'] = (b.tb >= 2).astype(float); b['xh'] = (b.tb >= 1).astype(float); b['x1'] = (b.tb == 1).astype(float)
phi = np.degrees(np.arctan2(b.hc_x - 125.42, 198.27 - b.hc_y))        # + = toward RF
b['pull'] = np.where(b.stand == 'R', -phi, phi); b['cd'] = np.digitize(b.pull, [-27, -9, 9, 27])
b['air'] = b.launch_angle >= 10
gbz = np.select([phi < -28, phi < 0, phi < 28], ['3B', 'SS', '2B'], '1B'); ofz = np.select([phi < -15, phi < 15], ['LF', 'CF'], 'RF')
b['zone'] = np.where(b.air, ofz, gbz)
POS = {'1B': 'fielder_3', '2B': 'fielder_4', '3B': 'fielder_5', 'SS': 'fielder_6', 'LF': 'fielder_7', 'CF': 'fielder_8', 'RF': 'fielder_9'}
b['fid'] = 0
for z, c in POS.items(): b.loc[b.zone == z, 'fid'] = b.loc[b.zone == z, c]
b['ce'] = np.digitize(b.launch_speed, np.arange(40, 125, 3)); b['cl'] = np.digitize(b.launch_angle, np.arange(-60, 80, 4))
tr = b[b.year < TY].copy()
# expectation grids (EV, LA, direction) for 2+ and for any hit
for y in ['x2', 'xh']:
    gA = tr.groupby(['ce', 'cl'])[y].mean(); gB = tr.groupby(['ce', 'cl', 'cd'])[y].agg(['mean', 'size'])
    a = b.set_index(['ce', 'cl']).index.map(gA).astype(float); a = np.where(np.isnan(a), tr[y].mean(), a)
    m = np.nan_to_num(b.set_index(['ce', 'cl', 'cd']).index.map(gB['mean']).astype(float)); n = np.nan_to_num(b.set_index(['ce', 'cl', 'cd']).index.map(gB['size']).astype(float))
    w = n / (n + 20); b['g' + y] = np.where(n > 0, w * m + (1 - w) * a, a); b['r' + y] = b[y] - b['g' + y]
# park x zone x side effect (train), shrunk, removed before rating fielders. Skip park eras that changed.
NEW = {('BAL', 2025), ('ATH', 2025), ('TB', 2025), ('TB', 2026)}
b['park_era'] = b.home_team + np.where(b.home_team.eq('BAL') & (b.year >= 2025), '25', '') + np.where(b.home_team.eq('ATH') & (b.year >= 2025), '25', '') + \
    np.where(b.home_team.eq('TB') & (b.year == 2025), '25', '')
tr = b[b.year < TY]
PKZ = {}
for y in ['x2', 'xh']:
    pk = tr.groupby(['park_era', 'zone', 'stand'])['r' + y].agg(['sum', 'size'])
    pk['pz'] = pk['sum'] / (pk['size'] + 300)
    b['pz' + y] = b.set_index(['park_era', 'zone', 'stand']).index.map(pk.pz).astype(float); b['pz' + y] = b['pz' + y].fillna(0)
    b['q' + y] = b['r' + y] - b['pz' + y]; PKZ[y] = pk.pz
tr = b[b.year < TY]
# fielder x zone rating, shrunk with odd/even tau2
R = {}
for y in ['x2', 'xh']:
    col = 'q' + y; odd = tr.game_pk % 2 == 1
    A = tr[odd].groupby(['fid', 'zone'])[col].agg(['mean', 'size']); Bq = tr[~odd].groupby(['fid', 'zone'])[col].agg(['mean', 'size'])
    mm = A.join(Bq, lsuffix='a', rsuffix='c').dropna(); mm = mm[(mm.sizea >= 40) & (mm.sizec >= 40)]
    out = []
    for z, g in tr.groupby('zone'):
        mz = mm.xs(z, level='zone') if z in mm.index.get_level_values('zone') else None
        s2 = g[col].var(); t2 = max(np.cov(mz.meana, mz.meanc)[0, 1], 0) if mz is not None and len(mz) > 20 else 0
        f = g.groupby('fid')[col].agg(['mean', 'size']); f['k'] = t2 / (t2 + s2 / f['size']) if t2 > 0 else 0
        f['rt'] = f['mean'] * f.k; f['zone'] = z; out.append(f.reset_index()[['fid', 'zone', 'rt', 'size']])
        R.setdefault('tau', []).append((y, z, np.sqrt(t2), len(mz) if mz is not None else 0))
    R[y] = pd.concat(out).set_index(['fid', 'zone'])

for y in ['x2','xh']: R[y].to_parquet(f'{OUT}/ratings_{y}_thru2026.parquet')
tr.groupby(['batter', 'zone']).size().unstack(fill_value=0).to_parquet(f'{OUT}/hitter_zone_counts_thru2026.parquet')
pd.Series(PKZ['x2']).to_frame('pz').to_parquet(f'{OUT}/park_zone_x2_thru2026.parquet'); pd.Series(PKZ['xh']).to_frame('pz').to_parquet(f'{OUT}/park_zone_xh_thru2026.parquet')
