"""Does a hitter's batted-ball direction x the ACTUAL opposing fielders at those spots predict 2+ TB beyond Mbase?
Fielder ratings are built from Statcast outcomes (not OAA): on balls hit into a fielder's zone, actual hit / 2+ bases
minus expectation from an (EV, LA, 5-bin direction) grid, minus the park x zone effect. Prior seasons only, shrunk
with odd/even signal variance. Defense = the team's STARTING fielders (first pitch; lineups are public pre-game).
Hitter zone mix = his prior-season BIP shares by zone. Score year TY; nothing from TY is used except the lineup."""
import pandas as pd, numpy as np, sys, warnings; warnings.filterwarnings('ignore')
TY = int(sys.argv[1]); OUT = '/mnt/project-files/defense_dir'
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
print(f'== {TY}: fielder signal sd (per BIP in zone) ==')
for y, z, t, n in R['tau']: print(f'  {y} {z}: sd {100*t:.2f}pp  ({n} fielders w/ 40+ both halves)')
# 1) ball-level validation in TY: does the prior rating of the fielder actually standing there predict q?
te = b[b.year == TY].copy()
for y in ['x2', 'xh']:
    te['rt' + y] = te.set_index(['fid', 'zone']).index.map(R[y].rt).astype(float); te['rt' + y] = te['rt' + y].fillna(0)
    x = te['rt' + y]; q = te['q' + y]; sl = (x * (q - q.mean())).sum() / (x * (x - x.mean())).sum()
    se = np.sqrt(q.var() / (x * (x - x.mean())).sum())
    print(f'  ball-level {y}: slope {sl:.2f} +- {se:.2f} (1.0 = ratings calibrated), rating sd {100*x.std():.2f}pp')
# 2) hitter zone mix (prior seasons) and league mix by side
mix = tr.groupby(['batter', 'zone']).size().unstack(fill_value=0); nb = mix.sum(axis=1); mixs = mix.div(nb, axis=0)
st = tr.groupby('batter').stand.agg(lambda s: s.mode().iloc[0])
lgm = tr.groupby(['stand', 'zone']).size().unstack(); lgm = lgm.div(lgm.sum(axis=1), axis=0)
# shrink hitter mix toward league mix of his side (k = n/(n+100))
kk = (nb / (nb + 100)).values[:, None]
mixs = mixs * kk + lgm.loc[st.reindex(mixs.index).values].values * (1 - kk)
# hitter direction value (dirq style) for subsets
b['dgx2'] = b.gx2 - b.set_index(['ce', 'cl']).index.map(tr.groupby(['ce', 'cl']).x2.mean()).astype(float)
dv = b[b.year < TY].groupby('batter').dgx2.agg(['mean', 'size']); dv['dir'] = dv['mean'] * dv['size'] / (dv['size'] + 150)
# 3) game-level features
SD = pd.read_parquet(f'{OUT}/starting_defense.parquet')
pa = pd.read_parquet('/mnt/project-files/edge_hunt/cache/pa.parquet', columns=['game_pk', 'batter', 'bat_team', 'home_team', 'stand', 'year'])
gb_ = pa[pa.year == TY].groupby(['game_pk', 'batter']).agg(bat_team=('bat_team', 'first'), home=('home_team', 'first'), stand=('stand', 'first')).reset_index()
MP = f'/mnt/user-data/uploads/baseball-model/rebuild-2026-12-05/mbase_raw_{TY}.parquet' if TY != 2024 else f'{OUT}/mbase_raw_2024.parquet'
M = pd.read_parquet(MP)
M = M.merge(gb_, on=['game_pk', 'batter'], how='inner')
gt = pa[pa.year == TY].groupby('game_pk').agg(h=('home_team', 'first'))
aw = b[b.year == TY].groupby('game_pk').away_team.first()
M['away'] = M.game_pk.map(aw); M['def_team'] = np.where(M.bat_team == M.home, M.away, M.home)
M = M.merge(SD[SD.year == TY].drop(columns='year'), on=['game_pk', 'def_team'], how='left')
Z = list(POS)
for y in ['x2', 'xh']:
    rt = R[y].rt
    for z in Z: M[f'f_{y}_{z}'] = pd.Series(list(zip(M[POS[z]], [z] * len(M)))).map(rt).fillna(0).values
