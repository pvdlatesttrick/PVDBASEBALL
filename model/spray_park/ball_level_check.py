"""Ball-level check: does park x zone beat one number per park, out of sample?

Usage: python model/spray_park/ball_level_check.py <work_dir> [5x5|7x7]
Fits on balls before the split date, scores log loss of P(0/1/2+ bases) on the next months.
Rows: neutral (no park), zone only (no park), + one shift per park, + park x zone shifts at several penalties.
"""
import sys, pandas as pd, numpy as np
sys.path.insert(0, __import__('os').path.dirname(__file__))
from build_spray_park import zones, offsets, lg, sg, hgb, X
from sklearn.metrics import log_loss
work=sys.argv[1]; scheme=(sys.argv[2:3] or ['5x5'])[0]
b=pd.read_parquet(f'{work}/bip.parquet'); b=b[b.park!='NEUTRAL'].dropna(subset=X).reset_index(drop=True); b['y']=b.tb.clip(0,2)
z,nz=zones(b,scheme); b['z']=z
def probs(p,o1,o2):
    q2=sg(lg(p[:,2])+o2); q1=(1-q2)*sg(lg(p[:,1]/np.clip(1-p[:,2],1e-6,None))+o1); return np.column_stack([1-q1-q2,q1,q2])
for split,end in (('2025-07-01','2025-11-01'),('2026-07-01','2026-11-01')):
  tr=b[b.game_date<split]; te=b[(b.game_date>=split)&(b.game_date<end)]
  f=(tr.game_pk%5).values; P=np.zeros((len(tr),3))
  for k in range(5): P[f==k]=hgb().fit(tr[X][f!=k],tr.y[f!=k]).predict_proba(tr[X][f==k])
  pt=hgb().fit(tr[X],tr.y).predict_proba(te[X])
  parks=sorted(b.park.unique()); pc={p:i for i,p in enumerate(parks)}; G=len(parks)
  g=tr.park.map(pc).values; gt=te.park.map(pc).values; zt=te.z.values; zz=tr.z.values
  y=tr.y.values; y2=(y==2)*1.; l2=lg(P[:,2]); m1=y<2; y1=(y==1)[m1]*1.; l1=lg(P[:,1]/np.clip(1-P[:,2],1e-6,None))[m1]
  out={'neutral':log_loss(te.y,pt)}
  z2=offsets(y2,l2,zz,nz,20); z1=offsets(y1,l1,zz[m1],nz,20)
  out['zone only']=log_loss(te.y,probs(pt,z1[zt],z2[zt]))
  d2=offsets(y2,l2,g,G,100,base=z2[zz]); d1=offsets(y1,l1,g[m1],G,100,base=z1[zz][m1])
  out['zone+park']=log_loss(te.y,probs(pt,z1[zt]+d1[gt],z2[zt]+d2[gt]))
  for lz in (10,20,50,100):
    gz=g*nz+zz; gzt=gt*nz+zt
    e2=offsets(y2,l2,gz,G*nz,lz,base=z2[zz]+d2[g]); e1=offsets(y1,l1,gz[m1],G*nz,lz,base=(z1[zz]+d1[g])[m1])
    out[f'zone+park+parkzone{lz}']=log_loss(te.y,probs(pt,z1[zt]+d1[gt]+e1[gzt],z2[zt]+d2[gt]+e2[gzt]))
  print(scheme,split,' '.join('%s=%.5f'%(k,v) for k,v in out.items()),flush=True)
