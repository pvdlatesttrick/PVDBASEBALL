"""Item 9: one per-hitter adjustment = direction + leftover contact residual (on P(2+|BIP)) + heat-map matchup (on P).
Gate 2023 and 2025 vs Mbase, unfitted, chronological inputs only."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *; from gatelib import gate, load_base, P
pa = Mx.pa; F = 'pgcell'
for TY in (2023, 2025):
    D = pd.read_parquet(f'/mnt/project-files/edge_hunt/dirq_{TY}.parquet')
    tr = pa[pa.year < TY]; odd = tr.game_pk % 2 == 1
    t2, _, _ = tau2(effects(tr[odd], F), effects(tr[~odd], F), F)
    Pg = shrink(effects(tr, F), t2)[['batter', F, 'post']]; U = Mx.usage(TY - 1, F)
    key = pa[pa.year == TY][['game_pk', 'batter', 'st', 'stand']].drop_duplicates(['game_pk', 'batter']).rename(columns={'st': 'pitcher'})
    sc = key[['batter', 'pitcher', 'stand']].drop_duplicates().merge(U, on=['pitcher', 'stand']).merge(Pg, on=['batter', F])
    sc['c'] = sc.lift * sc.post; S = sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s')
    key = key.join(S, on=['batter', 'pitcher', 'stand'])
    M = load_base(TY).merge(key[['game_pk', 'batter', 's']], on=['game_pk', 'batter'], how='left').join(D[['dg_post', 'rB_post']], on='batter')
    M = M.fillna({'s': 0, 'dg_post': 0, 'rB_post': 0})
    q = M.dg_post + M.rB_post
    M['d'] = P(M.m_b, M.m_e + M.m_bip * q, M.m_xpa) - P(M.m_b, M.m_e, M.m_xpa) + M.s * 2.6 * 0.33
    gate(load_base(TY), M[['game_pk', 'batter', 'd']], f'{TY} combined: direction + residual + heat map', ty=TY, kind='p')
