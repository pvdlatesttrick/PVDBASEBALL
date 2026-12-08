"""PVD's hypothesis: for some hitters (Garcia type) handedness + heat map is most of the story.
Pick hitters whose heat-map profile is strong AND repeats inside prior seasons (odd vs even games), give them their
own (lighter) shrinkage, apply the matchup only to them. Compare with applying it to everyone and to no one.
Tests: 2023 (train 2022) and 2025 (train 2022-24); PA-level slope split by group, and top-N on P(TB>=2) vs Mbase."""
import pandas as pd, numpy as np, sys, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *; from gatelib import gate, load_base
pa = Mx.pa; F = 'pgcell'
def run(TY, top_q=0.85):
    tr = pa[pa.year < TY]; odd = tr.game_pk % 2 == 1
    Ea, Ec = effects(tr[odd], F), effects(tr[~odd], F)
    t2, _, _ = tau2(Ea, Ec, F)
    m = Ea.merge(Ec, on=['batter', F], suffixes=('a', 'c')); m = m[(m.na >= 8) & (m.nc >= 8)]
    m['p'] = m.ea * m.ec
    H = m.groupby('batter').agg(v=('p', 'mean'), cells=('p', 'size'), r=('ea', lambda s: np.corrcoef(s, m.loc[s.index, 'ec'])[0, 1] if len(s) > 4 else np.nan))
    H = H[H.cells >= 12]
    sel = H[(H.v >= H.v.quantile(top_q)) & (H.r > 0.3)].index
    E = effects(tr, F)
    Pg = shrink(E, t2)
    Eo = E.join(H.v, on='batter'); Eo['th'] = np.where(Eo.batter.isin(sel), np.maximum(Eo.v, t2), t2)
    Eo['post'] = Eo.e * Eo.th / (Eo.th + Eo.se ** 2)
    U = Mx.usage(TY - 1, F)
    te = pa[(pa.year == TY) & (pa.vs_st == 1)].copy()
    def S(P, name):
        sc = te[['batter', 'pitcher', 'stand']].drop_duplicates().merge(U, on=['pitcher', 'stand']).merge(P[['batter', F, 'post']], on=['batter', F])
        sc['c'] = sc.lift * sc.post; return sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename(name)
    te = te.join(S(Pg, 'sg'), on=['batter', 'pitcher', 'stand']).join(S(Eo, 'so'), on=['batter', 'pitcher', 'stand']).dropna(subset=['sg'])
    te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean'); te['sel'] = te.batter.isin(sel)
    sl = lambda d, c: ((d[c] - d[c].mean()) * d.y).sum() / ((d[c] - d[c].mean()) ** 2).sum()
    print(f'\n{TY}: selected hitters {len(sel)} of {len(H)} ({te.sel.mean():.1%} of starter PAs). Garcia selected: {671277 in sel}, Paredes: {670623 in sel}')
    print(f'  PA-level slope, global-shrunk score: selected {sl(te[te.sel], "sg"):.2f} (n {te.sel.sum()}), others {sl(te[~te.sel], "sg"):.2f} | own-weight score on selected: {sl(te[te.sel], "so"):.2f}; score sd selected {te[te.sel].so.std():.4f} vs others {te[~te.sel].sg.std():.4f}')
    key = pa[pa.year == TY][['game_pk', 'batter', 'st', 'stand']].drop_duplicates(['game_pk', 'batter']).rename(columns={'st': 'pitcher'})
    key = key.join(S(Pg, 'sg'), on=['batter', 'pitcher', 'stand']).join(S(Eo, 'so'), on=['batter', 'pitcher', 'stand'])
    key['sel'] = key.batter.isin(sel); f = 2.6 * 0.33
    M = load_base(TY)
    gate(M, key.assign(d=key.sg.fillna(0) * f)[['game_pk', 'batter', 'd']], f'{TY} everyone, global weight', ty=TY, kind='p')
    gate(M, key.assign(d=np.where(key.sel, key.sg.fillna(0), 0) * f)[['game_pk', 'batter', 'd']], f'{TY} selected only, global weight', ty=TY, kind='p')
    gate(M, key.assign(d=np.where(key.sel, key.so.fillna(0), 0) * f)[['game_pk', 'batter', 'd']], f'{TY} selected only, own weight', ty=TY, kind='p')
    names = pd.read_parquet(f'{CACHE}/batter_names.parquet').set_index('batter').name
    print('  selected:', ', '.join(names.reindex(sel).fillna('?').tolist()[:40]))
for TY in (2023, 2025):
    run(TY)
