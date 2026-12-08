import pandas as pd, numpy as np, sys, warnings; warnings.filterwarnings('ignore')
from lib import *
names = pd.read_parquet(f'{CACHE}/batter_names.parquet').set_index('batter').name
want = {k: v for k, v in names.items() if any(s in str(v) for s in ['Crews', 'House, Brady'])}
print(want)
pa = load(); pit = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['batter', 'pitcher', 'year', 'stand', 'pg', 'swing', 'whiff', 'inzone', 'cell'])
pit['brk'] = pit.pg.isin(BRK)
# whiff per swing on breaking minus other, and chase rate on breaking out of zone minus other; shrunk; all 2022-26
sw = pit[pit.swing == 1]
g = sw.groupby(['batter', 'brk']).whiff.agg(['sum', 'size']).unstack(); g.columns = ['wo', 'wb', 'no', 'nb']; g = g.dropna()
g['wo'] = g.wo / g.no; g['wb'] = g.wb / g.nb
lg_d = (g.wb - g.wo).mean()
g['whiff_gap'] = g.wb - g.wo; g['k'] = g.nb / (g.nb + 150); g['whiff_gap_shr'] = lg_d + (g.whiff_gap - lg_d) * g.k
oz = pit[(pit.inzone == 0) & pit.pg.notna()]
c = oz.groupby(['batter', 'brk']).swing.agg(['mean', 'size']).unstack(); c.columns = ['co', 'cb', 'nco', 'ncb']
g = g.join(c)
pa_ = pa.copy(); odd = pa_.game_pk % 2 == 1
t2, _, _ = tau2(effects(pa_[odd], 'pcls'), effects(pa_[~odd], 'pcls'), 'pcls')
E = shrink(effects(pa_, 'pcls'), t2); E = E[E.pcls == 'brk'].set_index('batter')
g = g.join(E[['n', 'e', 'post']].rename(columns={'n': 'brk_pa', 'e': 'brk_xtb_raw', 'post': 'brk_xtb_shr'}))
reg = pa[pa.year == 2026].batter.value_counts(); R = g[g.index.isin(reg[reg >= 250].index)]
R['whiff_pct'] = R.whiff_gap_shr.rank(pct=True); R['xtb_pct'] = (-R.brk_xtb_shr).rank(pct=True)
print('league regulars: median breaking whiff/swing', round(R.wb.median(), 3), 'other', round(R.wo.median(), 3), 'chase brk', round(R.cb.median(), 3))
for b, n in want.items():
    if b not in g.index: continue
    r = g.loc[b]; rr = R.loc[b] if b in R.index else None
    print(f'\n{n}: PAs', pa[pa.batter == b].groupby('year').size().to_dict())
    print(f'  whiff per swing: breaking {r.wb:.3f} ({int(r.nb)} swings) vs other {r.wo:.3f} | gap {r.whiff_gap:+.3f} shrunk {r.whiff_gap_shr:+.3f} | chase on breaking {r.cb:.3f} vs other {r.co:.3f}')
    print(f'  xTB on PAs ending on breaking vs his norm: raw {r.brk_xtb_raw:+.3f} on {r.brk_pa:.0f} PAs, shrunk {r.brk_xtb_shr:+.3f}')
    if rr is not None: print(f'  percentile among 2026 regulars (1.0 = worst vs spin): whiff gap {rr.whiff_pct:.2f}, damage {rr.xtb_pct:.2f}')
    # 2026 games vs spin-heavy starters: their prior-season breaking usage vs his side
    p = pa[(pa.batter == b) & (pa.year == 2026) & (pa.vs_st == 1)]
    sd = p.stand.mode().iloc[0]
    u = pit[(pit.year == 2026) & (pit.stand == sd) & pit.pg.notna()].groupby('pitcher').agg(brk=('brk', 'mean'), n=('brk', 'size'))
    u = u[u.n >= 300]
    p = p.join(u.brk, on='pitcher')
    p['spin_t'] = pd.cut(p.brk, [0, 0.25, 0.4, 1], labels=['<25% breaking', '25-40%', '40%+'])
    print('  2026 vs starters by their breaking-ball share to his side:')
    print(p.groupby('spin_t').agg(PA=('xtb', 'size'), xTB=('xtb', 'mean'), TB=('tb', 'mean'), K=('k', 'mean')).round(3).to_string())
    pn = pa.drop_duplicates('pitcher').set_index('pitcher').player_name
    sp = p[p.brk >= 0.4].groupby('pitcher').agg(PA=('xtb', 'size'), TB=('tb', 'sum'), K=('k', 'sum'), brk=('brk', 'first'))
    sp['name'] = sp.index.map(pn); print(sp.sort_values('PA', ascending=False).head(6).to_string())
