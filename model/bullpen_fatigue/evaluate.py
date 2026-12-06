"""Does opposing-bullpen fatigue improve the over-1.5-TB ranking?  Judged on top-500 / top-1000 hit rate.

Seasons:
  2025  clean season: raw Mbase (rebuild mbase_raw_2025.parquet, nothing tuned on 2025), from 04-01.
        Fit logit(Mbase) + feature on one half of the days, test on the other, BOTH directions.
  2026  production frame (frame_true.parquet): Mwk + log park + log density + p4p30 (+ feature),
        fit Mar-Jun / test Jul-Oct (the worn holdout) and the reverse.
Uncertainty: day-clustered bootstrap of (top-N with feature) - (top-N without), as gate_lib.boot.

Keys: hitter-game (game_pk, batter) -> defending team = team in the field when he bats (Statcast side),
fatigue row for (game_pk, dfn) built from d-1..d-30 only.  Relief exposure uses the TRUE starter's prior
batters faced: rexp = clip(38 - st_bf, 0, 38)/38.
Usage: python evaluate.py <rebuild dir> <statcast dir> <fat.parquet>
"""
import sys, os, numpy as np, pandas as pd
reb, sc, fat = sys.argv[1:4]

def logit(p): p = np.clip(p, 1e-6, 1 - 1e-6); return np.log(p / (1 - p))
def fit(y, X):
    b = np.zeros(X.shape[1])
    for _ in range(100):
        q = 1 / (1 + np.exp(-(X @ b))); w = q * (1 - q) + 1e-9
        s = np.linalg.solve((X * w[:, None]).T @ X + 1e-9 * np.eye(len(b)), X.T @ (q - y)); b -= s
        if np.abs(s).max() < 1e-12: break
    q = 1 / (1 + np.exp(-(X @ b))); w = q * (1 - q)
    return b, np.sqrt(np.diag(np.linalg.pinv((X * w[:, None]).T @ X)))
def _topw(order, w, hit, n):
    """top-n hit rate when row i appears w[i] times (bootstrap of days); ties at the cut are pro-rated."""
    ws = w[order]; c = np.cumsum(ws); k = np.searchsorted(c, n)
    take = ws.copy(); take[k + 1:] = 0
    if k < len(take): take[k] = n - (c[k - 1] if k > 0 else 0)
    return (take * hit[order]).sum() / n
def boot(EV, qa, qb, n, B=600, seed=29):
    """day-clustered bootstrap of top-n(qb) - top-n(qa); same resampling idea as gate_lib.boot, vectorised."""
    rng = np.random.default_rng(seed); day = pd.factorize(EV.gd)[0]; nd = day.max() + 1; hit = EV.hit.values.astype(float)
    oa, ob = np.argsort(-qa, kind='stable'), np.argsort(-qb, kind='stable'); out = []
    for _ in range(B):
        w = np.bincount(rng.integers(0, nd, nd), minlength=nd)[day].astype(float)
        out.append(_topw(ob, w, hit, n) - _topw(oa, w, hit, n))
    o = np.array(out); return np.quantile(o, .025), np.quantile(o, .975), (o > 0).mean()

F = pd.read_parquet(fat)
F['rexp'] = np.clip(38 - F.st_bf, 0, 38) / 38
FEATS = ['pit1', 'pit3', 'b2b', 'hl_out', 'tired_sh', 'dq']
for c in FEATS: F[c + '_x'] = F[c] * F.rexp          # scaled by how much bullpen the hitter should see
# standardise so coefficients are comparable
for c in FEATS + [c + '_x' for c in FEATS]:
    F[c] = (F[c] - F[c].mean()) / F[c].std()

def side(yr):
    d = pd.read_parquet(f'{sc}/statcast_{yr}.parquet', columns=['game_pk', 'batter', 'inning_topbot', 'home_team', 'away_team'])
    s = d.groupby(['game_pk', 'batter']).first().reset_index()
    s['dfn'] = np.where(s.inning_topbot == 'Top', s.home_team, s.away_team)
    return s[['game_pk', 'batter', 'dfn']]

