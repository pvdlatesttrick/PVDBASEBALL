"""Items 6 and 8: is there player-specific signal in (a) pitch movement direction, (b) extension / perceived velo?
Same split-sample reliability as families.py (2022-25 vs 2026 and odd/even). Pitch-level families use terminal pitch;
pitcher-level uses the pitcher's season average (known before the game)."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *
pa = load()
# horizontal movement relative to hitter: + = moves in toward hitter's hands? use arm-side vs glove-side by pitcher hand
side = np.where(pa.p_throws == 'R', -pa.pfx_x, pa.pfx_x)   # + = glove side (sweep), - = arm side (run)
pa['mv'] = np.where(pa.pfx_x.notna(), np.select([side > 0.5, side < -0.5], ['glove', 'arm'], 'straight') + '_' + np.select([pa.pfx_z > 1.0, pa.pfx_z < 0.0], ['rise', 'drop'], 'flat'), None)
pa['mvz'] = np.where(pa.mv.notna() & pa.cell.notna(), pa.mv + ':' + pa.cell.str[:2], None)
pa['ext_b'] = np.where(pa.pg.isin(['FF', 'SI']) & pa.release_extension.notna(), pd.cut(pa.release_extension, [0, 6.2, 6.7, 9]).astype(str), None)
pe = pa[pa.pg.isin(['FF', 'SI'])].groupby(['pitcher', 'year']).agg(ext=('release_extension', 'mean'), v=('release_speed', 'mean'))
pe['pv'] = pe.v + 1.7 * (pe.ext - 6.3)                     # rough perceived-velo proxy
pe['pext_b'] = pd.qcut(pe.ext, 3, labels=['short', 'avg', 'long']).astype(str)
pe['pv_b'] = pd.qcut(pe.pv, 3, labels=['low', 'mid', 'high']).astype(str)
pa = pa.join(pe[['pext_b', 'pv_b']], on=['pitcher', 'year'])
for f in ['mv', 'mvz', 'ext_b', 'pext_b', 'pv_b']:
    A = effects(pa[pa.year < 2026], f); B = effects(pa[pa.year == 2026], f); odd = pa.game_pk % 2 == 1
    t1 = tau2(A, B, f); t2 = tau2(effects(pa[odd], f), effects(pa[~odd], f), f)
    print(f, f'time: sd {np.sqrt(max(t1[0],0)):.3f} r {t1[1]:.3f} n {t1[2]} | odd/even: sd {np.sqrt(max(t2[0],0)):.3f} r {t2[1]:.3f} n {t2[2]}')
