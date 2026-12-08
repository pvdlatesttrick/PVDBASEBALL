"""Build PA-level and pitcher-usage tables from Statcast 2024-2026 (regular season only).
Statcast files are stored NEWEST PITCH FIRST, so we sort explicitly before anything order-dependent.
Output -> /mnt/project-files/edge_hunt/cache/{pa,usage,starters}.parquet
"""
import pandas as pd, numpy as np, sys, os
SRCS = sys.argv[1:] or ['/mnt/user-data/uploads/baseball-model/statcast_data', '/mnt/user-data/uploads/baseball-model/statcast_data_2022_2023']
OUT = '/mnt/project-files/edge_hunt/cache'
os.makedirs(OUT, exist_ok=True)
C = ['game_date', 'game_pk', 'game_type', 'at_bat_number', 'pitch_number', 'inning', 'inning_topbot', 'home_team',
     'away_team', 'pitcher', 'batter', 'player_name', 'p_throws', 'stand', 'pitch_type', 'release_speed', 'pfx_x',
     'pfx_z', 'arm_angle', 'plate_x', 'plate_z', 'sz_top', 'sz_bot', 'description', 'events',
     'estimated_slg_using_speedangle', 'launch_speed', 'launch_angle', 'hc_x', 'hc_y', 'delta_run_exp', 'balls', 'strikes', 'release_extension']
GRP = {'FF': 'FF', 'FA': 'FF', 'SI': 'SI', 'FC': 'FC', 'SL': 'SL', 'ST': 'SW', 'SV': 'SW', 'CU': 'CB', 'KC': 'CB',
       'CS': 'CB', 'CH': 'CH', 'FS': 'SPL', 'FO': 'SPL', 'SC': 'CH'}
TB = {'single': 1, 'double': 2, 'triple': 3, 'home_run': 4}
NOPA = {'truncated_pa', 'intent_walk'}
SWING = {'swinging_strike', 'swinging_strike_blocked', 'foul', 'foul_tip', 'hit_into_play', 'foul_bunt',
         'missed_bunt', 'bunt_foul_tip'}
WHIFF = {'swinging_strike', 'swinging_strike_blocked', 'foul_tip', 'missed_bunt'}
pas, use, sts = [], [], []
for y in (2022, 2023, 2024, 2025, 2026):
    fp = [f'{s}/statcast_{y}.parquet' for s in SRCS if os.path.exists(f'{s}/statcast_{y}.parquet')]
    if not fp: print('missing', y); continue
    import pyarrow.parquet as pq
    have = set(pq.read_schema(fp[0]).names)
    d = pd.read_parquet(fp[0], columns=[c for c in C if c in have])
    for c in C:
        if c not in d: d[c] = np.nan
    d = d[d.game_type == 'R'].sort_values(['game_pk', 'at_bat_number', 'pitch_number']).reset_index(drop=True)
    d['year'] = y
    d['game_date'] = pd.to_datetime(d.game_date)
    for c in ['release_speed','pfx_x','pfx_z','arm_angle','plate_x','plate_z','sz_top','sz_bot','estimated_slg_using_speedangle','launch_speed','launch_angle','hc_x','hc_y','delta_run_exp']:
        d[c] = d[c].astype('float64')
    d['pg'] = d.pitch_type.map(GRP)
    relz = (d.plate_z - d.sz_bot) / (d.sz_top - d.sz_bot)
    relx = pd.Series(np.where(d.stand == 'L', -d.plate_x, d.plate_x), index=d.index)
    relz = relz.to_numpy(); relxa = relx.to_numpy()           # + = away from hitter for both sides
    d['vz'] = np.select([relz < 1 / 3, relz > 2 / 3], ['lo', 'hi'], 'md')
    d['hz'] = np.select([relxa < -0.28, relxa > 0.28], ['in', 'aw'], 'md')
    bad = np.isnan(relz) | np.isnan(relxa)
    d.loc[bad, 'vz'] = None; d.loc[bad, 'hz'] = None
    d['cell'] = d.vz + '-' + d.hz
    d['relx'] = relxa; d['relz'] = relz
    d['inzone'] = ((relz >= 0) & (relz <= 1) & (np.abs(relxa) <= 0.83)).astype(float)
    d['swing'] = d.description.isin(SWING).astype(int)
    d['whiff'] = d.description.isin(WHIFF).astype(int)
    # true starter: first pitcher of each half (sorted chronologically)
    f = d.groupby(['game_pk', 'inning_topbot']).pitcher.first().rename('st').reset_index()
    sts.append(f.assign(year=y))
    d = d.merge(f, on=['game_pk', 'inning_topbot'])
    d['vs_st'] = (d.pitcher == d.st).astype(int)
    # pitcher usage profile per stand (all pitches) - for matchup scoring
    u = d[d.pg.notna()]
    use.append(u[['year', 'game_date', 'game_pk', 'pitcher', 'stand', 'p_throws', 'pg', 'cell', 'release_speed',
                  'pfx_z', 'arm_angle', 'vs_st', 'batter', 'swing', 'whiff', 'inzone', 'delta_run_exp', 'balls', 'strikes', 'release_extension', 'pfx_x', 'relx', 'relz']])
    p = d[d.events.notna() & ~d.events.isin(NOPA)].copy()
    p['tb'] = p.events.map(TB).fillna(0)
    bip = p.description == 'hit_into_play'
    p['xtb'] = np.where(bip, p.estimated_slg_using_speedangle.astype(float), p.tb)
    p['xtb'] = p.xtb.fillna(p.tb)
    p['k'] = p.events.str.startswith('strikeout').astype(int)
    p['bb'] = p.events.isin({'walk', 'hit_by_pitch'}).astype(int)
    p['xbh'] = (p.tb >= 2).astype(int)
    p['bat_team'] = np.where(p.inning_topbot == 'Top', p.away_team, p.home_team)
    pas.append(p[['year', 'game_date', 'game_pk', 'home_team', 'bat_team', 'batter', 'player_name', 'pitcher', 'st',
                  'vs_st', 'stand', 'p_throws', 'pg', 'cell', 'release_speed', 'pfx_z', 'arm_angle', 'tb', 'xtb',
                  'k', 'bb', 'xbh', 'launch_speed', 'launch_angle', 'hc_x', 'hc_y', 'at_bat_number', 'balls', 'strikes', 'release_extension', 'pfx_x', 'inning', 'relx', 'relz']])
    print(y, len(d), len(p), flush=True)
pd.concat(pas, ignore_index=True).to_parquet(f'{OUT}/pa.parquet')
pd.concat(use, ignore_index=True).to_parquet(f'{OUT}/pitches.parquet')
pd.concat(sts, ignore_index=True).to_parquet(f'{OUT}/starters.parquet')
print('done')
