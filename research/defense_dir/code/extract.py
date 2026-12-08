"""Extract BIP with fielders on the field (for fielder ratings) and each team's STARTING defense per game
(first pitch of each half: lineup known pre-game). Regular season only."""
import pandas as pd, numpy as np
U = '/mnt/user-data/uploads/baseball-model/'
P = {2022: 'statcast_data_2022_2023/statcast_2022', 2023: 'statcast_data_2022_2023/statcast_2023',
     2024: 'statcast_data/statcast_2024', 2025: 'statcast_data/statcast_2025', 2026: 'statcast_data/statcast_2026'}
F = [f'fielder_{i}' for i in range(3, 10)]
C = ['game_pk', 'game_date', 'game_type', 'inning_topbot', 'home_team', 'away_team', 'at_bat_number', 'pitch_number', 'batter',
     'stand', 'events', 'bb_type', 'launch_speed', 'launch_angle', 'hc_x', 'hc_y', 'estimated_slg_using_speedangle'] + F
B, S = [], []
for y, p in P.items():
    d = pd.read_parquet(U + p + '.parquet', columns=C)
    d = d[d.game_type == 'R']
    d['def_team'] = np.where(d.inning_topbot == 'Top', d.home_team, d.away_team)
    st = d.sort_values(['game_pk', 'inning_topbot', 'at_bat_number', 'pitch_number']).groupby(['game_pk', 'def_team'])[F].first().reset_index()
    st['year'] = y; S.append(st)
    b = d[d.events.notna() & d.launch_speed.notna() & d.launch_angle.notna() & d.hc_x.notna() & d.bb_type.notna()].copy()
    tbm = {'single': 1, 'double': 2, 'triple': 3, 'home_run': 4}
    b['tb'] = b.events.map(tbm).fillna(0)
    b = b[~b.events.isin(['sac_bunt', 'catcher_interf'])]
    b['game_date'] = pd.to_datetime(b.game_date); b['year'] = y; B.append(b.drop(columns=['game_type', 'pitch_number']))
    print(y, len(b), len(st))
pd.concat(B).to_parquet('/tmp/dd_bip.parquet'); pd.concat(S).to_parquet('/mnt/project-files/defense_dir/starting_defense.parquet')
