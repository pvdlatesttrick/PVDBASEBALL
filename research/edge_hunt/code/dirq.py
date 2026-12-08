"""Batted-ball DIRECTION in the base model's contact quality.
Grid A (current base model idea): P(2+ bases | EV, LA).  Grid B: P(2+ bases | EV, LA, spray direction in 5 bins).
For season Y, using seasons before Y only:
  dir_h  = hitter's mean over his prior BIP of (gridB - gridA)  -> what direction is worth for him (low noise)
  res_h  = shrunk mean of (actual 2+ - gridB)                    -> what's left (speed, park mix, luck)
Gate: Mbase with e (2+ bases per PA) moved by P(BIP) * delta, unfitted, top-N with day-clustered bootstrap."""
import pandas as pd, numpy as np, sys, warnings; warnings.filterwarnings('ignore')
from lib import *
TY = int(sys.argv[1]) if len(sys.argv) > 1 else 2025
pa = load()
b = pa[(pa.k == 0) & (pa.bb == 0) & pa.launch_speed.notna() & pa.launch_angle.notna() & pa.hc_x.notna()].copy()
b['x2'] = (b.tb >= 2).astype(float)
ang = np.degrees(np.arctan2(b.hc_x - 125.42, 198.27 - b.hc_y)); b['pull'] = np.where(b.stand == 'R', -ang, ang)
b['cd'] = np.digitize(b.pull, [-27, -9, 9, 27])        # 0 oppo line .. 4 pull line
b['ce'] = np.digitize(b.launch_speed, np.arange(40, 125, 3)); b['cl'] = np.digitize(b.launch_angle, np.arange(-60, 80, 4))
tr = b[b.year < TY]
gA = tr.groupby(['ce', 'cl']).x2.mean()
gB = tr.groupby(['ce', 'cl', 'cd']).x2.agg(['mean', 'size'])
b['gA'] = b.set_index(['ce', 'cl']).index.map(gA).astype(float); b['gA'] = b.gA.fillna(tr.x2.mean())
mB = b.set_index(['ce', 'cl', 'cd']).index.map(gB['mean']).astype(float); nB = b.set_index(['ce', 'cl', 'cd']).index.map(gB['size']).astype(float)
nB = np.nan_to_num(nB); w = nB / (nB + 20)
b['gB'] = np.where(nB > 0, w * np.nan_to_num(mB) + (1 - w) * b.gA, b.gA)
tr = b[b.year < TY]
ll = lambda p, y: -np.mean(y * np.log(np.clip(p, 1e-4, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-4, 1)))
te = b[b.year == TY]
print(f'{TY} BIP log-loss  EV/LA grid {ll(te.gA, te.x2):.4f}  +direction {ll(te.gB, te.x2):.4f}')
b['dg'] = b.gB - b.gA; b['rB'] = b.x2 - b.gB; tr = b[b.year < TY]
D = tr.groupby('batter').agg(n=('dg', 'size'), dir=('dg', 'mean'))
# shrink dir a little (it is an average of expectations, little noise) with odd/even
odd = tr.game_pk % 2 == 1
def t2of(col):
    a = tr[odd].groupby('batter')[col].agg(['mean', 'size']); c = tr[~odd].groupby('batter')[col].agg(['mean', 'size'])
    m = a.join(c, lsuffix='a', rsuffix='c').dropna(); m = m[(m.sizea >= 50) & (m.sizec >= 50)]
    return np.cov(m.meana, m.meanc)[0, 1], np.corrcoef(m.meana, m.meanc)[0, 1]
for col in ['dg', 'rB']:
    t2, r = t2of(col); s2 = tr[col].var()
    k = t2 / (t2 + s2 / D.n); D[col + '_post'] = tr.groupby('batter')[col].mean() * k
    print(f'{col}: true sd {np.sqrt(max(t2,0)):.4f} per BIP, odd/even r {r:.2f}')
names = pd.read_parquet(f'{CACHE}/batter_names.parquet').set_index('batter').name
D['name'] = D.index.map(names)
print(D[D.n >= 300].sort_values('dg_post').tail(8).round(4).to_string())
print('Paredes', D.loc[670623].to_dict())
print('Garcia Jr', D.loc[671277].to_dict())
D.to_parquet(f'/mnt/project-files/edge_hunt/dirq_{TY}.parquet')
U = '/mnt/user-data/uploads/baseball-model/rebuild-2026-12-05/'
M = pd.read_parquet(U + {2023: 'mbase_raw_2023.parquet', 2025: 'mbase_raw_2025.parquet', 2026: 'mbase_raw_2026_wk.parquet'}[TY])
if TY == 2026: M = M[M.npa >= 3]
M = M.join(D[['dg_post', 'rB_post']], on='batter').fillna({'dg_post': 0, 'rB_post': 0})
def P(bb, e, n):
    a = 1 - bb - e; f = lambda k: 1 - a ** k - k * bb * a ** (k - 1); lo = np.floor(n); fr = n - lo
    return (1 - fr) * f(lo) + fr * f(lo + 1)
base = P(M.m_b, M.m_e, M.m_xpa)
M['DIR'] = M.Mbase + P(M.m_b, M.m_e + M.m_bip * M.dg_post, M.m_xpa) - base
M['DIRRES'] = M.Mbase + P(M.m_b, M.m_e + M.m_bip * (M.dg_post + M.rB_post), M.m_xpa) - base
M['gd'] = pd.to_datetime(M.gd); rng = np.random.default_rng(5)
for col in ['DIR', 'DIRRES']:
    x = M[col] - M.Mbase; y = M.hit - M.Mbase
    print(f'{col}: slope {(x*(y-y.mean())).sum()/(x*(x-x.mean())).sum():.2f}, adj sd {100*x.std():.2f}pp, Paredes avg adj {100*x[M.batter==670623].mean():+.1f}pp')
    for lab, d in [('full', M), ('Jul-Oct', M[M.gd.dt.month >= 7])]:
        days = d.gd.unique(); g = {k: v for k, v in d.groupby('gd')}
        for n in (500, 1000):
            tb = d.nlargest(n, 'Mbase').hit.mean(); ta = d.nlargest(n, col).hit.mean(); bs = []
            for _ in range(300):
                dd = pd.concat([g[k] for k in rng.choice(days, len(days))])
                bs.append(dd.nlargest(n, col).hit.mean() - dd.nlargest(n, 'Mbase').hit.mean())
            print(f'   {TY} {lab} top{n}: base {tb:.3f} new {ta:.3f} diff {ta-tb:+.3f} CI {np.percentile(bs,5):+.3f}..{np.percentile(bs,95):+.3f}')
