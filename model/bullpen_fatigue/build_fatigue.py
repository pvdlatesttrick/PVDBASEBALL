"""Bullpen fatigue features, one row per (defending team, date), built ONLY from games dated before that date.

DATA RULE (rebuild CLAUDE.md rule 1):
  - Built from: relief appearances on days d-1 .. d-30 (strictly before the game date d). Nothing from day d,
    so game 2 of a doubleheader does not see game 1.
  - Keyed on: the OPPOSING (defending) team's relievers. A reliever is any pitcher who is not the true starter of
    that half-inning side, where the true starter = first pitcher by (at_bat_number, pitch_number) ascending.
    Raw Statcast parquet is stored NEWEST PITCH FIRST, so we sort before any groupby-first.
  - Reliever quality (for the "who's left" feature) uses that reliever's PAs before d only.
  - Starter depth keys on the true starter of the game being predicted (known pre-game as the probable)
    and uses his starts before d only.

Features (team T defending on date d):
  pit1      relief pitches thrown by T on d-1 (0 if off day)
  pit3      relief pitches thrown d-1..d-3
  b2b       relievers who pitched on both d-1 and d-2
  hl_out    of T's top-4 high-leverage relievers (most late/close appearances in d-30..d-1), how many are
            'unavailable': pitched d-1 and d-2, or threw >=25 pitches on d-1, or pitched 3 of d-1..d-3
  tired_sh  share of T's last-30-day relief PAs that were thrown by relievers now unavailable (same rule)
  dq        usage-weighted TB/PA allowed (shrunk) of AVAILABLE relievers minus that of the full pen.
            Positive = the arms left are worse than the pen's usual mix.
  st_bf     true starter's mean batters faced per start before d (shrunk to league), for relief exposure.

Usage:  python build_fatigue.py <statcast dir> <out.parquet>   (reads statcast_{2023..2026}.parquet if present)
"""
import sys, os, glob, numpy as np, pandas as pd

TBM = {'single': 1, 'double': 2, 'triple': 3, 'home_run': 4}
NOTPA = {'truncated_pa', 'caught_stealing_2b', 'caught_stealing_3b', 'caught_stealing_home', 'pickoff_1b',
         'pickoff_2b', 'pickoff_3b', 'pickoff_caught_stealing_2b', 'pickoff_caught_stealing_3b',
         'pickoff_caught_stealing_home', 'stolen_base_2b', 'stolen_base_3b', 'stolen_base_home', 'wild_pitch',
         'passed_ball', 'game_advisory', 'other_advance'}
COLS = ['game_date', 'game_pk', 'at_bat_number', 'pitch_number', 'inning', 'inning_topbot', 'home_team',
        'away_team', 'pitcher', 'batter', 'events', 'bat_score_diff', 'game_type', 'estimated_woba_using_speedangle',
        'woba_value', 'woba_denom']


def load(path):
    d = pd.read_parquet(path, columns=COLS)
    d = d[d.game_type.isin(['R', 'F', 'D', 'L', 'W'])]      # regular season + postseason
    d = d.sort_values(['game_pk', 'at_bat_number', 'pitch_number']).reset_index(drop=True)   # oldest first
    d['gd'] = pd.to_datetime(d.game_date).dt.normalize()
    d['dfn'] = np.where(d.inning_topbot == 'Top', d.home_team, d.away_team)
    st = d.groupby(['game_pk', 'inning_topbot']).pitcher.first().rename('st')
    d = d.join(st, on=['game_pk', 'inning_topbot'])
    d['rel'] = d.pitcher != d.st
    return d


def pa_table(d):
    p = d[d.events.notna() & ~d.events.isin(NOTPA)].copy()
    p['tb'] = p.events.map(TBM).fillna(0.0)
    return p


