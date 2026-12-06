"""Step 2: hitter spray chart x park adjustment, walk-forward by month, prior days only.

Usage: python model/spray_park/build_spray_park.py <work_dir> [zone_scheme] [first_month last_month]
  default months 2025-03 2026-10; e.g. `5x5 2023-03 2023-10` for 2023 (needs 2022 balls in bip.parquet).
Reads <work_dir>/bip.parquet (from extract_bip.py), writes <work_dir>/spray_park.parquet:
one row per (game_pk, batter) for every hitter who batted in a 2025 or 2026 regular-season game.

How it works, for games in month m (e.g. 2025-06):
 1. Neutral ball model: gradient boosting on (exit velo, launch angle, spray angle) -> P(0 / 1 / 2+ bases),
    trained on every ball in play dated before the 1st of month m, all parks pooled ("average park").
    Training expectations are cross-fitted (5 folds by game) so the park residuals below aren't in-sample.
 2. Park offsets, in logit space: one shift per park, then a shrunk shift per park x ZONE, where a zone is
    spray sector (LF line .. RF line) x trajectory (grounder / liner / soft fly / hard fly / popup).
    Separate shifts for P(2+ bases) and P(single | not 2+). L2-penalised so thin zones stay near the park.
    Example: a hard fly to the right-center gap at Oracle gets its own shift; a grounder there doesn't.
 3. Hitter profile: every ball the hitter put in play before day d (2024 on), decay half-life HL days.
    r2_h = sum_w P(2+ | ball, today's park) / sum_w P(2+ | ball, average park), shrunk to the league's ratio for
    that park with K balls. r1_h the same for singles. r*_lg = the same ratio using every hitter's balls
    (the generic park factor this machinery implies, for an apples-to-apples test).
 KEYS: batter (MLBAM id) and today's park (home team of game_pk, era-adjusted). Data: balls dated < d.
 The ball model and park shifts use balls dated < 1st of the month, which is also < d.
"""
import sys, numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier as HGB

HL, K_SHRINK = 365.0, 60.0          # profile half-life (days), shrink toward league ratio (balls)
LAM_PARK, LAM_ZONE = 100.0, 15.0    # L2 penalties (in units of Fisher information) for park / zone shifts
X = ['launch_speed', 'launch_angle', 'spray']


def zones(d, scheme='5x5'):
    la, ev = d.launch_angle.values, d.launch_speed.values
    if scheme == '7x7':
        s = np.digitize(d.spray.values, [-32, -20, -7, 7, 20, 32])
        t = np.where(la < 10, 0, np.where(la < 20, 1, np.where(la < 28, np.where(ev < 95, 2, 3),
                     np.where(la < 50, np.where(ev < 95, 4, 5), 6))))
        return s * 7 + t, 49
    s = np.digitize(d.spray.values, [-27, -9, 9, 27])          # LF line, LC gap, CF, RC gap, RF line
    t = np.where(la < 10, 0, np.where(la < 25, 1, np.where(la < 50, np.where(ev < 95, 2, 3), 4)))
    return s * 5 + t, 25


