"""Hitter-specific 'contact conversion': does a hitter persistently turn balls in play into 2+ bases more (or less)
often than his exit velo / launch angle say? The base model's quality|BIP uses an EV/LA grid only.
Score for season Y uses seasons before Y only. Gate on 2025 (and optionally 2026) vs Mbase, unfitted."""
import pandas as pd, numpy as np, sys, warnings; warnings.filterwarnings('ignore')
from lib import *
TY = int(sys.argv[1]) if len(sys.argv) > 1 else 2025
pa = load()
bip = pa[(pa.k == 0) & (pa.bb == 0) & pa.launch_speed.notna() & pa.launch_angle.notna()].copy()
bip['x2'] = (bip.tb >= 2).astype(float)
EV = np.arange(40, 125, 3); LA = np.arange(-60, 80, 4)
bip['ce'] = np.digitize(bip.launch_speed, EV); bip['cl'] = np.digitize(bip.launch_angle, LA)
tr = bip[bip.year < TY]
grid = tr.groupby(['ce', 'cl']).x2.mean()
bip['g2'] = bip.set_index(['ce', 'cl']).index.map(grid).fillna(tr.x2.mean()).values
bip['r2'] = bip.x2 - bip.g2
# persistence year to year
h = bip.groupby(['batter', 'year']).agg(n=('r2', 'size'), r=('r2', 'mean')).reset_index()
w = h[h.n >= 200].pivot(index='batter', columns='year', values='r')
print('yr-to-yr corr of 2+ per BIP minus EV/LA grid:', {y: round(w[y].corr(w[y + 1]), 2) for y in range(2022, 2026)})
tr = bip[bip.year < TY]; odd = tr.game_pk % 2 == 1
a = tr[odd].groupby('batter').r2.agg(['mean', 'size']); b = tr[~odd].groupby('batter').r2.agg(['mean', 'size'])
m = a.join(b, lsuffix='_a', rsuffix='_b').dropna(); m = m[(m.size_a >= 50) & (m.size_b >= 50)]
t2 = np.cov(m.mean_a, m.mean_b)[0, 1]; sig2 = tr.r2.var()
print(f'true sd of hitter conversion skill {np.sqrt(t2):.4f} (2+ bases per BIP), odd/even r {np.corrcoef(m.mean_a, m.mean_b)[0,1]:.2f}')
H = tr.groupby('batter').r2.agg(['mean', 'size']); H['k'] = t2 / (t2 + sig2 / H['size']); H['post'] = H['mean'] * H.k
print('Paredes', H.loc[670623].round(4).to_dict() if 670623 in H.index else None)
pd.set_option('display.width', 200)
names = pd.read_parquet(f'{CACHE}/batter_names.parquet').set_index('batter').name
top = H[H['size'] >= 300].sort_values('post'); top['name'] = top.index.map(names)
print(top.tail(8).round(4)); print(top.head(5).round(4))
H.to_parquet(f'/mnt/project-files/edge_hunt/conv_{TY}.parquet')
# gate vs base model
U = '/mnt/user-data/uploads/baseball-model/rebuild-2026-12-05/'
M = pd.read_parquet(U + ('mbase_raw_2025.parquet' if TY == 2025 else 'mbase_raw_2026_wk.parquet'))
if TY == 2026:
    M = M[M.npa >= 3]
M = M.join(H.post, on='batter'); M['post'] = M.post.fillna(0)
def P(b, e, n):
    a = 1 - b - e
    f = lambda k: 1 - a ** k - k * b * a ** (k - 1)
    lo = np.floor(n); fr = n - lo
    return (1 - fr) * f(lo) + fr * f(lo + 1)
e_new = M.m_e + M.m_bip * M.post
M['A'] = M.Mbase + P(M.m_b, e_new, M.m_xpa) - P(M.m_b, M.m_e, M.m_xpa)
M['gd'] = pd.to_datetime(M.gd); rng = np.random.default_rng(3)
x = M.A - M.Mbase; y = M.hit - M.Mbase
print('slope of (hit - Mbase) on adjustment', round((x * (y - y.mean())).sum() / (x * (x - x.mean())).sum(), 2), 'adj sd pp', round(100 * x.std(), 2))
for lab, d in [('full', M), ('Jul-Oct', M[M.gd.dt.month >= 7])]:
    days = d.gd.unique(); g = {k: v for k, v in d.groupby('gd')}
    for n in (500, 1000):
        tb = d.nlargest(n, 'Mbase').hit.mean(); ta = d.nlargest(n, 'A').hit.mean(); bs = []
        for _ in range(300):
            dd = pd.concat([g[k] for k in rng.choice(days, len(days))])
            bs.append(dd.nlargest(n, 'A').hit.mean() - dd.nlargest(n, 'Mbase').hit.mean())
        print(f'{TY} {lab} top{n}: base {tb:.3f} +conv {ta:.3f} diff {ta-tb:+.3f} CI {np.percentile(bs,5):+.3f}..{np.percentile(bs,95):+.3f} hitters {d.nlargest(n,"Mbase").batter.nunique()}->{d.nlargest(n,"A").batter.nunique()}')
