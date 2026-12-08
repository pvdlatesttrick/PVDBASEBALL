import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *
pa=load(); B=670623
pa['ang']=np.degrees(np.arctan2(pa.hc_x-125.42, 198.27-pa.hc_y))
pa['pull']=np.where(pa.stand=='R',-pa.ang,pa.ang)   # + = pull side
bip=pa[(pa.k==0)&(pa.bb==0)&pa.launch_speed.notna()].copy()
bip['dir']=pd.cut(bip.pull,[-90,-15,15,90],labels=['oppo','center','pull']).astype(str)
bip['air']=np.where(bip.launch_angle>=10,'air','gnd')
bip['res']=bip.tb-bip.xtb   # actual bases minus Statcast expected (EV/LA only)
bip['x2']=(bip.tb>=2).astype(int)
# 1) persistence of beating xSLG on contact, all hitters, year to year
h=bip.groupby(['batter','year']).agg(n=('res','size'),res=('res','mean')).reset_index()
h=h[h.n>=250]; w=h.pivot(index='batter',columns='year',values='res')
print('year-to-year corr of (SLG-xSLG on contact):', {y:round(w[y].corr(w[y+1]),2) for y in range(2022,2026)})
print('Paredes by year (SLG-xSLG per BIP, rank among 250+ BIP hitters):')
for y in range(2022,2027):
    hy=h[h.year==y].sort_values('res',ascending=False).reset_index(drop=True)
    r=hy.index[hy.batter==B]
    if len(r): print(' ',y, round(hy.res[r[0]],3), f'rank {r[0]+1}/{len(hy)}', 'n',hy.n[r[0]])
# 2) where does his gap come from: direction x air
p=bip[bip.batter==B]
lg=bip.groupby(['stand','dir','air']).agg(lg_res=('res','mean'),lg_share=('res','size'))
lg['lg_share']=lg.lg_share/lg.groupby('stand').lg_share.transform('sum')
t=p.groupby(['stand','dir','air']).agg(n=('res','size'),xtb=('xtb','mean'),tb=('tb','mean'),res=('res','mean'),ev=('launch_speed','mean'),la=('launch_angle','mean'))
t['share']=t.n/t.n.sum(); t=t.join(lg); t['contrib']=t.share*t.res
print(t.round(3).to_string()); print('total gap per BIP', round(p.res.mean(),3))
# 3) his pulled flies: distance vs league at same EV/LA, and where (park)
pf=p[(p.dir=='pull')&(p.air=='air')]
print('pulled air BIP by park (home_team):'); print(pf.groupby('home_team').agg(n=('res','size'),res=('res','mean'),hr=('tb',lambda s:(s==4).mean())).sort_values('n',ascending=False).head(8).round(3))
print('Paredes overall: pull% of air balls', round((p[p.air=='air'].dir=='pull').mean(),3), 'league', round((bip[bip.air=='air'].dir=='pull').mean(),3))
print('avg EV', round(p.launch_speed.mean(),1), 'league', round(bip.launch_speed.mean(),1), '| air LA', round(p[p.air=='air'].launch_angle.mean(),1), round(bip[bip.air=='air'].launch_angle.mean(),1))
