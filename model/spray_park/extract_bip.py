"""Step 1: pull every regular-season batted ball out of the pitch-level Statcast parquets.

Usage: python model/spray_park/extract_bip.py <statcast_dir> <out_dir> [years, default 2024 2025 2026]
  Reads <statcast_dir>/statcast_{year}.parquet; <statcast_dir> may be several dirs joined with ':'.
Writes <out_dir>/bip.parquet: one row per ball in play with date, game, batter, stand, park key,
exit velo, launch angle, spray angle and the bases it produced (0/1/2/3/4).

Park key = home team, except where the home team played somewhere else:
  OAK through 2024 = Coliseum; TOR 2022 = TOR22 (outfield rebuilt for 2023); ATH 2025-26 = Sacramento; TB 2025 = Steinbrenner Field (TB25);
  BAL 2025-26 = BAL25 (left-field wall moved in and lowered before 2025, so 2024 Camden is a different park).
  Neutral-site games (Seoul, Mexico City, London, Rickwood, Williamsport, Tokyo, Bristol) get park 'NEUTRAL'
  and are left out of park fitting and scoring (dates from Retrosheet site ids).
Spray angle: degrees from straight-away center, negative = left field, positive = right field (the field's own
direction, not pull-adjusted, because parks are not symmetric).
"""
import sys, numpy as np, pandas as pd

SPECIAL = {  # date -> teams involved (Statcast codes). From Retrosheet park ids that differ from the home park.
    '2022-08-11': {'CIN', 'CHC'}, '2022-08-21': {'BAL', 'BOS'}, '2023-04-29': {'SD', 'SF'}, '2023-04-30': {'SD', 'SF'},
    '2023-06-24': {'STL', 'CHC'}, '2023-06-25': {'STL', 'CHC'}, '2023-08-20': {'WSH', 'PHI'},
    '2024-03-20': {'SD', 'LAD'}, '2024-03-21': {'SD', 'LAD'}, '2024-04-27': {'COL', 'HOU'}, '2024-04-28': {'COL', 'HOU'},
    '2024-06-08': {'NYM', 'PHI'}, '2024-06-09': {'NYM', 'PHI'}, '2024-06-20': {'STL', 'SF'}, '2024-08-18': {'DET', 'NYY'},
    '2025-03-18': {'CHC', 'LAD'}, '2025-03-19': {'CHC', 'LAD'}, '2025-08-02': {'CIN', 'ATL'}, '2025-08-17': {'NYM', 'SEA'},
}
TB = {'single': 1, 'double': 2, 'triple': 3, 'home_run': 4}
COLS = ['game_date', 'game_pk', 'batter', 'stand', 'home_team', 'away_team', 'type', 'events', 'game_type',
        'hc_x', 'hc_y', 'launch_speed', 'launch_angle', 'at_bat_number', 'pitch_number']


def park_key(d):
    yr = d.game_date.str[:4]
    pk = d.home_team.copy()
    pk[(pk == 'TB') & (yr == '2025')] = 'TB25'
    pk[(pk == 'BAL') & (yr >= '2025')] = 'BAL25'   # Camden's left-field wall moved in and lowered for 2025
    pk[pk == 'OAK'] = 'ATH_OAK'           # Coliseum (through 2024)
    pk[(pk == 'TOR') & (yr <= '2022')] = 'TOR22'   # Rogers Centre outfield rebuilt before 2023
    neutral = np.zeros(len(d), bool)
    for day, teams in SPECIAL.items():
        neutral |= (d.game_date == day).values & (d.home_team.isin(teams) | d.away_team.isin(teams)).values
    pk[neutral] = 'NEUTRAL'
    return pk


def find(src, yr):
    import os
    for s in src.split(':'):
        if os.path.exists(f'{s}/statcast_{yr}.parquet'):
            return f'{s}/statcast_{yr}.parquet'
    raise FileNotFoundError(f'statcast_{yr}.parquet not in {src}')


def main(src, out, years=(2024, 2025, 2026)):
    parts = []
    for yr in years:
        d = pd.read_parquet(find(src, yr), columns=COLS)
        d = d[(d.game_type == 'R') & (d.type == 'X')].copy()
        d['game_date'] = d.game_date.astype(str).str[:10]
        d['park'] = park_key(d)
        d['tb'] = d.events.map(TB).fillna(0).astype(int)
        d['spray'] = np.degrees(np.arctan2(d.hc_x - 125.42, 198.27 - d.hc_y))
        parts.append(d[['game_date', 'game_pk', 'at_bat_number', 'batter', 'stand', 'park', 'launch_speed',
                        'launch_angle', 'spray', 'tb', 'events']])
        print(yr, len(d), 'balls in play;', d.park.nunique(), 'parks;', (d.park == 'NEUTRAL').sum(), 'neutral-site', flush=True)
    b = pd.concat(parts, ignore_index=True)
    b = b.sort_values(['game_date', 'game_pk', 'at_bat_number']).reset_index(drop=True)  # raw is newest-first
    b.to_parquet(f'{out}/bip.parquet')
    ok = b.launch_speed.notna() & b.launch_angle.notna() & b.spray.notna()
    print('total', len(b), '| usable (EV, LA, spray all present) %.1f%%' % (100 * ok.mean()))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], [int(y) for y in sys.argv[3:]] or (2024, 2025, 2026))
