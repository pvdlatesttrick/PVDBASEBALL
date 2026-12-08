"""Item 30: per-hitter stability tag. For test season TY, split prior seasons into two halves; per hitter,
correlation of shrunk hcell effects between halves (shape replicated?). Then PA-level slope of the global matchup
score in TY, split by stability tercile. If 'held' hitters show a higher slope, the tag is worth showing."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa, pit = Mx.pa, Mx.pit
pit['p_throws'] = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['p_throws']).p_throws.values
for d in (pa, pit): d['hcell'] = np.where(d.pgcell.notna(), d.pgcell.astype(str) + ':' + d.p_throws.astype(str), None)
F = 'hcell'; rng = np.random.default_rng(3)
def shr(tr):
    odd = tr.game_pk % 2 == 1
    t2, _, _ = tau2(effects(tr[odd], F), effects(tr[~odd], F), F)
    return shrink(effects(tr, F), t2), t2
out = []
for TY, A, B in [(2024, [2022], [2023]), (2025, [2022, 2023], [2024]), (2026, [2022, 2023], [2024, 2025])]:
    tr = pa[pa.year < TY]
    P, t2 = shr(tr)
    Pa, _ = shr(pa[pa.year.isin(A)]); Pb, _ = shr(pa[pa.year.isin(B)])
    m = Pa[['batter', F, 'post', 'n']].merge(Pb[['batter', F, 'post', 'n']], on=['batter', F], suffixes=('a', 'b'))
    m = m[(m.na >= 10) & (m.nb >= 10)]
    H = m.groupby('batter').apply(lambda g: pd.Series({'r': np.corrcoef(g.posta, g.postb)[0, 1] if len(g) >= 12 else np.nan, 'k': len(g)})).dropna()
    H['grp'] = pd.qcut(H.r, 3, labels=['low', 'mid', 'high'])
    U = Mx.usage(TY - 1, F)
    te = pa[(pa.year == TY) & (pa.vs_st == 1)].copy()
    sc = te[['batter', 'pitcher', 'stand']].drop_duplicates().merge(U, on=['pitcher', 'stand']).merge(P[['batter', F, 'post']], on=['batter', F])
    sc['c'] = sc.lift * sc.post
    te = te.join(sc.groupby(['batter', 'pitcher', 'stand']).c.sum().rename('s'), on=['batter', 'pitcher', 'stand']).dropna(subset=['s'])
    te['y'] = te.xtb - te.groupby('batter').xtb.transform('mean')
    te = te.join(H.grp, on='batter')
    sl = lambda d: ((d.s - d.s.mean()) * d.y).sum() / ((d.s - d.s.mean()) ** 2).sum()
    for g in ['low', 'mid', 'high']:
        d = te[te.grp == g].reset_index(drop=True)
        days = d.game_date.unique(); idx = d.groupby('game_date').indices
        bs = [sl(d.loc[np.concatenate([idx[x] for x in rng.choice(days, len(days))])]) for _ in range(200)]
        out.append(dict(ty=TY, grp=g, hitters=(H.grp == g).sum(), med_r=H[H.grp == g].r.median(), pas=len(d),
                        sd_s=d.s.std(), slope=sl(d), lo=np.percentile(bs, 5), hi=np.percentile(bs, 95)))
        print(out[-1], flush=True)
    if TY == 2026:
        names = pd.read_parquet(f'{CACHE}/batter_names.parquet').set_index('batter').name
        H['name'] = H.index.map(names)
        H.to_parquet('/mnt/project-files/edge_hunt/stability_2026.parquet')
        for who in (671277, 670623): print(who, H.loc[who].to_dict() if who in H.index else 'n/a')
R = pd.DataFrame(out); print(R.round(4).to_string())