def run(Z, base, extra, label, B=600):
    print('\n==== %s: %d hitter-games, %d days, base rate %.1f%%' % (label, len(Z), Z.gd.nunique(), 100 * Z.hit.mean()))
    for c in FEATS + [c + '_x' for c in FEATS]: Z[c] = Z[c].fillna(0)
    rows = []
    for direction in ('fwd', 'rev'):
        tr = Z[Z.oos == (0 if direction == 'fwd' else 1)]; EV = Z[Z.oos == (1 if direction == 'fwd' else 0)]
        def score(cols):
            Xf = lambda D: np.column_stack([np.ones(len(D)), logit(D[base].values)] + [D[c].values for c in extra + cols])
            b, se = fit(tr.hit.values.astype(float), Xf(tr)); return Xf(EV) @ b, b, se
        q0, _, _ = score([])
        t0 = [EV.assign(q=q0).nlargest(n, 'q').hit.mean() for n in (500, 1000)]
        print('  %s baseline                top500 %5.1f%%  top1000 %5.1f%%  hitters %d' % (
            direction, 100 * t0[0], 100 * t0[1], EV.assign(q=q0).nlargest(1000, 'q').batter.nunique()))
        for c in FEATS + [c + '_x' for c in FEATS]:
            q1, b, se = score([c])
            t1 = [EV.assign(q=q1).nlargest(n, 'q').hit.mean() for n in (500, 1000)]
            lo5, hi5, p5 = boot(EV, q0, q1, 500, B); lo1, hi1, p1 = boot(EV, q0, q1, 1000, B)
            rows.append((label, direction, c, b[-1], b[-1] / se[-1], 100 * t1[0], 100 * (t1[0] - t0[0]), 100 * lo5, 100 * hi5,
                         100 * t1[1], 100 * (t1[1] - t0[1]), 100 * lo1, 100 * hi1, 100 * p1))
            print('  %s +%-10s coef %+.4f z %+5.2f | top500 %5.1f%% (%+.2f [%+.2f,%+.2f]) | top1000 %5.1f%% (%+.2f [%+.2f,%+.2f]) P>0 %.0f%%' % rows[-1][1:], flush=True)
    return rows

out = []
# ---- 2025, clean -----------------------------------------------------------------------------------
M = pd.read_parquet(f'{reb}/mbase_raw_2025.parquet'); M = M[M.gd >= '2025-04-01'].copy()
M = M.merge(side(2025), on=['game_pk', 'batter'], how='left').merge(F[['game_pk', 'dfn'] + FEATS + [c + '_x' for c in FEATS]], on=['game_pk', 'dfn'], how='left')
dd = sorted(M.gd.unique()); M['oos'] = M.gd.isin(set(dd[len(dd) // 2:])).astype(int)
print('2025 fatigue matched: %.1f%%' % (100 * M.dq.notna().mean()))
out += run(M, 'Mbase', [], '2025 raw Mbase (H1/H2)')
# ---- 2026, production frame ---------------------------------------------------------------------------
Z = pd.read_parquet(f'{reb}/frame_true.parquet')
Z['Mwk'] = Z.Mwk.fillna(Z.Mwk.median()); Z['lpk'] = np.log(Z.pkf); Z['ldn'] = np.log(Z.dens)
Z = Z.merge(F[['game_pk', 'dfn'] + FEATS + [c + '_x' for c in FEATS]], on=['game_pk', 'dfn'], how='left')
print('2026 fatigue matched: %.1f%%' % (100 * Z.dq.notna().mean()))
out += run(Z, 'Mwk', ['lpk', 'ldn', 'p4p30'], '2026 production (Mar-Jun / Jul-Oct)')
pd.DataFrame(out, columns=['season', 'dir', 'feature', 'coef', 'z', 'top500', 'd500', 'd500_lo', 'd500_hi',
                           'top1000', 'd1000', 'd1000_lo', 'd1000_hi', 'p_gt0_1000']).to_csv('evaluate_results.csv', index=False)
