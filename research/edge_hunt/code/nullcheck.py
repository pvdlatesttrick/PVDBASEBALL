"""Proper null for the every-season-repeat count: randomly flip the sign of each hitter-season gap (null = no stable
direction), redo the |pooled gap| >= big selection and LOO repeat count. Compare observed vs null mean."""
import pandas as pd, numpy as np
def count(c, key, big):
    c = c.copy(); c['gw'] = c.g * c.w
    t = c.groupby(key).agg(G=('gw', 'sum'), W=('w', 'sum'), seasons=('year', 'size')); c = c.join(t, on=key)
    c = c[c.seasons >= 3]; c['loo'] = (c.G - c.gw) / (c.W - c.w); c['agree'] = np.sign(c.g) == np.sign(c.loo)
    H = c.groupby(key).agg(seasons=('year', 'size'), agree=('agree', 'sum'), G=('G', 'first'), W=('W', 'first'))
    H['gap'] = H.G / H.W; s = H[(H.gap.abs() >= big)]
    return int((s.agree == s.seasons).sum()), int(((s.agree == s.seasons) & (s.seasons >= 4)).sum())
def null(c, key, big, reps=200, seed=1):
    rng = np.random.default_rng(seed); obs = count(c, key, big)
    sims = np.array([count(c.assign(g=c.g * rng.choice([-1, 1], len(c))), key, big) for _ in range(reps)])
    return obs, sims.mean(0), np.percentile(sims, 95, axis=0)
