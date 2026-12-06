"""Four Savant features for the over-1.5-TB base, built for one target season Y.

Every value for a game on day d uses data dated before d (prior seasons, plus this season's days < d).
Keys (rule 1):
  batter = MLBAM id.  park = home_team of the game being predicted (scheduled venue, known pregame), with era ids
  (ATH <= 2024 Coliseum vs 2025+ Sacramento, TB 2025 Steinbrenner, BAL 2025+ after the LF wall moved).
  stand  = the hitter's side vs the TRUE starter (pa.parquet vs_st == 1); for switch hitters that is a
           deterministic function of the starter's hand, which is known pregame.  No other pitcher key.

Features (all as per-ball-in-play shifts that plug into the mechanistic base, P(1B|BIP) and P(2+|BIP)):
  1. PARK  r1_p/r2_p   = one number per park: actual 1B / 2+ over EV-LA-expected, balls in that park, Y-3..Y-1.
           r1_ps/r2_ps = same, split by batter side (park x stand).  Shrunk to 1 with K balls.
  2. DIR   d1_dir/d2_dir = hitter's average over his past balls of P(.|EV,LA,spray 5 bins) - P(.|EV,LA).
           This is what pull-air hitters gain (direction is not in the base's EV/LA grid).  pullair = share
           of past BIP pulled (>15 deg) at 10-50 deg launch.
  3. SPEED d1_spd/d2_spd = slope of (actual - direction-grid expectation) on sprint speed, grounders vs air,
           fit on prior seasons' balls with that season's sprint speed; applied with the hitter's Y-1 sprint
           speed (Savant leaderboard, finished season) and his ball-type mix.  No Y-1 speed -> 0.
  4. BAT   blast / sq / bspd = hitter's blast and squared-up rate per competitive swing and mean bat speed,
           prior seasons + this season to d-1, recency-weighted and shrunk to league (bat tracking 2023 H2 on).
usage: python3 features.py 2025
"""
import sys, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
Y = int(sys.argv[1])
W = '/home/user/work'
pa = pd.read_parquet('/mnt/project-files/edge_hunt/cache/pa.parquet')
pa['gd'] = pd.to_datetime(pa.game_date).dt.strftime('%Y-%m-%d')
pa = pa[pa.year <= Y]; pa['batter'] = pa.batter.astype('int64'); pa['game_pk'] = pa.game_pk.astype('int64')
YW = {Y - 2: 0.4, Y - 1: 0.7, Y: 1.0}          # same a-priori recency weights as build_mbase


def park_id(team, year):
    t = np.asarray(team, dtype=object).copy(); yr = np.asarray(year)
    t = np.where((t == 'ATH') & (yr >= 2025), 'ATH25', t)
    t = np.where((t == 'TB') & (yr == 2025), 'TB25', t)
    t = np.where((t == 'BAL') & (yr >= 2025), 'BAL25', t)
    return t


pa['park'] = park_id(pa.home_team.values, pa.year.values)

# ---- balls in play -------------------------------------------------------------------------
b = pa[(pa.k == 0) & (pa.bb == 0) & pa.launch_speed.notna() & pa.launch_angle.notna() & pa.hc_x.notna()].copy()
b['x1'] = (b.tb == 1).astype(float); b['x2'] = (b.tb >= 2).astype(float)
ang = np.degrees(np.arctan2(b.hc_x - 125.42, 198.27 - b.hc_y)); b['pullang'] = np.where(b.stand == 'R', -ang, ang)
b['cd'] = np.digitize(b.pullang, [-27, -9, 9, 27])
b['ce'] = np.digitize(b.launch_speed, np.arange(40, 125, 3)); b['cl'] = np.digitize(b.launch_angle, np.arange(-60, 80, 4))
b['air'] = (b.launch_angle >= 10).astype(int)
b['bt'] = pd.cut(b.launch_angle, [-99, 10, 25, 50, 99], labels=['gb', 'ld', 'fb', 'pu']).astype(str) + '_' + \
          np.select([b.pullang > 15, b.pullang < -15], ['pull', 'oppo'], 'cent')
BT = sorted(b.bt.unique())
b['pa_air'] = ((b.pullang > 15) & b.launch_angle.between(10, 50)).astype(float)
tr = b[b.year < Y]
print(f'target {Y}: training balls {len(tr):,} from {sorted(tr.year.unique())}')


def grid(keys, col, prior_col=None, k=20):
    g = tr.groupby(keys)[col].agg(['mean', 'size'])
    idx = b.set_index(keys).index
    m = idx.map(g['mean']).astype(float); n = np.nan_to_num(idx.map(g['size']).astype(float))
    base = b[prior_col].values if prior_col else np.full(len(b), tr[col].mean())
    w = n / (n + k)
    return np.where(n > 0, w * np.nan_to_num(m) + (1 - w) * base, base)


