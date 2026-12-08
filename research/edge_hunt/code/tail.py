import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as M
from lib import *
# rebuild 2026 test frame with pgcell scores, then look at the tail per hitter-game
f='pgcell'; pa=M.pa
tr=pa[pa.year<2026]; odd=tr.game_pk%2==1
t2,_,_=tau2(effects(tr[odd],f),effects(tr[~odd],f),f)
P=shrink(effects(tr,f),t2)[['batter',f,'post']]
U=M.usage(2025,f)
te=pa[(pa.year==2026)&(pa.vs_st==1)].copy()
sc=te[['batter','pitcher','stand']].drop_duplicates().merge(U,on=['pitcher','stand']).merge(P,on=['batter',f])
sc['c']=sc.lift*sc.post
S=sc.groupby(['batter','pitcher','stand']).c.sum().rename('s').reset_index()
te=te.merge(S,on=['batter','pitcher','stand'])
te['y']=te.xtb-te.groupby('batter').xtb.transform('mean')
g=te.groupby(['game_pk','batter']).agg(s=('s','first'),y=('y','sum'),n=('y','size'),tb=('tb','sum')).reset_index()
g['q']=pd.qcut(g.s.rank(method='first'),[0,.02,.05,.1,.5,.9,.95,.98,1],labels=['bot2','2-5','5-10','10-50','50-90','90-95','95-98','top2'])
print(g.groupby('q').agg(games=('y','size'),s=('s','mean'),xtb_vs_own_mean_per_game=('y','mean'),pas=('n','mean')).round(4))
