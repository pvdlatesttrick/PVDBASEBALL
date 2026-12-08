import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *; from nullcheck import null
# handed profiles (row level)
pa = Mx.pa[Mx.pa.pgcell.notna()].copy(); pa['pgcell'] = pa.pgcell.str[:-3]
pa['r'] = pa.xtb - pa.groupby(['pgcell', 'stand', 'p_throws', 'year']).xtb.transform('mean')
c = pa.groupby(['batter', 'year', 'pgcell', 'p_throws']).r.agg(['mean', 'size']).unstack('p_throws'); c.columns = [f'{a}_{b}' for a, b in c.columns]
c = c.dropna(); c = c[(c.size_R >= 15) & (c.size_L >= 15)]
o = pa.groupby(['batter', 'year', 'p_throws']).r.mean().unstack(); o['og'] = o.R - o.L
c = c.join(o.og, on=['batter', 'year']); c['g'] = c.mean_R - c.mean_L - c.og; c['w'] = 1 / (1 / c.size_R + 1 / c.size_L)
c = c.reset_index(); c['key'] = c.batter.astype(str) + c.pgcell
print('handed profiles (all repeaters, 4+season repeaters): obs, null mean, null 95th', null(c, 'key', 0.06))
# TTO
p = load(); p = p[p.vs_st == 1].sort_values(['game_pk', 'batter', 'at_bat_number'])
p['tto'] = p.groupby(['game_pk', 'batter']).cumcount() + 1; p['t3'] = np.where(p.tto >= 3, 'late', 'early')
for v, big in (('xtb', .06), ('k', .05)):
    p['y'] = p[v].astype(float) - p.groupby(['pitcher', 'year'])[v].transform('mean')
    p['r'] = p.y - p.groupby(['t3', 'stand', 'p_throws', 'year']).y.transform('mean')
    c = p.groupby(['batter', 'year', 't3']).r.agg(['mean', 'size']).unstack('t3'); c.columns = [f'{a}_{b}' for a, b in c.columns]
    c = c.dropna(); c = c[(c.size_late >= 25) & (c.size_early >= 25)].reset_index()
    c['g'] = c.mean_late - c.mean_early; c['w'] = 1 / (1 / c.size_late + 1 / c.size_early); c['key'] = c.batter
    print('TTO', v, null(c, 'key', big))
