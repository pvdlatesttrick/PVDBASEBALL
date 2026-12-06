"""Ball-level check (no TB target): do park x side factors from Y-3..Y-1 predict 2+ base / single rates on Y's
balls better than one number per park?  Log loss over Y balls, EV/LA expectation x factor. Also shrink sweep for
the side split (deviation from the park's one number, shrunk with K2 balls)."""
import sys, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
exec(open('features.py').read().split('# ---- 3. sprint speed')[0].replace("Y = int(sys.argv[1])", "Y = int(sys.argv[1])"))
te = b[(b.year == Y)].copy()
ll = lambda p, y: -np.mean(y * np.log(np.clip(p, 1e-4, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-4, 1)))
for c, i in (('x2', '2'), ('x1', '1')):
    r_p = te.park.map(P1['r' + i]).fillna(1).values
    out = [f'{Y} {c}: none {ll(te[c+"A"], te[c]):.5f}  park1 {ll(te[c+"A"]*r_p, te[c]):.5f}']
    for K2 in (0, 500, 1500, 4000):
        g = pw.groupby(['park', 'stand']).agg(a=(c, 'sum'), e=(c + 'A', 'sum')).reset_index()
        g['rp'] = g.park.map(P1['r' + i]); g['dev'] = (g.a + K2 * g.rp * g.e / np.maximum(g.e, 1)) / (g.e + K2 * 1.0)  # placeholder
        # deviation: side ratio / park ratio, shrunk to 1 with K2 expected-ball units
        p = pw[c + 'A'].mean()
        g['dev'] = (g.a + K2 * p * g.rp) / (g.e * g.rp + K2 * p * g.rp) * 1.0
        g['dev'] = (g.a / g.rp + K2 * p) / (g.e + K2 * p)
        m = te.merge(g[['park', 'stand', 'dev']], on=['park', 'stand'], how='left').dev.fillna(1).values
        out.append(f'LR K2={K2} {ll(te[c+"A"].values*r_p*m, te[c].values):.5f}')
    print('  '.join(out))
