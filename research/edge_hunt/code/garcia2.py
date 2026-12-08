import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *
B = 671277; pa = load(); pa['pgcell'] = np.where(pa.pcls.notna() & pa.cell.notna(), pa.pcls + ':' + pa.cell, None)
F = 'pgcell'; odd = pa.game_pk % 2 == 1
t2, _, _ = tau2(effects(pa[odd], F), effects(pa[~odd], F), F)
E = shrink(effects(pa, F), t2); e = E[E.batter == B].sort_values('post', ascending=False)
print('shrunk cell effects (vs his own norm):'); print(e[['pgcell', 'n', 'e', 'post']].round(3).head(8).to_string()); print(e[['pgcell','n','e','post']].round(3).tail(4).to_string())
# spray of his damage on up pitches
g = pa[pa.batter == B].copy()
ang = np.degrees(np.arctan2(g.hc_x - 125.42, 198.27 - g.hc_y)); g['pull'] = ang   # LHB: + = pull (RF)
g['dir'] = pd.cut(g.pull, [-90, -15, 15, 90], labels=['oppo(LF)', 'center', 'pull(RF)']).astype(str)
g['zone'] = g.cell.str[:2]
bip = g[(g.k == 0) & (g.bb == 0) & g.hc_x.notna()]
print('\nwhere his balls go by pitch height (share of BIP, 2+ base rate):')
print(bip.groupby(['zone', 'dir']).agg(n=('tb', 'size'), xbh=('tb', lambda s: (s >= 2).mean()), xtb=('xtb', 'mean')).round(3).to_string())
xb = bip[bip.tb >= 2]; print('\nhis extra-base hits by direction:', xb.dir.value_counts(normalize=True).round(2).to_dict(), 'n', len(xb))
lg = pa[(pa.stand == 'L') & (pa.tb >= 2) & pa.hc_x.notna()]; la = np.degrees(np.arctan2(lg.hc_x - 125.42, 198.27 - lg.hc_y))
print('league LHB XBH direction:', pd.cut(la, [-90, -15, 15, 90], labels=['oppo(LF)', 'center', 'pull(RF)']).value_counts(normalize=True).round(2).to_dict())
# pitchers he mashed (>=12 PAs), with up-share vs LHB
prof = pd.read_parquet('/root/eh/prof_vsL.parquet').groupby('pitcher').agg(up=('up_share', 'mean'), down=('down_share', 'mean'), fbv=('fbv', 'mean'), brk=('brk_share','mean'), n=('n','sum'))
bvp = g.groupby('pitcher').agg(name=('player_name', 'first'), hand=('p_throws', 'first'), pas=('tb', 'size'), tb=('tb', 'sum'), xtb=('xtb', 'mean'), xbh=('xbh','sum'))
bvp = bvp[bvp.pas >= 12].join(prof[['up', 'down', 'fbv']], how='left')
print('\nleague median up-share vs LHB', round(prof[prof.n>=1000].up.median(), 3), 'down-share', round(prof[prof.n>=1000].down.median(), 3))
print('pitchers he mashed most (12+ PA):'); print(bvp.sort_values('xtb', ascending=False).head(10).round(3).to_string())
print('pitchers who shut him down:'); print(bvp.sort_values('xtb').head(6).round(3).to_string())
print('corr across pitchers (12+ PA) of his xTB with pitcher up-share:', round(bvp.xtb.corr(bvp.up), 2), 'n', bvp.up.notna().sum())
