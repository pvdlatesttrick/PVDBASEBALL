import pandas as pd, numpy as np, json
C='/mnt/project-files/edge_hunt/cache'
pa=pd.read_parquet(f'{C}/pa.parquet',columns=['year','game_date','game_pk','bat_team','pitcher','vs_st','xtb'])
pit=pd.read_parquet(f'{C}/pitches.parquet',columns=['year','game_date','game_pk','pitcher','vs_st'])
pa=pa[pa.year==2025]; pit=pit[(pit.year==2025)&(pit.vs_st==0)]
teams=pa.groupby('game_pk').bat_team.unique()
bt=pa.groupby(['game_pk','pitcher']).bat_team.first()
def other(gp,b): t=[x for x in teams[gp] if x!=b]; return t[0] if t else None
pt=pd.Series({k:other(k[0],v) for k,v in bt.items()},name='team')
pc=pit.groupby(['game_date','game_pk','pitcher']).size().rename('n').reset_index()
pc['team']=[pt.get((g,p)) for g,p in zip(pc.game_pk,pc.pitcher)]
D=pd.Timestamp('2025-05-31')
# daily team relief pitches, 3-day rolling, percentile across team-days
day=pc.groupby(['team','game_date']).n.sum().unstack(0).fillna(0)
day=day.reindex(pd.date_range(day.index.min(),day.index.max())).fillna(0)
r3=day.rolling(3).sum().shift(1)  # prior 3 days as of date
dist=r3.loc['2025-04-10':'2025-09-28'].stack()
names=pd.read_parquet(f'{C}/pa.parquet',columns=['pitcher','player_name']).drop_duplicates('pitcher').set_index('pitcher').player_name
ytd=pa[(pa.game_date<D)&(pa.vs_st==0)]
ytd=ytd.assign(team=[pt.get((g,p)) for g,p in zip(ytd.game_pk,ytd.pitcher)])
out={}
for t in ['LAD','NYY','ATL','AZ','KC']:
    v=r3.loc[D,t]; pctl=(dist<v).mean()
    y=day.loc[D-pd.Timedelta(days=1),t]
    # top arms: 4 most-used relievers with xTB/PA allowed below team pen median (proxy for leverage)
    s=ytd[ytd.team==t].groupby('pitcher').agg(g=('game_pk','nunique'),pa=('xtb','size'),x=('xtb','mean'))
    s=s[s.pa>=40]; s=s[s.x<=s.x.median()].sort_values('g',ascending=False).head(4)
    rec=pc[(pc.team==t)&(pc.game_date>=D-pd.Timedelta(days=3))&(pc.game_date<D)]
    arms=[]
    for p in s.index:
        r=rec[rec.pitcher==p].set_index('game_date').n
        d1=int(r.get(D-pd.Timedelta(days=1),0)); d2=int(r.get(D-pd.Timedelta(days=2),0)); d3=int(r.get(D-pd.Timedelta(days=3),0))
        out_=(d1>0 and d2>0) or d1>=25 or (d1+d2+d3)>=40
        nm=names[p].split(', '); arms.append(dict(name=nm[1][0]+'. '+nm[0],d=[d3,d2,d1],xtb=float(s.x[p]),out=bool(out_)))
    nout=sum(a['out'] for a in arms)
    flag=pctl>=0.8 or nout>=2
    out[t]=dict(p3=int(v),pctl=float(pctl),y=int(y),arms=arms,nout=nout,flag=bool(flag))
    print(t,out[t])
json.dump(out,open('/tmp/w/pen.json','w'))
