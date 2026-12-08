"""Item 35: per-hitter validated split profiles for scan.py. For each split (pitch-class damage, platoon on contact,
pitch-class whiff gaps): shrunk gap on ALL seasons (EB, tau2 from odd/even games), plus 'held' = sign of shrunk 2022-24
gap matched raw 2025-26 gap. Writes profiles.parquet (batter, split, post, n, held_2526)."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *
import item34_indiv as I   # reuses cell() / gaps() / tests (module runs its report on import; fine offseason)
import item36_loc as L
ALLTESTS = [(t, I) for t in I.tests] + [(t, L) for t in L.tests]
rows = []
for (lab, d0, col, A, B, y, minn, big), I in ALLTESTS:
    d = I.cell(d0, col, A, B, y, minn)
    def shr(dd):
        a = I.gaps(dd[dd.game_pk % 2 == 1], col, A, B, ['batter']); b = I.gaps(dd[dd.game_pk % 2 == 0], col, A, B, ['batter'])
        m = a.join(b, rsuffix='b').dropna(); m = m[(m.nmin >= minn) & (m.nminb >= minn)]
        t2 = max(np.cov(m.g, m.gb)[0, 1], 0); G = I.gaps(dd, col, A, B, ['batter']); G['post'] = G.g * t2 / (t2 + dd.r.var() / G.w); return G
    G = shr(d); T = shr(d[d.year <= 2024]); E = I.gaps(d[d.year >= 2025], col, A, B, ['batter'])
    G = G.join(T.post.rename('post_2224')).join(E[['g', 'nmin']].rename(columns={'g': 'g_2526', 'nmin': 'n_2526'}))
    G['held'] = np.where(G.post_2224.notna() & (G.n_2526 >= minn), np.sign(G.post_2224) == np.sign(G.g_2526), np.nan)
    G['split'] = lab; G['A'] = A; G['B'] = B; G['kind'] = y; G['col'] = col
    rows.append(G.reset_index()[['batter', 'split', 'col', 'A', 'B', 'kind', 'g', 'post', 'nmin', 'post_2224', 'g_2526', 'n_2526', 'held']])
P = pd.concat(rows); P.to_parquet('/mnt/project-files/edge_hunt/profiles.parquet'); print(P.groupby('split').post.describe())
