import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *
U='/mnt/user-data/uploads/baseball-model/rebuild-2026-12-05/'
pa=load()
B=670623
for y,f in [(2025,'mbase_raw_2025.parquet'),(2026,'mbase_raw_2026_wk.parquet')]:
    m=pd.read_parquet(U+f); m=m[m.npa>=3] if y==2026 else m
    d=m[m.batter==B]; g=pa[(pa.batter==B)&(pa.year==y)&pa.game_pk.isin(d.game_pk)]
    bip=g[(g.k==0)&(g.bb==0)]
    print(f'\n{y}: games {len(d)}  hit {d.hit.mean():.3f} vs Mbase {d.Mbase.mean():.3f}')
    print(f'  PA/game act {g.groupby("game_pk").size().mean():.2f} vs model {d.m_xpa.mean():.2f}')
    print(f'  K act {g.k.mean():.3f} vs {d.m_k.mean():.3f} | BIP rate act {len(bip)/len(g):.3f} vs {d.m_bip.mean():.3f}')
    print(f'  2+ bases per BIP act {(bip.tb>=2).mean():.3f} vs model {d.m_q2.mean():.3f} (hitter-grid h_q2 {d.h_q2.mean():.3f}, pitcher p_q2 {d.p_q2.mean():.3f})')
    print(f'  1 base per BIP act {(bip.tb==1).mean():.3f} vs model {(d.m_b/d.m_bip).mean():.3f}')
    print(f'  HR per BIP {(bip.tb==4).mean():.3f}, 2B/3B per BIP {bip.tb.isin([2,3]).mean():.3f}, xSLG/BIP {bip.xtb.mean():.3f} actual SLG/BIP {bip.tb.mean():.3f}')
