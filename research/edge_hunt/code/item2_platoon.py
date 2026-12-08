"""Platoon on contact: hitter's shrunk 2+ bases per BIP (vs EV/LA grid) against this pitcher hand minus his other hand.
Trained on 2022-24; applied to starter share of 2025 PAs (true starter's hand)."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *; from gatelib import *
TY = 2025
pa = load()
b = pa[(pa.k == 0) & (pa.bb == 0) & pa.launch_speed.notna() & pa.launch_angle.notna()].copy()
b['x2'] = (b.tb >= 2).astype(float)
b['ce'] = np.digitize(b.launch_speed, np.arange(40, 125, 3)); b['cl'] = np.digitize(b.launch_angle, np.arange(-60, 80, 4))
tr = b[b.year < TY]; grid = tr.groupby(['ce', 'cl']).x2.mean()
b['g'] = b.set_index(['ce', 'cl']).index.map(grid).astype(float); b['g'] = b.g.fillna(tr.x2.mean()); b['r'] = b.x2 - b.g
tr = b[b.year < TY]; odd = tr.game_pk % 2 == 1
t2, r, n = tau2(effects(tr[odd], 'p_throws', 'r'), effects(tr[~odd], 'p_throws', 'r'), 'p_throws', 50)
print(f'platoon-on-contact (2+ per BIP) true sd {np.sqrt(max(t2,0)):.4f}, odd/even r {r:.2f}, hitters {n}')
E = shrink(effects(tr, 'p_throws', 'r'), t2)
# effect e is (this hand) - (other hand); the hitter's overall is a mix, so deviation from his overall ~ e * share_other
share = tr.groupby(['batter', 'p_throws']).size() / tr.groupby('batter').size()
E['other_share'] = 1 - E.set_index(['batter', 'p_throws']).index.map(share).astype(float)
E['dev'] = E.post * E.other_share
key = pa[pa.year == TY][['game_pk', 'batter', 'st']].drop_duplicates(['game_pk', 'batter'])
hand = pa[pa.year == TY].drop_duplicates('pitcher').set_index('pitcher').p_throws
key['p_throws'] = key.st.map(hand)
key = key.merge(E[['batter', 'p_throws', 'dev']], on=['batter', 'p_throws'])
key['d'] = 0.6 * key.dev        # ~60% of PAs are vs the starter
gate(load_base(TY), key[['game_pk', 'batter', 'd']], 'platoon on contact')
