"""Step 6: sparse, player-level spray x park edges (PVD 12-06: "a stat may not be useful for all players, but if
it is for a handful, that's money on the table").

Usage: python model/spray_park/sparse_check.py <work_dir> <rebuild_dir> [scheme]

Variants on top of the generic zone park factor (`base x park`), all prior-days only:
  spray full      every hitter's own spray x park ratio (the PR's version)
  sparse T        only edges with |log r2_h/r2_lg| >= T; everyone else gets the generic park
  sparse+stable   as sparse 3%, and the same hitter's edge at the same park >=30 days earlier was also >=3%, same sign
  empirical       the hitter's actual 2+ base hits at this park on earlier visits vs what he'd be expected to get
                  there, shrunk hard (k=20 extra-base events), times the spray edge.
                  Key: batter + park. Data: his balls in play dated < d.
Then the tail mechanism check: for hitter-games where the sparse edge fires, did the hitter actually get more
(fewer) 2+ base hits per ball in play than his own season rate x the park? Pooled 2025-26, hitter-season
cluster bootstrap. This is the direct test of "the handful of players where it's real".
"""
import sys, numpy as np, pandas as pd
sys.path.insert(0, __import__('os').path.dirname(__file__))
from evaluate import adjust, table, bootrows, attach, logit


def lagged_edge(S):
    """Same hitter, same park, latest game >= 30 days before: its x2."""
    S = S.sort_values('dt').copy()
    out = np.full(len(S), np.nan)
    for (b, p), g in S.groupby(['batter', 'park'], sort=False):
        dt, x = g.dt.values, g.x2.values
        j = np.searchsorted(dt, dt - 30, 'right') - 1
        v = np.where(j >= 0, x[np.clip(j, 0, None)], np.nan)
        out[S.index.get_indexer(g.index)] = v
    S['x2_lag'] = out
    return S


def empirical(S, B, k=20.0):
    """Hitter's realized 2+ base hits at this park on earlier dates vs expectation; shrunk ratio."""
    g = B.groupby(['game_pk', 'batter']).agg(nbip=('tb', 'size'), n2=('tb', lambda t: (t >= 2).sum())).reset_index()
    S = S.merge(g, on=['game_pk', 'batter'], how='left').fillna({'nbip': 0, 'n2': 0})
    S = S.sort_values(['batter', 'dt', 'game_pk']).reset_index(drop=True)
    # prior-days overall rate (all parks), cumulative within batter, excluding today
    cum = S.groupby('batter')[['nbip', 'n2']].cumsum() - S[['nbip', 'n2']].values
    # same-day doubleheaders: take the first game's cumulative for both (no same-day info)
    first = S.groupby(['batter', 'dt'])[['nbip', 'n2']].transform('first')
    cum = cum.where(~S.duplicated(['batter', 'dt']), np.nan)
    cum = cum.groupby([S.batter, S.dt]).transform('first')
    rate = (cum.n2 + 20 * 0.112) / (cum.nbip + 20)        # shrunk to league 2+ / BIP
    S['exp2'] = S.nbip * rate * S.r2_h                       # what he'd expect in this game, given park + spray
    S['exp2'] = S.exp2.fillna(0)
    c2 = S.groupby(['batter', 'park'])[['n2', 'exp2']].cumsum() - S[['n2', 'exp2']].values
    c2 = c2.where(~S.duplicated(['batter', 'park', 'dt']), np.nan).groupby([S.batter, S.park, S.dt]).transform('first')
    S['emp'] = (c2.n2 + k) / (c2.exp2 + k)
    S['park_bip_prior'] = (S.groupby(['batter', 'park']).nbip.cumsum() - S.nbip)
    return S


def variants(Z):
    x2 = np.log(Z.r2_h / Z.r2_lg)
    out = {}
    for T in (0.02, 0.03, 0.05):
        out[f'sparse {int(T * 100)}%'] = np.where(np.abs(x2) >= T, Z.r2_h, Z.r2_lg)
    stable = (np.abs(x2) >= .03) & (np.abs(Z.x2_lag) >= .03) & (np.sign(x2) == np.sign(Z.x2_lag))
    out['sparse+stable 3%'] = np.where(stable, Z.r2_h, Z.r2_lg)
    out['empirical'] = Z.r2_h * Z.emp
    return out


