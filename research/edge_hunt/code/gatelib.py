"""Shared gate: apply a per (game_pk, batter) change to P(2+ bases | BIP) on top of Mbase (2025, unfitted),
report slope of outcome residual on the adjustment and top-N changes with day-clustered bootstrap."""
import pandas as pd, numpy as np
U = '/mnt/user-data/uploads/baseball-model/rebuild-2026-12-05/'
def P(bb, e, n):
    a = 1 - bb - e; f = lambda k: 1 - a ** k - k * bb * a ** (k - 1); lo = np.floor(n); fr = n - lo
    return (1 - fr) * f(lo) + fr * f(lo + 1)
def load_base(ty=2025):
    M = pd.read_parquet(U + {2023: 'mbase_raw_2023.parquet', 2025: 'mbase_raw_2025.parquet', 2026: 'mbase_raw_2026_wk.parquet'}[ty])
    if ty == 2026: M = M[M.npa >= 3]
    M['gd'] = pd.to_datetime(M.gd); return M
def gate(M, d2, label, ty=2025, reps=300, seed=11, kind='q2'):
    """d2: DataFrame [game_pk, batter, d] ; kind 'q2' = change in P(2+|BIP), 'p' = direct change in P(TB>=2)."""
    M = M.merge(d2, on=['game_pk', 'batter'], how='left'); M['d'] = M.d.fillna(0)
    if kind == 'q2':
        M['A'] = M.Mbase + P(M.m_b, M.m_e + M.m_bip * M.d, M.m_xpa) - P(M.m_b, M.m_e, M.m_xpa)
    else:
        M['A'] = M.Mbase + M.d
    x = M.A - M.Mbase; y = M.hit - M.Mbase
    rng = np.random.default_rng(seed); days = M.gd.unique(); g = {k: v for k, v in M.groupby('gd')}
    sl = lambda dd: ((dd.A - dd.Mbase) * ((dd.hit - dd.Mbase) - (dd.hit - dd.Mbase).mean())).sum() / ((dd.A - dd.Mbase) * ((dd.A - dd.Mbase) - (dd.A - dd.Mbase).mean())).sum()
    out = {'label': label, 'cover': round((M.d != 0).mean(), 3), 'adj_sd_pp': round(100 * x.std(), 2), 'slope': round(sl(M), 2)}
    bss = []
    for _ in range(reps // 2):
        bss.append(sl(pd.concat([g[k] for k in rng.choice(days, len(days))])))
    out['slope_ci'] = tuple(np.percentile(bss, [5, 95]).round(2))
    for lab, d in [('full', M), ('JulOct', M[M.gd.dt.month >= 7])]:
        dd_days = d.gd.unique(); gg = {k: v for k, v in d.groupby('gd')}
        for n in (500, 1000):
            b = d.nlargest(n, 'Mbase').hit.mean(); a = d.nlargest(n, 'A').hit.mean(); bs = []
            for _ in range(reps):
                dd = pd.concat([gg[k] for k in rng.choice(dd_days, len(dd_days))])
                bs.append(dd.nlargest(n, 'A').hit.mean() - dd.nlargest(n, 'Mbase').hit.mean())
            out[f'{lab}_top{n}'] = f'{100*(a-b):+.1f}pp ({100*np.percentile(bs,5):+.1f}..{100*np.percentile(bs,95):+.1f})'
    print(out, flush=True); return out