for c in ('x1', 'x2'):
    b[c + 'A'] = grid(['ce', 'cl'], c, None, 5)          # EV/LA grid (what the base uses)
    b[c + 'B'] = grid(['ce', 'cl', 'cd'], c, c + 'A')    # + spray direction
tr = b[b.year < Y]

# ---- 1. park factors (balls in that park, Y-3..Y-1, vs EV/LA expectation) ---------------------
K = 300
pw = tr[tr.year >= Y - 3]
def pf(keys):
    g = pw.groupby(keys).agg(a1=('x1', 'sum'), e1=('x1A', 'sum'), a2=('x2', 'sum'), e2=('x2A', 'sum'))
    for i in ('1', '2'):
        p = g['e' + i].sum() / len(pw)                       # league expected rate per ball
        g['r' + i] = (g['a' + i] + K * p) / (g['e' + i] + K * p)   # K balls of prior at ratio 1
    return g
P1 = pf(['park']); PS = pf(['park', 'stand'])
print('park x side, 2+ bases factor, biggest splits:')
pv = PS.r2.unstack(); pv['gap'] = pv.L - pv.R
print(pv.reindex(pv.gap.abs().sort_values(ascending=False).index).head(8).round(3).to_string())

# ---- 3. sprint speed slopes -------------------------------------------------------------------
ss = pd.read_parquet(f'{W}/sprint_speed_2022_2026.parquet')
ssm = ss.set_index(['player_id', 'season']).sprint_speed
LGS = 27.0
tr = tr.assign(spd=[ssm.get((p, y), np.nan) for p, y in zip(tr.batter, tr.year)]).dropna(subset=['spd'])
SL = {}
for air in (0, 1):
    t = tr[tr.air == air]; x = t.spd - LGS
    for c in ('x1', 'x2'):
        r = t[c] - t[c + 'B']; SL[(air, c)] = (x * r).sum() / (x * x).sum()
SLF = {}
rows = []
for t_, g_ in tr.groupby('bt'):
    x = g_.spd - LGS
    for c in ('x1', 'x2'):
        r = g_[c] - g_[c + 'B']; SLF[(t_, c)] = (x * r).sum() / (x * x).sum()
    rows.append((t_, len(g_), g_.x1.mean(), g_.x2.mean(), SLF[(t_, 'x1')], SLF[(t_, 'x2')]))
print('conversion by ball type (training seasons) and change per +1 ft/s sprint speed:')
print(pd.DataFrame(rows, columns=['type', 'balls', '1B rate', '2B+ rate', '1B per ft/s', '2B+ per ft/s']).round(4).to_string(index=False))
print('sprint speed slopes per ft/s (grounders, air):  1B %+.4f %+.4f   2B+ %+.4f %+.4f' %
      (SL[(0, 'x1')], SL[(1, 'x1')], SL[(0, 'x2')], SL[(1, 'x2')]))

# ---- as-of hitter accumulation (prior seasons weighted + this season before d) -----------------
def asof(daily, cols, frame):
    """daily: batter, gd, year, cols (sums). Returns frame rows (batter, gd) with weighted sums as of start of gd."""
    d = daily[daily.year.isin(YW)].copy(); d['batter'] = d.batter.astype('int64')
    frame = frame.assign(batter=frame.batter.astype('int64'))
    w = d.year.map(YW).values
    for c in cols: d[c] = d[c] * w
    prior = d[d.year < Y].groupby('batter')[cols].sum()
    cur = d[d.year == Y].groupby(['batter', 'gd'])[cols].sum().groupby(level=0).cumsum().reset_index()
    f = frame[['batter', 'gd']].drop_duplicates().sort_values('gd')
    cur = cur.sort_values('gd'); cur['gd_eff'] = cur.gd
    # shift: value usable on day d = cumulative through days < d
    m = pd.merge_asof(f.assign(gdt=pd.to_datetime(f.gd)).sort_values('gdt'),
                      cur.assign(gdt=pd.to_datetime(cur.gd) + pd.Timedelta(days=1))[['batter', 'gdt'] + cols].sort_values('gdt'),
                      on='gdt', by='batter', direction='backward')
    m = m.set_index(['batter', 'gd'])[cols].fillna(0)
    pr = prior.reindex(m.index.get_level_values(0)).fillna(0).values
    return pd.DataFrame(m.values + pr, index=m.index, columns=cols)


Z = pd.read_parquet('/mnt/user-data/uploads/baseball-model/rebuild-2026-12-05/' +
                    ('mbase_raw_2026_wk.parquet' if Y == 2026 else f'mbase_raw_{Y}.parquet'))[['game_pk', 'batter', 'gd']].astype({'game_pk': 'int64', 'batter': 'int64'})
b['dd1'] = b.x1B - b.x1A; b['dd2'] = b.x2B - b.x2A; b['one'] = 1.0
daily = b.groupby(['batter', 'gd', 'year']).agg(n=('one', 'sum'), dd1=('dd1', 'sum'), dd2=('dd2', 'sum'),
                                                 pa_air=('pa_air', 'sum'), air=('air', 'sum')).reset_index()