hm = mixs.reindex(M.batter); hm = hm.fillna(pd.DataFrame(lgm.loc[M.stand.values].values, index=hm.index, columns=lgm.columns))
lm = lgm.loc[M.stand.values]
for y in ['x2', 'xh']:
    F_ = M[[f'f_{y}_{z}' for z in Z]].values
    M[f'spec_{y}'] = (F_ * hm[Z].values).sum(1); M[f'gen_{y}'] = (F_ * lm[Z].values).sum(1)
    M[f'exc_{y}'] = M[f'spec_{y}'] - M[f'gen_{y}']
M['park_era'] = M.home + np.where(M.home.eq('BAL') & (TY >= 2025), '25', '') + np.where(M.home.eq('ATH') & (TY >= 2025), '25', '') + np.where(M.home.eq('TB') & (TY == 2025), '25', '')
for y in ['x2', 'xh']:
    PZ = np.column_stack([pd.Series(list(zip(M.park_era, [z] * len(M), M.stand))).map(PKZ[y]).fillna(0).values for z in Z])
    M[f'pfs_{y}'] = (PZ * hm[Z].values).sum(1); M[f'pfg_{y}'] = (PZ * lm[Z].values).sum(1); M[f'pfx_{y}'] = M[f'pfs_{y}'] - M[f'pfg_{y}']
M['dir'] = M.batter.map(dv.dir).fillna(0); M['nbip_prior'] = M.batter.map(nb).fillna(0)
def P(bb, e, n):
    a = 1 - bb - e; f = lambda k: 1 - a ** k - k * bb * a ** (k - 1); lo = np.floor(n); fr = n - lo
    return (1 - fr) * f(lo) + fr * f(lo + 1)
base = P(M.m_b, M.m_e, M.m_xpa)
def shift(d2, dh):   # per-BIP shifts in P(2+) and P(hit) -> per-PA b,e
    e = M.m_e + M.m_bip * d2; bb = M.m_b + M.m_bip * (dh - d2)
    return M.Mbase + P(bb.clip(0.001), e.clip(0.001), M.m_xpa) - base
M['A_gen'] = shift(M.gen_x2, M.gen_xh); M['A_spec'] = shift(M.spec_x2, M.spec_xh); M['A_exc'] = M.A_spec - M.A_gen + M.Mbase
M['gd'] = pd.to_datetime(M.gd)
M.to_parquet(f'{OUT}/games_{TY}.parquet')
te['dir'] = te.batter.map(dv.dir).fillna(0); te['nb'] = te.batter.map(nb).fillna(0)
te[['game_pk','game_date','batter','stand','home_team','def_team','zone','air','cd','launch_speed','launch_angle','fid','x2','xh','tb','gx2','gxh','qx2','qxh','rtx2','rtxh','dir','nb']].to_parquet(f'/tmp/te_{TY}.parquet')
R['x2'].to_parquet(f'{OUT}/ratings_x2_{TY}.parquet'); R['xh'].to_parquet(f'{OUT}/ratings_xh_{TY}.parquet')
rng = np.random.default_rng(7); y_ = M.hit - M.Mbase
def slope(x, y):
    sl = (x * (y - y.mean())).sum() / (x * (x - x.mean())).sum(); return sl
def boot_slope(d, col, B=300):
    days = d.gd.unique(); g = {k: v for k, v in d.groupby('gd')}; out = []
    for _ in range(B):
        dd = pd.concat([g[k] for k in rng.choice(days, len(days))]); out.append(slope(dd[col] - dd.Mbase, dd.hit - dd.Mbase))
    return np.percentile(out, [5, 95])
print(f'== {TY} game level: {len(M)} hitter-games, defense matched {M.fielder_7.notna().mean():.3f} ==')
for col in ['A_gen', 'A_spec', 'A_exc']:
    x = M[col] - M.Mbase; lo, hi = boot_slope(M, col)
    print(f'  {col}: adj sd {100*x.std():.2f}pp, slope {slope(x, y_):.2f} (90% CI {lo:.2f}..{hi:.2f})')
def topn(d, col, n):
    days = d.gd.unique(); g = {k: v for k, v in d.groupby('gd')}; bs = []
    for _ in range(300):
        dd = pd.concat([g[k] for k in rng.choice(days, len(days))]); bs.append(dd.nlargest(n, col).hit.mean() - dd.nlargest(n, 'Mbase').hit.mean())
    return d.nlargest(n, 'Mbase').hit.mean(), d.nlargest(n, col).hit.mean(), np.percentile(bs, [5, 95])
for col in ['A_gen', 'A_spec']:
    for n in (500, 1000):
        a, c, ci = topn(M, col, n); print(f'  top{n} {col}: base {a:.3f} new {c:.3f} diff {100*(c-a):+.1f}pp CI {100*ci[0]:+.1f}..{100*ci[1]:+.1f}')