def lg(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def sg(x):
    return 1 / (1 + np.exp(-x))


def offsets(y, l, g, G, lam, base=None):
    """Per-group additive logit shift with an L2 penalty (Newton steps)."""
    d = np.zeros(G)
    off = 0 if base is None else base
    for _ in range(40):
        p = sg(l + off + d[g])
        step = (np.bincount(g, y - p, G) - lam * d) / (np.bincount(g, p * (1 - p), G) + lam)
        d += step
        if np.abs(step).max() < 1e-8:
            break
    return d


def hgb():
    return HGB(max_iter=120, learning_rate=0.08, max_leaf_nodes=63, min_samples_leaf=80, random_state=0)


def park_model(tr, parks, scheme):
    """Neutral model + park and park x zone shifts, fit on balls `tr` (all dated before the month)."""
    y = tr.y.values
    P = np.zeros((len(tr), 3))
    fold = (tr.game_pk.values % 5)
    for k in range(5):
        P[fold == k] = hgb().fit(tr[X][fold != k], y[fold != k]).predict_proba(tr[X][fold == k])
    full = hgb().fit(tr[X], y)
    pc = {p: i for i, p in enumerate(parks)}
    g = tr.park.map(pc).values
    z, nz = zones(tr, scheme)
    gz = g * nz + z
    y2 = (y == 2).astype(float); l2 = lg(P[:, 2])
    m1 = y < 2; y1 = (y == 1).astype(float)[m1]; l1 = lg(P[:, 1] / np.clip(1 - P[:, 2], 1e-6, None))[m1]
    G = len(parks)
    d2 = offsets(y2, l2, g, G, LAM_PARK); d1 = offsets(y1, l1, g[m1], G, LAM_PARK)
    e2 = offsets(y2, l2, gz, G * nz, LAM_ZONE, base=d2[g])
    e1 = offsets(y1, l1, gz[m1], G * nz, LAM_ZONE, base=d1[g][m1])
    return full, pc, nz, d1, d2, e1.reshape(G, nz), e2.reshape(G, nz)


def under_parks(balls, full, pc, nz, d1, d2, e1, e2, scheme, active):
    """P(single), P(2+) for every ball under every park in `active` -> two (n_balls x n_active) arrays."""
    p = full.predict_proba(balls[X])
    l2 = lg(p[:, 2]); l1 = lg(p[:, 1] / np.clip(1 - p[:, 2], 1e-6, None))
    z, _ = zones(balls, scheme)
    idx = np.array([pc[a] for a in active])
    q2 = sg(l2[:, None] + d2[idx][None, :] + e2[idx][:, z].T)
    q1 = (1 - q2) * sg(l1[:, None] + d1[idx][None, :] + e1[idx][:, z].T)
    p2 = sg(l2[:, None] + d2[idx][None, :])                       # park shift only, no zones
    p1 = (1 - p2) * sg(l1[:, None] + d1[idx][None, :])
    return q1, q2, p1, p2


def main(work, scheme='5x5', m_first='2025-03', m_last='2026-10'):
    b = pd.read_parquet(f'{work}/bip.parquet')
    b['y'] = b.tb.clip(0, 2)
    b['dt'] = pd.to_datetime(b.game_date).values.astype('datetime64[D]').astype(int)
    games = b.groupby(['game_pk', 'batter']).agg(game_date=('game_date', 'first'), park=('park', 'first')).reset_index()
    # hitters with no ball in play that day still need a row: take every (game, batter) seen in bip; the scoring
    # step merges on its own hitter-game list and gives missing rows the league ratio.
    use = b[(b.park != 'NEUTRAL')].dropna(subset=X).reset_index(drop=True)
    parks = sorted(use.park.unique())
    out = []
    for month in pd.period_range(m_first, m_last, freq='M'):
        m0, m1 = str(month.start_time.date()), str((month + 1).start_time.date())
        tgt = games[(games.game_date >= m0) & (games.game_date < m1) & (games.park != 'NEUTRAL')]
        if tgt.empty:
            continue
        active = sorted(use[use.game_date.str[:4] == m0[:4]].park.unique())
        tr = use[use.game_date < m0]
        model = park_model(tr, parks, scheme)
        hist = use[use.game_date < m1].sort_values(['batter', 'dt']).reset_index(drop=True)
        q1, q2, p1, p2 = under_parks(hist, *model, scheme, active)
        n1, n2 = q1.mean(1), q2.mean(1)                         # average active park = "neutral"
        T0 = pd.Timestamp(m0).to_datetime64().astype('datetime64[D]').astype(int)
        w = np.exp2((hist.dt.values - T0) / HL)
        W = np.column_stack([w, w * n1, w * n2])
        C1, C2, CW = np.cumsum(q1 * w[:, None], 0), np.cumsum(q2 * w[:, None], 0), np.cumsum(W, 0)
        # league-wide (generic) ratios per park, cumulated by date
        order = np.argsort(hist.dt.values, kind='stable'); dts = hist.dt.values[order]
        L1, L2, LW = np.cumsum(q1[order] * w[order, None], 0), np.cumsum(q2[order] * w[order, None], 0), np.cumsum(W[order], 0)
        bat, dt = hist.batter.values, hist.dt.values
        start = pd.Series(np.arange(len(hist))).groupby(bat).min()
        ai = {a: i for i, a in enumerate(active)}
        t = tgt.copy(); t['dt'] = pd.to_datetime(t.game_date).values.astype('datetime64[D]').astype(int)
        key = bat.astype(np.int64) * 100000 + dt
        pos = np.searchsorted(key, t.batter.values.astype(np.int64) * 100000 + t.dt.values, 'left') - 1
        lpos = np.searchsorted(dts, t.dt.values, 'left') - 1
        pk = t.park.map(ai).values
        rows = np.arange(len(t))
        has = (pos >= 0) & (bat[np.clip(pos, 0, None)] == t.batter.values)
        st = start.reindex(t.batter.values).fillna(-1).astype(int).values
        def seg(Cm, j):  # sum over this batter's balls up to pos
            v = Cm[np.clip(pos, 0, None), j] - np.where(st > 0, Cm[np.clip(st - 1, 0, None), j], 0)
            return np.where(has, v, 0.0)
        h1, h2 = seg(C1, pk), seg(C2, pk)
        hw, hn1, hn2 = seg(CW, np.zeros_like(pk)), seg(CW, np.ones_like(pk)), seg(CW, 2 * np.ones_like(pk))
        decay = np.exp2(-(t.dt.values - T0) / HL)
        neff = hw * decay
        lr1 = L1[lpos, pk] / LW[lpos, 1]; lr2 = L2[lpos, pk] / LW[lpos, 2]
        # one number per park (park shift, no zones), league ball mix: the plain park factor for comparison
        pw = w[order, None]
        P1 = np.cumsum(p1[order] * pw, 0)[lpos, pk] / np.cumsum(p1.mean(1)[order] * w[order])[lpos]
        P2 = np.cumsum(p2[order] * pw, 0)[lpos, pk] / np.cumsum(p2.mean(1)[order] * w[order])[lpos]
        t['r1_pk'], t['r2_pk'] = P1, P2
        r1 = np.where(hn1 > 0, h1 / np.where(hn1 > 0, hn1, 1), lr1)
        r2 = np.where(hn2 > 0, h2 / np.where(hn2 > 0, hn2, 1), lr2)
        t['neff'] = neff
        t['r1_lg'], t['r2_lg'] = lr1, lr2
        t['r1_h'] = (neff * r1 + K_SHRINK * lr1) / (neff + K_SHRINK)
        t['r2_h'] = (neff * r2 + K_SHRINK * lr2) / (neff + K_SHRINK)
        # hitter's share of hard fly balls to each sector, for display only
        out.append(t.drop(columns=['dt']))
        print(month, 'train balls %d | hitter-games %d | r2_h sd %.3f, r2_lg sd %.3f' % (
            len(tr), len(t), t.r2_h.std(), t.r2_lg.std()), flush=True)
    o = pd.concat(out, ignore_index=True)
    o.to_parquet(f'{work}/spray_park_{scheme}{"" if (m_first, m_last) == ("2025-03", "2026-10") else "_" + m_first[:4]}.parquet')
    # park x zone table from the last model, for the write-up
    full, pc, nz, d1, d2, e1, e2 = model
    np.savez(f'{work}/park_zone_{scheme}.npz', parks=np.array(parks), d1=d1, d2=d2, e1=e1, e2=e2)


if __name__ == '__main__':
    main(*sys.argv[1:5])