def tail_check(S, T=0.03, B=400, seed=3):
    d = S[(S.nbip > 0) & (S.neff >= 50)].copy()
    d['season'] = d.game_date.str[:4]
    hm = d.groupby(['batter', 'season']).apply(lambda x: x.n2.sum() / x.nbip.sum(), include_groups=False).rename('hm')
    d = d.join(hm, on=['batter', 'season']); d = d[d.hm > 0]
    d['x2'] = np.log(d.r2_h / d.r2_lg)
    d['exp_park'] = d.nbip * d.hm * d.r2_lg      # his season rate x generic park
    d['exp_spray'] = d.nbip * d.hm * d.r2_h      # x his own spray edge
    rng = np.random.default_rng(seed)
    print('\nTail check (2025-26 pooled, hitters with >=50 prior balls): actual 2+ base hits vs expected')
    print('  %-26s %7s %7s %10s %10s %s' % ('group', 'games', 'BIP', 'vs park', 'vs spray', 'actual/park 95% (hitter-season bootstrap)'))
    res = {}
    for lab, m in (('edge >= +%d%%' % (T * 100), d.x2 >= T), ('edge <= -%d%%' % (T * 100), d.x2 <= -T),
                   ('edge >= +5%', d.x2 >= .05), ('edge <= -5%', d.x2 <= -.05), ('no edge (|x|<1%)', d.x2.abs() < .01)):
        g = d[m]
        cl = (g.batter.astype(str) + g.season).values
        agg = g.groupby(cl)[['n2', 'exp_park']].sum().values
        bs = [agg[i].sum(0) for i in [rng.integers(0, len(agg), len(agg)) for _ in range(B)]]
        r = np.array([b[0] / b[1] for b in bs])
        a_p, a_s = g.n2.sum() / g.exp_park.sum(), g.n2.sum() / g.exp_spray.sum()
        print('  %-26s %7d %7d %10.3f %10.3f [%.3f, %.3f]' % (lab, len(g), g.nbip.sum(), a_p, a_s, *np.quantile(r, [.025, .975])))
        res[lab] = dict(games=len(g), actual_over_park=a_p, actual_over_spray=a_s, lo=np.quantile(r, .025), hi=np.quantile(r, .975))
    return res


def main(work, rebuild, scheme='5x5'):
    S = pd.read_parquet(f'{work}/spray_park_{scheme}.parquet')
    S['dt'] = pd.to_datetime(S.game_date).values.astype('datetime64[D]').astype(int)
    S['x2'] = np.log(S.r2_h / S.r2_lg)
    S = lagged_edge(S.reset_index(drop=True))
    S = empirical(S, pd.read_parquet(f'{work}/bip.parquet'))
    print('edge firing rates: |x2|>=2%% %.1f%%  >=3%% %.1f%%  >=5%% %.1f%% of hitter-games' % tuple(100 * (S.x2.abs() >= t).mean() for t in (.02, .03, .05)))
    tail = tail_check(S)
    S.to_parquet(f'{work}/spray_park_sparse_{scheme}.parquet')
    R = {}
    keep = ['game_pk', 'batter', 'park', 'r1_h', 'r2_h', 'r1_lg', 'r2_lg', 'neff', 'x2_lag', 'emp', 'park_bip_prior']
    # 2025
    Z = pd.read_parquet(f'{rebuild}/mbase_raw_2025.parquet'); Z = Z[Z.gd >= '2025-04-01'].reset_index(drop=True)
    Z = Z.merge(S[keep], on=['game_pk', 'batter'], how='left')
    for c in ['r1_h', 'r2_h', 'r1_lg', 'r2_lg', 'emp']: Z[c] = Z[c].fillna(1.0)
    Z['base x park'] = adjust(Z.Mbase.values, Z.m_b.values, Z.m_e.values, Z.r1_lg.values, Z.r2_lg.values)
    Z['spray full'] = adjust(Z.Mbase.values, Z.m_b.values, Z.m_e.values, Z.r1_lg.values, Z.r2_h.values)
    cols = ['base x park', 'spray full']
    for nm, r2 in variants(Z).items():
        Z[nm] = adjust(Z.Mbase.values, Z.m_b.values, Z.m_e.values, Z.r1_lg.values, np.asarray(r2)); cols.append(nm)
    table('2025 Apr-Sep', Z, cols, R)
    bootrows('2025 Apr-Sep', Z, [('base x park', c) for c in cols[1:]], R)
    # 2026 (same holdout split as production, unfitted so no fitting look)
    Z = pd.read_parquet(f'{rebuild}/frame_true.parquet'); Z['Mwk'] = Z.Mwk.fillna(Z.Mwk.median())
    M = pd.read_parquet(f'{rebuild}/mbase_raw_2026_wk.parquet')[['game_pk', 'batter', 'm_b', 'm_e']]
    Z = Z.drop(columns=[c for c in ['m_b', 'm_e'] if c in Z]).merge(M, on=['game_pk', 'batter'], how='left')
    Z = Z.merge(S[keep], on=['game_pk', 'batter'], how='left')
    for c in ['r1_h', 'r2_h', 'r1_lg', 'r2_lg', 'emp']: Z[c] = Z[c].fillna(1.0)
    Z = Z[Z.m_b.notna()].reset_index(drop=True)
    Z['base x park'] = adjust(Z.Mwk.values, Z.m_b.values, Z.m_e.values, Z.r1_lg.values, Z.r2_lg.values)
    Z['spray full'] = adjust(Z.Mwk.values, Z.m_b.values, Z.m_e.values, Z.r1_lg.values, Z.r2_h.values)
    for nm, r2 in variants(Z).items():
        Z[nm] = adjust(Z.Mwk.values, Z.m_b.values, Z.m_e.values, Z.r1_lg.values, np.asarray(r2))
    table('2026 full season, unfitted', Z, cols, R)
    bootrows('2026 full season, unfitted', Z, [('base x park', c) for c in cols[1:]], R)
    import json; json.dump(dict(tail=tail, topn=R), open(f'{work}/sparse_check_{scheme}.json', 'w'), indent=1, default=float)


if __name__ == '__main__':
    main(*sys.argv[1:4])
