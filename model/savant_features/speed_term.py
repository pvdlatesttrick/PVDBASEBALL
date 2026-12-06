"""Sprint speed term for the production base (added 2026-12-06, PR 9 / model/savant_features in the GitHub repo).

Keys and dates (rule 1):
  - hitter speed = his Savant sprint speed for the FINISHED prior season (lb_sprint_speed.parquet, season Y-1).
    No prior-season speed -> no shift (league average).
  - speed effect per ball type = slope of (actual - EV/LA/spray-grid expectation) on sprint speed, separately for
    grounders (launch angle < 10) and air balls, fit on PRIOR seasons' balls with that season's speed.
  - the hitter's grounder/air mix = his balls in prior seasons (weights .4/.7) + this season's days before d (1.0),
    shrunk to league with 50 balls. Nothing from the game being predicted or later.
  - per ball in play: d1 = shift in P(single), d2 = shift in P(2+ bases). Plugged into Mwk the same way as the
    backtest: per-PA b += P(BIP)*d1, e += P(BIP)*d2, P(TB>=2) recomputed with the base's PA-count mix.
Writes Mspd (and spd, d1_spd, d2_spd) into frame_true.parquet.  Run after make_frame.py, before fit_prod.py.
Backtest (no fitting on the target season): top-1000 +0.6pp 2023, +1.2pp 2025, 2026 +0.3 / +1.3 (both directions).
"""
import numpy as np, pandas as pd, sys, os
Y = 2026
DL = os.environ.get('STATCAST_DIR', '/Users/petervandixhoorn/Downloads')
LB = os.environ.get('SPRINT_FILE', '/Users/petervandixhoorn/Coding/baseball-model/data/lb_sprint_speed.parquet')
YW = {Y - 2: 0.4, Y - 1: 0.7, Y: 1.0}
LGS = 27.0
C = ['game_date', 'game_pk', 'batter', 'stand', 'events', 'launch_speed', 'launch_angle', 'hc_x', 'hc_y', 'game_type']


def balls(y):
    s = pd.read_parquet(f'{DL}/statcast_{y}.parquet', columns=C)
    s = s[(s.game_type == 'R') & s.events.notna() & s.launch_speed.notna() & s.launch_angle.notna() & s.hc_x.notna()]
    s = s[~s.events.isin(['strikeout', 'walk', 'hit_by_pitch', 'catcher_interf', 'strikeout_double_play', 'intent_walk'])].copy()
    s['x1'] = (s.events == 'single').astype(float); s['x2'] = s.events.isin(['double', 'triple', 'home_run']).astype(float)
    a = np.degrees(np.arctan2(s.hc_x - 125.42, 198.27 - s.hc_y)); pull = np.where(s.stand == 'R', -a, a)
    s['cd'] = np.digitize(pull, [-27, -9, 9, 27])
    s['ce'] = np.digitize(s.launch_speed, np.arange(40, 125, 3)); s['cl'] = np.digitize(s.launch_angle, np.arange(-60, 80, 4))
    s['air'] = (s.launch_angle >= 10).astype(int)
    s['gd'] = pd.to_datetime(s.game_date).dt.strftime('%Y-%m-%d'); s['year'] = y
    s['batter'] = s.batter.astype('int64'); s['game_pk'] = s.game_pk.astype('int64')
    return s[['gd', 'year', 'game_pk', 'batter', 'x1', 'x2', 'cd', 'ce', 'cl', 'air']]


b = pd.concat([balls(y) for y in YW], ignore_index=True)
tr = b[b.year < Y].copy()
for c in ('x1', 'x2'):                              # EV/LA grid, then + spray direction (prior seasons only)
    gA = tr.groupby(['ce', 'cl'])[c].agg(['mean', 'size']); m = tr.set_index(['ce', 'cl']).index
    n = np.nan_to_num(m.map(gA['size']).astype(float)); w = n / (n + 5)
    tr[c + 'A'] = w * np.nan_to_num(m.map(gA['mean']).astype(float)) + (1 - w) * tr[c].mean()
    gB = tr.groupby(['ce', 'cl', 'cd'])[c].agg(['mean', 'size']); m = tr.set_index(['ce', 'cl', 'cd']).index
    n = np.nan_to_num(m.map(gB['size']).astype(float)); w = n / (n + 20)
    tr[c + 'B'] = w * np.nan_to_num(m.map(gB['mean']).astype(float)) + (1 - w) * tr[c + 'A']
