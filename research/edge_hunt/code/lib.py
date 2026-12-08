"""Shared helpers for the player-level edge hunt.
Outcome: xtb per PA = Statcast xSLG on contact (estimated bases), 0 for K/BB/HBP. Less noisy than real TB.
Effect e[h,c] = hitter h's mean residual in category c minus his mean residual in all OTHER categories,
where residual = xtb - league mean for (category, stand, p_throws, year). So it is a player-specific
interaction, net of the hitter simply being good, and net of league-wide category effects.
"""
import pandas as pd, numpy as np
CACHE = '/mnt/project-files/edge_hunt/cache'
HARD = {'FF', 'SI', 'FC'}; BRK = {'SL', 'SW', 'CB'}; OFF = {'CH', 'SPL'}


def load():
    pa = pd.read_parquet(f'{CACHE}/pa.parquet')
    pa['pcls'] = np.select([pa.pg.isin(HARD), pa.pg.isin(BRK), pa.pg.isin(OFF)], ['hard', 'brk', 'off'], None)
    return pa


def pitcher_profiles(pa_or_pitches):
    """Per pitcher-year traits known before any given game in that season (season profile; mild look-ahead
    on the pitcher's own traits, never on hitter outcomes)."""
    u = pa_or_pitches
    g = u.groupby(['pitcher', 'year'])
    arm = g.arm_angle.median().rename('arm')
    fb = u[u.pg.isin({'FF', 'SI'})].groupby(['pitcher', 'year']).release_speed.mean().rename('fbv')
    mix = u[u.pg.notna()].groupby(['pitcher', 'year']).pg.value_counts(normalize=True).unstack(fill_value=0)
    prof = pd.concat([arm, fb, mix], axis=1)
    prof['n'] = g.size()
    prof['arm_b'] = pd.cut(prof.arm, [-99, 25, 45, 99], labels=['low', 'mid', 'over']).astype(str)
    prof['fbv_b'] = pd.cut(prof.fbv, [0, 92.5, 95.5, 120], labels=['soft', 'avg', 'heat']).astype(str)
    prof = prof[prof[['SL','SW','CB','CH','SPL','FC']].sum(axis=1) > 0]
    sec = prof[[c for c in ['SL', 'SW', 'CB', 'CH', 'SPL', 'FC'] if c in prof]].idxmax(axis=1)
    prof['sec'] = sec
    return prof


def effects(df, cat, ycol='xtb', minn=1):
    """Return per (batter, cat) table: n, e (raw effect vs rest of hitter's PAs), se."""
    d = df[df[cat].notna()].copy()
    d['lg'] = d.groupby([cat, 'stand', 'p_throws', 'year'])[ycol].transform('mean')
    d['r'] = d[ycol] - d.lg
    tot = d.groupby('batter').r.agg(['sum', 'count']).rename(columns={'sum': 'S', 'count': 'N'})
    sq = d.groupby('batter').r.apply(lambda s: (s ** 2).sum()).rename('Q')
    c = d.groupby(['batter', cat]).r.agg(['sum', 'count', 'var']).rename(columns={'sum': 's', 'count': 'n', 'var': 'v'})
    c = c.join(tot, on='batter')
    c = c[(c.N - c.n) > 0]
    c['e'] = c.s / c.n - (c.S - c.s) / (c.N - c.n)
    sig2 = d.r.var()
    c['se'] = np.sqrt(sig2 / c.n + sig2 / (c.N - c.n))
    return c[c.n >= minn][['n', 'N', 'e', 'se']].reset_index()


def tau2(a, b, cat, minn=20):
    """Signal variance of true effects = covariance of independent-split estimates (noise cancels)."""
    m = a.merge(b, on=['batter', cat], suffixes=('_a', '_b'))
    m = m[(m.n_a >= minn) & (m.n_b >= minn)]
    if len(m) < 30:
        return np.nan, np.nan, len(m)
    w = 1 / (1 / m.n_a + 1 / m.n_b)
    ea = m.e_a - np.average(m.e_a, weights=w); eb = m.e_b - np.average(m.e_b, weights=w)
    cov = np.average(ea * eb, weights=w)
    r = np.corrcoef(m.e_a, m.e_b)[0, 1]
    return cov, r, len(m)


def shrink(c, t2):
    t2 = max(t2, 0.0)
    c = c.copy()
    c['k'] = t2 / (t2 + c.se ** 2) if t2 > 0 else 0.0
    c['post'] = c.e * c.k
    c['post_sd'] = np.sqrt(np.where(t2 > 0, 1 / (1 / max(t2, 1e-12) + 1 / c.se ** 2), 0.0))
    return c
