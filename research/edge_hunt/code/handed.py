"""PVD: heat maps split by handedness on both sides.
Pitcher side: usage is ALREADY split by batter side (what he throws to RHB vs LHB) in the matchup score.
Hitter side: test splitting the hitter's damage map by pitcher hand (hcell = class x location x p_throws)
vs the pooled map, and a blend (pooled + shrunk handed deviation). Chronological 2023-26."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa, pit = Mx.pa, Mx.pit
pit['p_throws'] = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['p_throws']).p_throws.values
for d in (pa, pit):
    d['hcell'] = np.where(d.pgcell.notna(), d.pgcell.astype(str) + ':' + d.p_throws.astype(str), None)
def post(tr, f):
    odd = tr.game_pk % 2 == 1; t2, r, n = tau2(effects(tr[odd], f), effects(tr[~odd], f), f)
    return shrink(effects(tr, f), t2), np.sqrt(max(t2, 0)), r
res = []
for ty in (2023, 2024, 2025, 2026):
    tr = pa[pa.year < ty]
    Pp, tp, rp = post(tr, 'pgcell'); Ph, th, rh = post(tr, 'hcell')
    # blend: handed deviation from pooled, shrunk again
    Ph['pgcell'] = Ph.hcell.str.rsplit(':', n=1).str[0]; Ph['hand'] = Ph.hcell.str.rsplit(':', n=1).str[1]
    Ex = effects(tr, 'hcell'); Ex['pgcell'] = Ex.hcell.str.rsplit(':', n=1).str[0]
    Ex = Ex.merge(effects(tr, 'pgcell')[['batter', 'pgcell', 'e']].rename(columns={'e': 'ep'}), on=['batter', 'pgcell'])
    Ex['dev'] = Ex.e - Ex.ep
    odd = tr.game_pk % 2 == 1
    def devs(d):
        a = effects(d, 'hcell'); a['pgcell'] = a.hcell.str.rsplit(':', n=1).str[0]
        a = a.merge(effects(d, 'pgcell')[['batter', 'pgcell', 'e']].rename(columns={'e': 'ep'}), on=['batter', 'pgcell']); a['e'] = a.e - a.ep; return a
    td, rd, nd = tau2(devs(tr[odd]), devs(tr[~odd]), 'hcell')
    Ex['k'] = max(td, 0) / (max(td, 0) + Ex.se ** 2); Ex = Ex.merge(Pp[['batter', 'pgcell', 'post']], on=['batter', 'pgcell'])
    Ex['post_b'] = Ex.post + Ex.dev * Ex.k
    U = Mx.usage(ty - 1, 'hcell')       # per pitcher x batter side; hcell carries his own hand
    te = pa[(pa.year == ty) & (pa.vs_st == 1)].copy(); keys = te[['batter', 'pitcher', 'stand']].drop_duplicates()
    out = {}
    for lab, P, col in [('pooled', Ph.assign(post=Ph.hcell.map(lambda x: None)), None), ('handed', Ph, 'post'), ('blend', Ex, 'post_b')]:
        if lab == 'pooled':
            sc = keys.merge(U, on=['pitcher', 'stand']); sc['pgcell'] = sc.hcell.str.rsplit(':', n=1).str[0]
            sc = sc.merge(Pp[['batter', 'pgcell', 'post']], on=['batter', 'pgcell']); v = 'post'
        else:
            sc = keys.merge(U, on=['pitcher', 'stand']).merge(P[['batter', 'hcell', col]], on=['batter', 'hcell']); v = col
        sc['c'] = sc.lift * sc[v]; out[lab] = sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename(lab)
    for k in out: te = te.join(out[k], on=['batter', 'pitcher', 'stand'])
    te = te.dropna(subset=list(out)); te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean')
    r = {'test': ty, 'tau_pooled': round(tp, 3), 'tau_handed': round(th, 3), 'handed_dev_sd': round(np.sqrt(max(td, 0)), 3), 'handed_dev_r': round(rd, 3)}
    for k in out:
        x = te[k] - te[k].mean(); r[k + '_slope'] = round((x * te.y).sum() / (x * x).sum(), 2); r[k + '_corr1000'] = round(1000 * np.corrcoef(te[k], te.y)[0, 1], 2)
    res.append(r); print(r, flush=True)