ss = pd.read_parquet(LB); ssm = ss.set_index(['player_id', 'season']).sprint_speed
tr['spd'] = [ssm.get((p, y), np.nan) for p, y in zip(tr.batter, tr.year)]
t = tr.dropna(subset=['spd']); SL = {}
for air in (0, 1):
    u = t[t.air == air]; x = u.spd - LGS
    for c in ('x1', 'x2'): SL[(air, c)] = (x * (u[c] - u[c + 'B'])).sum() / (x * x).sum()
print('speed slopes per ft/s  grounders: 1B %+.4f 2B+ %+.4f | air: 1B %+.4f 2B+ %+.4f   [12-06 build: +.0090 +.0026 | -.0047 +.0040]'
      % (SL[(0, 'x1')], SL[(0, 'x2')], SL[(1, 'x1')], SL[(1, 'x2')]))

# hitter grounder/air mix as of each game day
Z = pd.read_parquet('frame_true.parquet'); Z['game_pk'] = Z.game_pk.astype('int64'); Z['batter'] = Z.batter.astype('int64')
b['w'] = b.year.map(YW); b['wa'] = b.w * b.air
prior = b[b.year < Y].groupby('batter')[['w', 'wa']].sum()
cur = b[b.year == Y].groupby(['batter', 'gd'])[['w', 'wa']].sum().groupby(level=0).cumsum().reset_index()
cur['gdt'] = pd.to_datetime(cur.gd) + pd.Timedelta(days=1)      # usable from the next day on
f = Z[['batter', 'gd']].drop_duplicates().assign(gdt=lambda d: pd.to_datetime(d.gd))
m = pd.merge_asof(f.sort_values('gdt'), cur[['batter', 'gdt', 'w', 'wa']].sort_values('gdt'), on='gdt', by='batter', direction='backward').fillna({'w': 0, 'wa': 0})
m['w'] += m.batter.map(prior.w).fillna(0).values; m['wa'] += m.batter.map(prior.wa).fillna(0).values
lga = tr.air.mean(); m['airsh'] = (m.wa + 50 * lga) / (m.w + 50)
for c in ['spd', 'd1_spd', 'd2_spd', 'airsh', 'Mspd']:
    if c in Z: Z = Z.drop(columns=c)
Z = Z.merge(m[['batter', 'gd', 'airsh']], on=['batter', 'gd'], how='left')
Z['spd'] = Z.batter.map(ss[ss.season == Y - 1].set_index('player_id').sprint_speed)
x = (Z.spd - LGS).fillna(0); a = Z.airsh.fillna(lga)
Z['d1_spd'] = x * ((1 - a) * SL[(0, 'x1')] + a * SL[(1, 'x1')]); Z['d2_spd'] = x * ((1 - a) * SL[(0, 'x2')] + a * SL[(1, 'x2')])

M = pd.read_parquet('mbase_raw_2026_wk.parquet')[['game_pk', 'batter', 'm_b', 'm_e', 'm_bip', 'm_xpa']].astype({'game_pk': 'int64', 'batter': 'int64'})
Z = Z.drop(columns=[c for c in ['m_b', 'm_e', 'm_bip'] if c in Z]).merge(M.rename(columns={'m_xpa': 'm_xpa_s'}), on=['game_pk', 'batter'], how='left')
def P(bb, e, n):
    q = 1 - bb - e; g = lambda k: 1 - q ** k - k * bb * q ** (k - 1); lo = np.floor(n); fr = n - lo
    return (1 - fr) * g(lo) + fr * g(lo + 1)
sh = P(Z.m_b + Z.m_bip * Z.d1_spd, Z.m_e + Z.m_bip * Z.d2_spd, Z.m_xpa_s) - P(Z.m_b, Z.m_e, Z.m_xpa_s)
Mwk = Z.Mwk.fillna(Z.Mwk.median())
Z['Mspd'] = np.clip(Mwk + sh.fillna(0), 1e-4, 1 - 1e-4)
Z = Z.drop(columns=['m_b', 'm_e', 'm_bip', 'm_xpa_s'])
print('frame rows %d | sprint speed known %.1f%% | shift sd %.2fpp, p5 %+.2f p95 %+.2f'
      % (len(Z), 100 * Z.spd.notna().mean(), 100 * (Z.Mspd - Mwk).std(), 100 * (Z.Mspd - Mwk).quantile(.05), 100 * (Z.Mspd - Mwk).quantile(.95)))
Z.to_parquet('frame_true.parquet')
