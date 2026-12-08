"""Item 31: pitcher-side heat map. Pitcher effect pe[p, cell:stand] = pitcher's residual xTB in a class x location cell
(vs batter side) minus his other cells, shrunk (odd/even tau2). Interaction I = sum_c u[p,c] * pe[p,c] * h[b,c]/sd scale:
pitcher gets hurt in the cells where this hitter is strong. Test: does I add to the usage score s on test-season PAs
vs the true starter? 2024/2025/2026, train on all prior seasons, day-clustered bootstrap."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa, pit = Mx.pa, Mx.pit
pit['p_throws'] = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['p_throws']).p_throws.values
for d in (pa, pit): d['hcell'] = np.where(d.pgcell.notna(), d.pgcell.astype(str) + ':' + d.p_throws.astype(str), None)
pa['pcs'] = np.where(pa.pgcell.notna(), pa.pgcell.astype(str) + ':' + pa.stand.astype(str), None)
rng = np.random.default_rng(5); out = []
def shr(tr, F, who='batter'):
    t = tr.rename(columns={'batter': '_b', who: 'batter'}) if who != 'batter' else tr
    odd = t.game_pk % 2 == 1
    t2, r, n = tau2(effects(t[odd], F), effects(t[~odd], F), F)
    P = shrink(effects(t, F), t2); return P, t2, r, n
for TY in (2024, 2025, 2026):
    tr = pa[pa.year < TY]
    Ph, _, _, _ = shr(tr, 'hcell')
    Pp, t2p, rp, npp = shr(tr, 'pcs', who='pitcher')
    print(TY, 'pitcher cell tau', np.sqrt(max(t2p, 0)), 'split r', rp, 'cells', npp, flush=True)
    Pp = Pp.rename(columns={'batter': 'pitcher'}); Pp['pgcell'] = Pp.pcs.str.rsplit(':', n=1).str[0]; Pp['stand'] = Pp.pcs.str[-1]
    U = Mx.usage(TY - 1, 'hcell')
    te = pa[(pa.year == TY) & (pa.vs_st == 1)].copy()
    k = te[['batter', 'pitcher', 'stand']].drop_duplicates().merge(U, on=['pitcher', 'stand']).merge(Ph[['batter', 'hcell', 'post']], on=['batter', 'hcell'])
    k['pgcell'] = k.hcell.str.rsplit(':', n=1).str[0]
    k = k.merge(Pp[['pitcher', 'stand', 'pgcell', 'post']].rename(columns={'post': 'pe'}), on=['pitcher', 'stand', 'pgcell'], how='left').fillna({'pe': 0})
    k['c'] = k.lift * k.post; k['i'] = k.u * k.pe * k.post; k['pp'] = k.u * k.pe
    S = k.groupby(['batter', 'pitcher', 'stand'])[['c', 'i', 'pp']].sum()
    te = te.join(S, on=['batter', 'pitcher', 'stand']).dropna(subset=['c']).reset_index(drop=True)
    te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean')
    def fit(d):
        X = np.column_stack([np.ones(len(d)), d.c, d.i / te.i.std() * te.c.std()])
        return np.linalg.lstsq(X, d.y.values, rcond=None)[0][1:]
    days = te.game_date.unique(); idx = te.groupby('game_date').indices
    b0 = fit(te); bs = np.array([fit(te.loc[np.concatenate([idx[x] for x in rng.choice(days, len(days))])]) for _ in range(200)])
    out.append(dict(ty=TY, pas=len(te), tau_p=np.sqrt(max(t2p, 0)), r_p=rp, b_s=b0[0], b_i=b0[1], i_lo=np.percentile(bs[:, 1], 5), i_hi=np.percentile(bs[:, 1], 95), corr_si=np.corrcoef(te.c, te.i)[0, 1]))
    print(out[-1], flush=True)
print(pd.DataFrame(out).round(4).to_string())
