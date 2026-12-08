import sys, json; sys.path.insert(0,'/mnt/project-files/edge_hunt/code')
import pandas as pd, numpy as np
from lib import *
D=pd.Timestamp('2025-05-31')
pa=load(); names=pd.read_parquet(f'{CACHE}/batter_names.parquet').set_index('batter').name
pit=pd.read_parquet(f'{CACHE}/pitches.parquet',columns=['pitcher','year','game_date','stand','pg','cell','batter'])
pit['pcls']=np.select([pit.pg.isin(HARD),pit.pg.isin(BRK),pit.pg.isin(OFF)],['hard','brk','off'],None)
pit['pgcell']=np.where(pit.pcls.notna()&pit.cell.notna(),pit.pcls+':'+pit.cell,None)
pa['pgcell']=np.where(pa.pcls.notna()&pa.cell.notna(),pa.pcls+':'+pa.cell,None)
pred=pd.read_csv('/tmp/w/pred.csv.gz'); pred=pred[pred.game_date=='2025-05-31']
picks=[('James Wood',695578,694297,'AZ'),('Jarren Duran',680776,680885,'ATL'),('Kerry Carpenter',681481,608379,'KC'),
       ('Aaron Judge',592450,689017,'LAD'),('Shohei Ohtani',660271,701542,'LAD')]
pre=pa[pa.game_date<D]; ytd=pre[pre.year==2025]
pname=pa.drop_duplicates('pitcher').set_index('pitcher').player_name
# shrunk effects, train 2022-2024 + 2025 pre-date (all strictly before the game)
def post(f):
    tr=pre; odd=tr.game_pk%2==1
    t2,r,_=tau2(effects(tr[odd],f),effects(tr[~odd],f),f)
    return shrink(effects(tr,f),t2), t2
P,t2=post('pgcell'); Pc,t2c=post('cell')
u=pit[(pit.game_date<D)&(pit.year>=2024)&pit.pgcell.notna()]
def usage(p,stand,f='pgcell'):
    a=u[(u.pitcher==p)&(u.stand==stand)][f].value_counts(normalize=True)
    lg=u[u.stand==stand][f].value_counts(normalize=True)
    return a, lg, int(((u.pitcher==p)&(u.stand==stand)).sum())
lgx=ytd.xtb.mean()
out=[]
for nm,b,p,park in picks:
    r=pred[pred.batter_name==nm].iloc[0]
    st=pa[(pa.batter==b)&(pa.game_date==D)]; stand=st.stand.iloc[0]; thr=st[st.pitcher==p].p_throws.iloc[0]
    a,lg,npit=usage(p,stand); m=pd.concat([a.rename('u'),lg.rename('ul')],axis=1).fillna(0); m['lift']=m.u-m.ul
    e=P[P.batter==b].set_index('pgcell'); m=m.join(e[['post','n']]).fillna({'post':0,'n':0}); m['c']=m.lift*m.post
    s=m.c.sum(); pp=s*2.6*33
    top=m.reindex(m.c.abs().sort_values(ascending=False).index).head(3)
    # heat maps (batter-relative): hitter location effect, pitcher location share vs league
    hc=Pc[Pc.batter==b].set_index('cell')
    raw=pre[(pre.batter==b)&(pre.p_throws==thr)].groupby('cell').xtb.agg(['mean','size'])
    pu,plg,_=usage(p,stand,'cell')
    grid={c:dict(h_post=float(hc.post.get(c,0)),h_raw=float(raw['mean'].get(c,np.nan)),h_n=int(raw['size'].get(c,0)),
                 p_share=float(pu.get(c,0)),lg_share=float(plg.get(c,0))) for c in [f'{v}-{h}' for v in['hi','md','lo'] for h in['in','md','aw']]}
    # BvP history
    h=pre[(pre.batter==b)&(pre.pitcher==p)].sort_values(['game_date','at_bat_number'])
    ab=h[(h.bb==0)]
    bvp=dict(pa=len(h),hits=int((h.tb>0).sum()),tb=int(h.tb.sum()),hr=int((h.tb==4).sum()),k=int(h.k.sum()),bb=int(h.bb.sum()),
             xslg=float(ab.xtb.mean()) if len(ab) else None,
             games=[dict(date=str(g.date()),pa=len(x),tb=int(x.tb.sum()),hits=int((x.tb>0).sum()),k=int(x.k.sum())) for g,x in h.groupby('game_date')])
    # form & platoon
    by=ytd[ytd.batter==b]; gm=by.groupby('game_pk').agg(d=('game_date','first'),tb=('tb','sum')).sort_values('d')
    pl=pre[(pre.batter==b)&(pre.year>=2024)].groupby('p_throws').xtb.agg(['mean','size'])
    sp=ytd[(ytd.pitcher==p)&(ytd.vs_st==1)]; sps=sp[sp.stand==stand]
    # bullpen: opponent relievers last 30 days
    opp=pa[(pa.game_date==D)&(pa.pitcher==p)].home_team.iloc[0]
    oppteam=[t for t in pa[(pa.game_date==D)&(pa.pitcher==p)][['home_team','bat_team']].iloc[0] ]
    batteam=st.bat_team.iloc[0]; pitteam=[t for t in pa[pa.game_pk==st.game_pk.iloc[0]].bat_team.unique() if t!=batteam][0]
    rp=pre[(pre.game_date>=D-pd.Timedelta(days=30))&(pre.vs_st==0)&(pre.bat_team!=pitteam)]
    rp=rp[rp.game_pk.isin(pre[pre.bat_team==pitteam].game_pk.unique())]
    rp=rp[rp.bat_team!=pitteam]
    lgrp=pre[(pre.game_date>=D-pd.Timedelta(days=30))&(pre.vs_st==0)].xtb.mean()
    res=pa[(pa.batter==b)&(pa.game_date==D)]
    out.append(dict(name=nm,team=batteam,opp=pitteam,park=park,stand=stand,slot=int(r.lineup_slot),
        p_logit=float(r.p_logit),p_mbase=float(r.p_mbase),p_best=float(r.p_best_hitter),p_base=float(r.p_base_rate),
        starter=pname[p].split(', ')[1]+' '+pname[p].split(', ')[0],throws=thr,
        score=float(s),score_pp=float(pp),npit=npit,
        drivers=[dict(cell=i,u=float(x.u),ul=float(x.ul),post=float(x.post),n=int(x.n),pp=float(x.c*2.6*33)) for i,x in top.iterrows()],
        grid=grid,bvp=bvp,
        form=dict(pa=len(by),xtb=float(by.xtb.mean()),tb=float(by.tb.mean()),g=len(gm),r2=float((gm.tb>=2).mean()),
                  last15=[int(t) for t in gm.tb.tail(15)],lg=float(lgx)),
        platoon={k:dict(xtb=float(v['mean']),n=int(v['size'])) for k,v in pl.iterrows()},
        sp=dict(pa=len(sp),xtb=float(sp.xtb.mean()),k=float(sp.k.mean()),xtb_side=float(sps.xtb.mean()),pa_side=len(sps)),
        pen=dict(pa=len(rp),xtb=float(rp.xtb.mean()),lg=float(lgrp)),
        result=dict(tb=int(res.tb.sum()),pa=len(res),line=[int(t) for t in res.sort_values('at_bat_number').tb])))
    print(nm, 'score', round(s,4), round(pp,2),'pp', bvp['pa'],'BvP PA', npit)
json.dump(dict(date='2025-05-31',tau_pgcell=float(np.sqrt(max(t2,0))),picks=out),open('/tmp/w/mock.json','w'),indent=1,default=float)
