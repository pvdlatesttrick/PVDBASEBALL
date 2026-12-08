"""Individual-player test of handed heat maps (PVD: test on players, report who it holds for and how often).
For each hitter x class-cell: per season, shape gap = (resid vs RHP - resid vs LHP in that cell) minus the hitter's
overall RHP-LHP gap that season. Leave-one-season-out: does each season's sign match the other seasons' pooled sign?
Report hitters with >=4 qualifying seasons and the share of seasons that repeated; chance = 50% per season."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from math import comb
import matchup as Mx
from lib import *
import sys; MINN = int(sys.argv[1]); COARSE = sys.argv[2] == 'row'
pa = Mx.pa[Mx.pa.pgcell.notna()].copy()
if COARSE: pa['pgcell'] = pa.pgcell.str[:-3]
pa['lg'] = pa.groupby(['pgcell', 'stand', 'p_throws', 'year']).xtb.transform('mean'); pa['r'] = pa.xtb - pa.lg
c = pa.groupby(['batter', 'year', 'pgcell', 'p_throws']).r.agg(['mean', 'size']).unstack('p_throws')
c.columns = [f'{a}_{b}' for a, b in c.columns]; c = c.dropna()
c = c[(c.size_R >= MINN) & (c.size_L >= MINN)]
o = pa.groupby(['batter', 'year', 'p_throws']).r.mean().unstack(); o['og'] = o.R - o.L
c = c.join(o.og, on=['batter', 'year']); c['g'] = c.mean_R - c.mean_L - c.og
c['w'] = 1 / (1 / c.size_R + 1 / c.size_L); c = c.reset_index()
c['gw'] = c.g * c.w
tot = c.groupby(['batter', 'pgcell']).agg(G=('gw', 'sum'), W=('w', 'sum'), seasons=('year', 'size'))
c = c.join(tot, on=['batter', 'pgcell'])
c['loo'] = (c.G - c.gw) / (c.W - c.w)
c = c[c.seasons >= 3]
c['agree'] = np.sign(c.g) == np.sign(c.loo)
H = c.groupby(['batter', 'pgcell']).agg(seasons=('year', 'size'), agree=('agree', 'sum'), gap=('G', 'first'), W=('W', 'first'))
H['gap'] = H.gap / H.W; H['rate'] = H.agree / H.seasons
H["p"] = [sum(comb(n, j) for j in range(a, n + 1)) / 2 ** n for a, n in zip(H.agree, H.seasons)]
names = pd.read_parquet(f'{CACHE}/batter_names.parquet').set_index('batter').name
flip = lambda s: ' '.join(s.split(', ')[::-1]) if isinstance(s, str) and ', ' in s else s
H = H.reset_index(); H['name'] = H.batter.map(names).map(flip)
print('hitter-cells tested', len(H), 'hitters', H.batter.nunique())
print('overall per-season repeat rate', round(c.agree.mean(), 3), '(chance .50)')
for k in (3, 4, 5):
    s = H[H.seasons == k]; print(f'{k}-season cells: all agree {(s.agree == k).mean():.3f} vs chance {0.5 ** (k - 1):.3f}... (n {len(s)})')
# strong + repeated: every season agrees, |gap| >= .06 xTB/PA
S = H[(H.agree == H.seasons) & (H.gap.abs() >= 0.06)].sort_values('gap', key=abs, ascending=False)
# chance count: expected cells with all seasons agreeing (per-cell prob .5^(k-1) for LOO signs ~ roughly) among |gap|>=.06
big = H[H.gap.abs() >= 0.06]
exp = sum(0.5 ** (k - 1) for k in big.seasons)
print(f'strong cells (|gap|>=.06): {len(big)}; all seasons repeated: {len(S)} vs ~{exp:.0f} by chance')
S['dir'] = np.where(S.gap > 0, 'better vs RHP', 'better vs LHP')
print(S[['name', 'pgcell', 'dir', 'gap', 'agree', 'seasons']].round(3).head(30).to_string())
H.to_parquet('/mnt/project-files/edge_hunt/indiv_handed_repeat.parquet')
