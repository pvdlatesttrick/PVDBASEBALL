"""Mechanism check on target-season balls (no TB target): per ball, predicted shift from the hitter's
pre-season direction profile / Y-1 sprint speed vs actual minus EV/LA expectation. Slope 1.0 = works as built."""
import sys, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
src = open('features.py').read().split('# ---- as-of hitter accumulation')[0]
exec(src)
te = b[b.year == Y].copy()
# speed shift per ball, from Y-1 sprint speed and this ball's type (grounder/air): known before the season
sp = ss[ss.season == Y - 1].set_index('player_id').sprint_speed
x = (te.batter.map(sp) - LGS)
for c in ('x1', 'x2'):
    te['s' + c] = x * np.where(te.air == 1, SL[(1, c)], SL[(0, c)])
# direction shift: hitter's mean (B-A) over PRIOR seasons only
pr = b[b.year < Y].assign(d1=lambda d: d.x1B - d.x1A, d2=lambda d: d.x2B - d.x2A).groupby('batter').agg(n=('d1', 'size'), d1=('d1', 'mean'), d2=('d2', 'mean'))
for c, i in (('x1', '1'), ('x2', '2')):
    te['d' + c] = te.batter.map(pr['d' + i] * pr.n / (pr.n + 30))
def slope(xx, yy):
    m = xx.notna(); xx, yy = xx[m], yy[m]; xc = xx - xx.mean()
    bb = (xc * (yy - yy.mean())).sum() / (xc * xc).sum(); se = np.sqrt(((yy - yy.mean() - bb * xc) ** 2).sum() / (xc * xc).sum() / len(xx))
    return f'{bb:+.2f} +/- {1.96*se:.2f} (n {len(xx):,})'
for c in ('x1', 'x2'):
    print(f'{Y} {c}: speed slope {slope(te["s"+c], te[c] - te[c+"A"])}   direction slope {slope(te["d"+c], te[c] - te[c+"A"])}')
