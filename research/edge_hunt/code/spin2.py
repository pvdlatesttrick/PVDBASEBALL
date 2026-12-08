import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *; from gatelib import load_base
T = pd.read_parquet('/root/eh/spin_T.parquet')
names = pd.read_parquet(f'{CACHE}/batter_names.parquet').set_index('batter').name
pa = load(); pn = pa.drop_duplicates('pitcher').set_index('pitcher').player_name
flip = lambda s: ' '.join(s.split(', ')[::-1]) if isinstance(s, str) and ', ' in s else s
# game-level check vs Mbase (2023, 2025): does W x Q explain the over-1.5 residual?
for ty in (2023, 2025):
    M = load_base(ty); t = T[T.ty == ty]
    key = pa[pa.year == ty][['game_pk', 'batter', 'st']].drop_duplicates(['game_pk', 'batter'])
    key = key.merge(t, left_on=['batter', 'st'], right_on=['batter', 'pitcher'])
    M = M.merge(key[['game_pk', 'batter', 'W', 'Q', 's']], on=['game_pk', 'batter'])
    M['r'] = M.hit - M.Mbase; M['WQ'] = M.W * M.Q
    X = np.c_[np.ones(len(M)), M.s, M.WQ, M.Q, M.W]; b = np.linalg.lstsq(X, M.r, rcond=None)[0]
    rng = np.random.default_rng(1); days = M.gd.unique(); ix = M.groupby('gd').indices
    bs = [np.linalg.lstsq(X[np.concatenate([ix[d] for d in rng.choice(days, len(days))])], M.r.values[np.concatenate([ix[d] for d in rng.choice(days, len(days))])] if False else None, rcond=None) for _ in range(0)]
    BB = []
    for _ in range(200):
        ii = np.concatenate([ix[d] for d in rng.choice(days, len(days))]); BB.append(np.linalg.lstsq(X[ii], M.r.values[ii], rcond=None)[0])
    BB = np.array(BB)
    M['cell'] = np.where((M.W > 1) & (M.Q > 1), 'spin-weak vs spin pitcher', np.where((M.W > 1) & (M.Q < -1), 'spin-weak vs no-spin pitcher', 'other'))
    print(ty, 'games', len(M), f'WQ coef on P(TB>=2) residual {100*b[2]:+.2f}pp per SDxSD (CI {100*np.percentile(BB[:,2],5):+.2f}..{100*np.percentile(BB[:,2],95):+.2f}); Q coef {100*b[3]:+.2f}pp (CI {100*np.percentile(BB[:,3],5):+.2f}..{100*np.percentile(BB[:,3],95):+.2f})')
    print(M.groupby('cell').agg(n=('r', 'size'), resid_pp=('r', lambda v: 100 * v.mean())).round(2))
# named examples, 2026 inputs (trained through 2025)
t = T[T.ty == 2026]
H = t.groupby('batter').agg(W=('W', 'first'))
H['name'] = H.index.map(names).map(flip)
reg = pa[pa.year == 2026].batter.value_counts(); H = H[H.index.isin(reg[reg >= 300].index)]
# hard-zone edge size per hitter: mean of his positive s_pos
H['zone_edge'] = t[t.s_pos > 0].groupby('batter').s_pos.mean()
print('\nspin-weak hitters with strong fastball-zone edges:'); print(H[H.W > 1].sort_values('zone_edge', ascending=False).head(10).round(3).to_string())
print('\nbest vs spin:'); print(H.sort_values('W').head(6).round(3).to_string())
P = t.groupby('pitcher').Q.first(); P = P.to_frame(); P['name'] = P.index.map(pn).map(flip)
print('\nhighest spin-index starters (2025 profile):'); print(P.sort_values('Q', ascending=False).head(10).round(2).to_string())
print('Garcia W', H.loc[671277].round(2).to_dict() if 671277 in H.index else 'n/a', '| Paredes W', H.loc[670623].round(2).to_dict() if 670623 in H.index else 'n/a')