def build(D):
    D = D.copy()
    # ---- relief appearances: one row per (team, date, pitcher) --------------------------------------
    R = D[D.rel]
    app = R.groupby(['dfn', 'gd', 'game_pk', 'pitcher']).agg(
        pitches=('pitch_number', 'size'), inn=('inning', 'first'), diff=('bat_score_diff', 'first')).reset_index()
    app['hl'] = ((app.inn >= 7) & (app['diff'].abs() <= 2)).astype(int)
    app = app.groupby(['dfn', 'gd', 'pitcher']).agg(pitches=('pitches', 'sum'), hl=('hl', 'max'),
                                                     n=('game_pk', 'size')).reset_index()
    P = pa_table(D)
    rpa = P[P.rel].groupby(['dfn', 'gd', 'pitcher']).agg(pa=('tb', 'size')).reset_index()
    app = app.merge(rpa, on=['dfn', 'gd', 'pitcher'], how='left').fillna({'pa': 0})
    app['dn'] = app.gd.values.astype('datetime64[D]').astype(int)

    # ---- per-pitcher prior TB/PA allowed (all roles), cumulative by date, strictly before d ----------
    pq = P.groupby(['pitcher', 'gd']).agg(tb=('tb', 'sum'), pa=('tb', 'size')).reset_index().sort_values(['pitcher', 'gd'])
    pq['ctb'] = pq.groupby('pitcher').tb.cumsum() - pq.tb
    pq['cpa'] = pq.groupby('pitcher').pa.cumsum() - pq.pa
    LG = P.tb.mean(); K = 150.0
    pq['q'] = (pq.ctb + K * LG) / (pq.cpa + K)
    pq['dn'] = pq.gd.values.astype('datetime64[D]').astype(int)
    PQ = {p: (g.dn.values, g.q.values, g.ctb.values + g.tb.values, g.cpa.values + g.pa.values) for p, g in pq.groupby('pitcher')}

    def qual(p, dn):
        a = PQ.get(p)
        if a is None: return LG
        dns, q, ctb, cpa = a
        i = np.searchsorted(dns, dn) - 1          # last date strictly before dn
        if i < 0: return LG
        return (ctb[i] + K * LG) / (cpa[i] + K)

    # ---- starter depth: batters faced per start, prior starts only ---------------------------------
    sbf = P[~P.rel].groupby(['st', 'game_pk', 'gd']).size().rename('bf').reset_index().sort_values(['st', 'gd'])
    LBF = sbf.bf.mean(); KB = 5.0
    sbf['cb'] = sbf.groupby('st').bf.cumsum() - sbf.bf; sbf['cn'] = sbf.groupby('st').cumcount()
    sbf['st_bf'] = (sbf.cb + KB * LBF) / (sbf.cn + KB)
    starters = sbf[['game_pk', 'st', 'st_bf']]

    # ---- team-date grid: every (team, date) the team plays --------------------------------------------
    games = D.groupby(['game_pk', 'dfn']).gd.first().reset_index()
    out = []
    A = {t: g for t, g in app.groupby('dfn')}
    for (t, gd), _ in games.groupby(['dfn', 'gd']):
        dn = np.datetime64(gd, 'D').astype(int)
        g = A.get(t)
        if g is None:
            out.append((t, gd, 0, 0, 0, 0, 0.0, 0.0)); continue
        w30 = g[(g.dn < dn) & (g.dn >= dn - 30)]
        d1 = w30[w30.dn == dn - 1]; d2 = w30[w30.dn == dn - 2]; d3 = w30[w30.dn >= dn - 3]
        pit1 = d1.pitches.sum(); pit3 = d3.pitches.sum()
        s1 = set(d1.pitcher); s2 = set(d2.pitcher)
        b2b = len(s1 & s2)
        c3 = d3.groupby('pitcher').size()
        heavy = set(d1[d1.pitches >= 25].pitcher)
        unav = (s1 & s2) | heavy | set(c3[c3 >= 3].index)
        use = w30.groupby('pitcher').agg(hl=('hl', 'sum'), n=('n', 'sum'), pa=('pa', 'sum'))
        top = use.sort_values(['hl', 'n'], ascending=False).head(4).index
        hl_out = sum(p in unav for p in top)
        tot = use.pa.sum()
        tired = use.loc[use.index.isin(unav), 'pa'].sum() / tot if tot > 0 else 0.0
        if tot > 0:
            qv = np.array([qual(p, dn) for p in use.index]); wv = use.pa.values.astype(float)
            av = ~use.index.isin(unav)
            full = (qv * wv).sum() / wv.sum()
            left = (qv[av] * wv[av]).sum() / wv[av].sum() if wv[av].sum() > 0 else full
            dq = left - full
        else:
            dq = 0.0
        out.append((t, gd, pit1, pit3, b2b, hl_out, tired, dq))
    F = pd.DataFrame(out, columns=['dfn', 'gd', 'pit1', 'pit3', 'b2b', 'hl_out', 'tired_sh', 'dq'])
    G = games.merge(F, on=['dfn', 'gd'], how='left')
    # attach the true starter of the side this team is defending
    side = D.groupby(['game_pk', 'dfn']).st.first().reset_index()
    G = G.merge(side, on=['game_pk', 'dfn'], how='left').merge(starters, on=['game_pk', 'st'], how='left')
    G['st_bf'] = G.st_bf.fillna(LBF)
    return G


if __name__ == '__main__':
    src, dst = sys.argv[1], sys.argv[2]
    files = sorted(glob.glob(os.path.join(src, '**', 'statcast_20[0-9][0-9].parquet'), recursive=True))
    print('reading', files)
    D = pd.concat([load(f) for f in files], ignore_index=True)
    G = build(D)
    G.to_parquet(dst)
    print(G.describe().T.to_string())
