"""Item 34: earlier families re-run at the INDIVIDUAL level. For each two-level split: per hitter gap (A minus B, net of
league), (1) every-season repeat count vs sign-flip null, (2) chronological: shrunk gap from 2022-24 vs raw 2025-26;
top-20 hitters by |shrunk| -> how many held direction; named list of those that held."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *; from indiv import names, flip; from nullcheck import null
pa = load()
P = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['year', 'game_pk', 'batter', 'stand', 'p_throws', 'pg', 'swing', 'whiff'])
P = P[P.swing == 1].copy(); P['pcls'] = np.select([P.pg.isin(HARD), P.pg.isin(BRK), P.pg.isin(OFF)], ['hard', 'brk', 'off'], None)
bip = pa[pa.launch_speed.notna()].copy()
pa['row'] = pa.cell.astype(str).str[:2]; pa['side'] = pa.cell.astype(str).str[3:]
pa['hrow'] = np.where(pa.pcls == 'hard', pa.row, None); pa['hside'] = np.where(pa.pcls == 'hard', pa.side, None)
pa['brow'] = np.where(pa.pcls == 'brk', pa.row, None); pa['bside'] = np.where(pa.pcls == 'brk', pa.side, None)
P['row'] = None
tests = [('up vs down, all pitches (xTB/PA)', pa, 'row', 'hi', 'lo', 'xtb', 40, .05),
         ('in vs away, all pitches (xTB/PA)', pa, 'side', 'in', 'aw', 'xtb', 40, .05),
         ('hard up vs hard down (xTB/PA)', pa, 'hrow', 'hi', 'lo', 'xtb', 30, .05),
         ('hard in vs hard away (xTB/PA)', pa, 'hside', 'in', 'aw', 'xtb', 30, .05),
         ('breaking middle-height vs low (hangers, xTB/PA)', pa, 'brow', 'md', 'lo', 'xtb', 20, .05),
         ('breaking in vs away (xTB/PA)', pa, 'bside', 'in', 'aw', 'xtb', 20, .05)]
def cell(d, col, A, B, y, minn):
    d = d[d[col].isin([A, B])].copy(); d['y'] = d[y].astype(float)
    grp = [col, 'stand', 'year'] + (['p_throws'] if col != 'p_throws' else [])
    d['r'] = d.y - d.groupby(grp).y.transform('mean'); return d
def gaps(d, col, A, B, by):
    c = d.groupby(by + [col]).r.agg(['mean', 'size']).unstack(col); c.columns = [f'{a}_{b}' for a, b in c.columns]; c = c.dropna()
    c['g'] = c[f'mean_{A}'] - c[f'mean_{B}']; c['w'] = 1 / (1 / c[f'size_{A}'] + 1 / c[f'size_{B}']); c['nmin'] = c[[f'size_{A}', f'size_{B}']].min(axis=1); return c
out = []; lines = []
for lab, d0, col, A, B, y, minn, big in tests:
    d = cell(d0, col, A, B, y, minn)
    c = gaps(d, col, A, B, ['batter', 'year']); c = c[c.nmin >= minn].reset_index(); c['key'] = c.batter
    (o_all, o4), (n_all, n4), (q_all, q4) = null(c, 'key', big, reps=150)
    tr = d[d.year <= 2024]; te = d[d.year >= 2025]
    a = gaps(tr[tr.game_pk % 2 == 1], col, A, B, ['batter']); b = gaps(tr[tr.game_pk % 2 == 0], col, A, B, ['batter'])
    m = a.join(b, rsuffix='b').dropna(); m = m[(m.nmin >= minn) & (m.nminb >= minn)]
    t2 = max(np.cov(m.g, m.gb)[0, 1], 0); sig2 = tr.r.var()
    T = gaps(tr, col, A, B, ['batter']); T = T[T.nmin >= 2 * minn]; T['post'] = T.g * t2 / (t2 + sig2 / T.w)
    E = gaps(te, col, A, B, ['batter']); E = E[E.nmin >= minn]
    J = T[['g', 'post']].join(E[['g', 'nmin']], rsuffix='_te', how='inner')
    r = np.corrcoef(J.post, J.g_te)[0, 1] if t2 > 0 else np.nan
    top = J.reindex(J.post.abs().sort_values(ascending=False).index).head(20) if t2 > 0 else J.reindex(J.g.abs().sort_values(ascending=False).index).head(20)
    ref = top.post if t2 > 0 else top.g
    top['held'] = np.sign(ref) == np.sign(top.g_te)
    held = top[top.held]; held['name'] = held.index.map(names).map(flip)
    row = dict(test=lab, every_season=o_all, null=round(n_all, 1), null95=q_all, every4=o4, null4=round(n4, 1), tau=np.sqrt(t2), split_r=round(np.corrcoef(m.g, m.gb)[0, 1], 3), oos_r=round(r, 3), top20_held=int(top.held.sum()), hitters_oos=len(J))
    out.append(row); print(row, flush=True)
    lines.append(f'\n## {lab}\nheld 22-24 -> 25-26 (top-20 by shrunk size): ' + ', '.join(f'{n} ({gt:+.3f} -> {ge:+.3f})' for n, gt, ge in zip(held.name, held.g, held.g_te)))
R = pd.DataFrame(out); print(R.to_string())
open('/mnt/project-files/edge_hunt/indiv_location.md', 'w').write('# Per-hitter location splits (item 36)\n\n' + R.to_markdown(index=False) + '\n' + '\n'.join(lines) + '\n')