bt = pd.crosstab([b.batter, b.gd, b.year], b.bt).reset_index()
daily = daily.merge(bt, on=['batter', 'gd', 'year'])
A = asof(daily, ['n', 'dd1', 'dd2', 'pa_air', 'air'] + BT, Z)
lgbt = tr.bt.value_counts(normalize=True)
for t_ in BT: A['sh_' + t_] = (A[t_] + 50 * lgbt.get(t_, 0)) / (A.n + 50)
lg_air = tr.air.mean(); lg_pa = tr.pa_air.mean()
k = 30   # direction shift is an average of expectations: little noise, light shrink
A['d1_dir'] = A.dd1 / (A.n + k); A['d2_dir'] = A.dd2 / (A.n + k)
A['pullair'] = (A.pa_air + 100 * lg_pa) / (A.n + 100)
A['airsh'] = (A.air + 50 * lg_air) / (A.n + 50)

bd = pd.read_parquet(f'{W}/bat_daily.parquet')
bd['gd'] = bd.gd.astype(str)
B = asof(bd.rename(columns={}), ['nsw', 'nsq', 'nbl', 'sbs'], Z)
lsq = bd.nsq.sum() / bd.nsw.sum(); lbl = bd.nbl.sum() / bd.nsw.sum(); lbs = bd.sbs.sum() / bd.nsw.sum()
B['sq'] = (B.nsq + 150 * lsq) / (B.nsw + 150); B['blast'] = (B.nbl + 150 * lbl) / (B.nsw + 150)
B['bspd'] = (B.sbs + 50 * lbs) / (B.nsw + 50); B['nsw'] = B.nsw

# ---- assemble per (game_pk, batter) ------------------------------------------------------------
g = pa[(pa.year == Y) & (pa.vs_st == 1)].groupby(['game_pk', 'batter']).agg(stand=('stand', 'first')).reset_index()
gp = pa[pa.year == Y].groupby('game_pk').agg(home_team=('home_team', 'first')).reset_index()
gp['park'] = park_id(gp.home_team.values, np.full(len(gp), Y))
F = Z.merge(gp[['game_pk', 'park']], on='game_pk', how='left').merge(g, on=['game_pk', 'batter'], how='left')
F = F.join(A[['n', 'd1_dir', 'd2_dir', 'pullair', 'airsh'] + ['sh_' + t_ for t_ in BT]], on=['batter', 'gd']).join(B[['nsw', 'sq', 'blast', 'bspd']], on=['batter', 'gd'])
F['r1_p'] = F.park.map(P1.r1); F['r2_p'] = F.park.map(P1.r2)
ix = pd.MultiIndex.from_arrays([F.park, F.stand])
F['r1_ps'] = ix.map(PS.r1); F['r2_ps'] = ix.map(PS.r2)
F['r1_ps'] = F.r1_ps.fillna(F.r1_p); F['r2_ps'] = F.r2_ps.fillna(F.r2_p)
sp = ss[ss.season == Y - 1].set_index('player_id').sprint_speed
F['spd'] = F.batter.map(sp)
x = (F.spd - LGS).fillna(0)
air = F.airsh.fillna(lg_air)
F['d1_spd'] = x * ((1 - air) * SL[(0, 'x1')] + air * SL[(1, 'x1')])
F['d2_spd'] = x * ((1 - air) * SL[(0, 'x2')] + air * SL[(1, 'x2')])
for c in ('x1', 'x2'):
    F['d' + c[1] + '_spdf'] = x * sum(F['sh_' + t_].fillna(lgbt.get(t_, 0)) * SLF[(t_, c)] for t_ in BT)
fill = {'d1_spdf': 0, 'd2_spdf': 0, 'r1_p': 1, 'r2_p': 1, 'r1_ps': 1, 'r2_ps': 1, 'd1_dir': 0, 'd2_dir': 0, 'pullair': lg_pa, 'sq': lsq, 'blast': lbl, 'bspd': lbs, 'n': 0, 'nsw': 0}
print('coverage: park %.3f stand %.3f sprint %.3f past BIP>=50 %.3f swings>=100 %.3f' %
      (F.r2_p.notna().mean(), F.stand.notna().mean(), F.spd.notna().mean(), (F.n >= 50).mean(), (F.nsw >= 100).mean()))
F = F.fillna(fill)
for c in ['d2_dir', 'd2_spd', 'd1_spd', 'pullair', 'blast', 'sq', 'r2_ps']:
    print(f'  {c:8s} sd {F[c].std():.4f}  p5 {F[c].quantile(.05):+.4f}  p95 {F[c].quantile(.95):+.4f}')
F.drop(columns=['gd']).to_parquet(f'{W}/feat_{Y}.parquet')
print('saved', len(F))
