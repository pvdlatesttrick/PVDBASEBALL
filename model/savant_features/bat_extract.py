"""Swing-level bat tracking from raw Statcast: per batter-date sums (swings, squared-up, blasts, bat speed)."""
import pandas as pd, numpy as np
U='/mnt/user-data/uploads/baseball-model/'
P={2023:U+'statcast_data_2022_2023/statcast_2023.parquet',2024:U+'statcast_data/statcast_2024.parquet',
   2025:U+'statcast_data/statcast_2025.parquet',2026:U+'statcast_data/statcast_2026.parquet'}
out=[]
for y,p in P.items():
    s=pd.read_parquet(p,columns=['game_date','game_pk','batter','bat_speed','swing_length','launch_speed','release_speed','description','game_type'])
    s=s[(s.game_type=='R')&s.bat_speed.notna()&s.swing_length.notna()&~s.description.astype(str).str.contains('bunt')]
    s=s[s.bat_speed>=50]   # drop checked/half swings (Savant uses competitive swings)
    mx=1.23*s.bat_speed+0.23*0.92*s.release_speed
    ratio=(s.launch_speed/mx).fillna(0)
    s['sq']=(ratio>=0.8).astype(float)
    s['blast']=((ratio*100+s.bat_speed>=164)&(ratio>=0.8)).astype(float)
    s['gd']=pd.to_datetime(s.game_date).dt.strftime('%Y-%m-%d')
    g=s.groupby(['batter','gd']).agg(nsw=('sq','size'),nsq=('sq','sum'),nbl=('blast','sum'),sbs=('bat_speed','sum')).reset_index()
    g['year']=y; out.append(g)
    print(y,len(s),'swings; sq/sw %.3f blast/sw %.3f bat speed %.1f'%(s.sq.mean(),s.blast.mean(),s.bat_speed.mean()))
pd.concat(out).to_parquet('bat_daily.parquet')
