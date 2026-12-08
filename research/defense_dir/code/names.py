import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
OUT = '/mnt/project-files/defense_dir'
N = pd.read_parquet('/mnt/project-files/edge_hunt/cache/batter_names.parquet').set_index('batter').name
flip = lambda s: ' '.join(s.split(', ')[::-1]) if isinstance(s, str) and ', ' in s else str(s)
nm = lambda i: flip(N.get(i, i))
G = pd.read_parquet('/tmp/G2.parquet'); G['ishome'] = G.bat_team == G.home
G['fe2'] = G.fe + G.ishome.astype(str); G['resfe2'] = G.res - G.groupby('fe2').res.transform('mean')
G['tagP'] = (G.dq == 9) & (G.pfq == 9)
G['tagD'] = (G.dq == 9) & (G.exc_x2 >= G.groupby('yr').exc_x2.transform(lambda s: s.quantile(.9)))
for t in ['tagP', 'tagD']:
    d = G[G.dq == 9]
    h = d.groupby(['batter', t]).agg(n=('res', 'size'), r=('resfe2', 'mean'), hit=('hit', 'mean'), mb=('Mbase', 'mean')).unstack()
    h = h[(h[('n', True)] >= 20)]
    h.columns = [f'{a}_{int(b)}' for a, b in h.columns]
    h['gap'] = h.r_1 - h.r_0
    h['seasons'] = d[d[t]].groupby('batter').yr.apply(lambda s: ','.join(str(x) for x in sorted(s.unique())))
    h['parks'] = d[d[t]].groupby('batter').park_era.apply(lambda s: ', '.join(f'{k} {v}' for k, v in s.value_counts().head(3).items()))
    h['name'] = h.index.map(nm)
    print(f'\n== {t}: per hitter (tagged games vs his other games, park x side x season x home adjusted) ==')
    for b, r in h.sort_values('gap', ascending=False).iterrows():
        print(f"  {r['name']:22s} tagged {int(r.n_1):3d} g: TB2+ {100*r.hit_1:.0f}% (model {100*r.mb_1:.0f}%), adj gap {100*r.gap:+.1f}pp | other {int(r.n_0)} g | {r.parks} | {r.seasons}")
# current fielder ratings: worst and best CF/RF/LF/3B by 2+ bases allowed per 100 balls in zone
R2 = pd.read_parquet(f'{OUT}/ratings_x2_thru2026.parquet'); RH = pd.read_parquet(f'{OUT}/ratings_xh_thru2026.parquet')
R = R2.join(RH, rsuffix='_h').reset_index()
SD = pd.read_parquet(f'{OUT}/starting_defense.parquet'); s26 = SD[SD.year == 2026]
POS = {'1B': 'fielder_3', '2B': 'fielder_4', '3B': 'fielder_5', 'SS': 'fielder_6', 'LF': 'fielder_7', 'CF': 'fielder_8', 'RF': 'fielder_9'}
for z in ['CF', 'RF', 'LF']:
    st = s26.groupby(POS[z]).agg(g=('game_pk', 'size'), team=('def_team', lambda s: s.mode().iloc[0]))
    d = R[(R.zone == z) & R.fid.isin(st[st.g >= 40].index)].copy(); d['name'] = d.fid.map(nm); d = d.join(st, on='fid')
    d = d.sort_values('rt')
    f = lambda r: f"{r['name']} ({r.team}, {int(r['size'])} balls) {100*r.rt:+.1f} xbh {100*r.rt_h:+.1f} hits"
    print(f'\n{z} 2026 regulars (40+ starts) per 100 balls in his zone, + = gives up more. Weakest:', '; '.join(f(r) for _, r in d.tail(6)[::-1].iterrows()))
    print(f'   Best:', '; '.join(f(r) for _, r in d.head(4).iterrows()))
