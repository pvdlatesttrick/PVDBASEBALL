"""Daily player-level edge scan for the over-1.5 TB model.

Each run:
  1. Re-fits shrunk hitter heat maps (pitch class x 3x3 location) and contact platoon splits on all Statcast data.
     Shrinkage strength comes from an odd/even game split (signal variance = covariance of the two halves).
  2. Out-of-sample flag per hitter cell: fit on 2024-25 only, check the same cell in 2026.
  3. Rotates through teams: for one lineup, ranks every hitter x 2026 starter matchup by the heat-map matchup
     score and explains the cell driving it ("X punishes hard stuff up-and-away; Y throws it there 31%").
  4. Spotlights league-wide hitter cells that held out of sample and haven't been reported yet.
Writes reports/<date>.md and appends ledger.csv (every reported item, so the hit count is tracked over time).
Usage: python3 scan.py [TEAM]
"""
import pandas as pd, numpy as np, json, os, sys, datetime as dt, warnings
warnings.filterwarnings('ignore')
from lib import *
ROOT = '/mnt/project-files/edge_hunt'
os.makedirs(f'{ROOT}/reports', exist_ok=True)
STATE = f'{ROOT}/state.json'
st = json.load(open(STATE)) if os.path.exists(STATE) else {'run': 0, 'reported': []}
TB_PER_GAME_TO_PP = 28.0   # d P(TB>=2) / d E[TB per game] from the Mbase formula (12-07 calibration; empirical 25, CI 2..51)
ST_PA = 2.6                # avg PAs vs the starter

pa = load()
pa['pgcell'] = np.where(pa.pcls.notna() & pa.cell.notna(), pa.pcls + ':' + pa.cell, None)
pa['hcell'] = np.where(pa.pgcell.notna(), pa.pgcell.astype(str) + ':' + pa.p_throws.astype(str), None)   # hitter map split by pitcher hand (12-07: beat pooled 4/4 seasons)
names = pd.read_parquet(f'{CACHE}/batter_names.parquet').set_index('batter').name.to_dict()
pnames = pa.drop_duplicates('pitcher').set_index('pitcher').player_name.to_dict()
nm = lambda b: names.get(b, f'id{b}'); pn = lambda p: pnames.get(p, f'id{p}')
def flip(n):
    return ' '.join(n.split(', ')[::-1]) if ', ' in n else n
CLS = {'hard': 'hard stuff (4-seam/sinker/cutter)', 'brk': 'breaking balls', 'off': 'changeups/splitters'}
VZ = {'lo': 'down', 'md': 'middle-height', 'hi': 'up'}; HZ = {'in': 'in', 'md': 'over the middle', 'aw': 'away'}
def say(cell):
    c, l = cell.split(':')[:2]; v, h = l.split('-')
    return f"{CLS[c]} {VZ[v]} and {HZ[h]}" if h != 'md' else f"{CLS[c]} {VZ[v]} over the middle"

F = 'hcell'
odd = pa.game_pk % 2 == 1
t2, r_oe, _ = tau2(effects(pa[odd], F), effects(pa[~odd], F), F)
ALL = shrink(effects(pa, F), t2)
# out-of-sample: fit 2024-25, check 2026
trn = pa[pa.year < 2026]; o2 = trn.game_pk % 2 == 1
t2a, _, _ = tau2(effects(trn[o2], F), effects(trn[~o2], F), F)
A = shrink(effects(trn, F), t2a); B = effects(pa[pa.year == 2026], F)
V = A.merge(B, on=['batter', F], suffixes=('', '_26'))
V['z26'] = V.e_26 / V.se_26
V['held'] = (np.sign(V.post) == np.sign(V.e_26)) & (V.z26.abs() >= 1.0) & (V.n_26 >= 20)
ALL = ALL.merge(V[['batter', F, 'post', 'n_26', 'e_26', 'z26', 'held']].rename(columns={'post': 'post_2425'}),
                on=['batter', F], how='left')
# chance rate for 'held': among cells with tiny 2024-25 signal, how often does |z26|>=1 with matching sign happen?
cand = V[(V.n >= 40) & (V.n_26 >= 20)]
big = cand[cand.post.abs() >= cand.post.abs().quantile(0.9)]
chance = ((cand.z26.abs() >= 1).mean()) / 2
held_rate = big.held.mean()

# contact platoon split (not in the base model's quality|BIP term)
bip = pa[pa.launch_speed.notna() & (pa.k == 0) & (pa.bb == 0)]
o3 = bip.game_pk % 2 == 1
t2p, _, _ = tau2(effects(bip[o3], 'p_throws'), effects(bip[~o3], 'p_throws'), 'p_throws')
PL = shrink(effects(bip, 'p_throws'), t2p)

# pitcher usage, 2026, vs each batter side
pit = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['pitcher', 'year', 'stand', 'pg', 'cell', 'vs_st', 'game_pk', 'p_throws'])
pit = pit[pit.year == 2026]
pit['pcls'] = np.select([pit.pg.isin(HARD), pit.pg.isin(BRK), pit.pg.isin(OFF)], ['hard', 'brk', 'off'], None)
pit[F] = np.where(pit.pcls.notna() & pit.cell.notna(), pit.pcls + ':' + pit.cell + ':' + pit.p_throws, None)
pit = pit[pit[F].notna()]
starts = pd.read_parquet(f'{CACHE}/starters.parquet'); starts = starts[starts.year == 2026].st.value_counts()
SP = starts[starts >= 10].index
n = pit.groupby(['pitcher', 'stand']).size()
U = pit[pit.pitcher.isin(SP)].groupby(['pitcher', 'stand'])[F].value_counts(normalize=True).rename('u').reset_index()
U = U[U.set_index(['pitcher', 'stand']).index.map(n) >= 300]
lg = pit.groupby('stand')[F].value_counts(normalize=True).rename('ul').reset_index()
U = U.merge(lg, on=['stand', F]); U['lift'] = U.u - U.ul
pthrow = pa[pa.year == 2026].drop_duplicates('pitcher').set_index('pitcher').p_throws

# team rotation
p26 = pa[pa.year == 2026]
teams = sorted(p26.bat_team.unique())
team = sys.argv[1] if len(sys.argv) > 1 else teams[st['run'] % len(teams)]
tp = p26[p26.bat_team == team].groupby('batter').agg(n=('xtb', 'size'), stand=('stand', lambda s: s.mode().iloc[0]))
regs = tp[tp.n >= 250]
rows = []
for b, r in regs.iterrows():
    stands = ['L', 'R'] if (p26[p26.batter == b].stand.nunique() > 1) else [r.stand]
    hb = ALL[ALL.batter == b]
    for sd in stands:
        m = U[U.stand == sd].merge(hb, on=F)
        if m.empty: continue
        m['c'] = m.lift * m.post
        s = m.groupby('pitcher').c.sum()
        for p, sv in s.items():
            if len(stands) > 1 and ((sd == 'L') != (pthrow.get(p) == 'R')): continue   # switch hitter side
            mm = m[m.pitcher == p].sort_values('c', ascending=(sv < 0)).iloc[0]
            plat = PL[(PL.batter == b) & (PL.p_throws == pthrow.get(p))]
            rows.append(dict(batter=b, hitter=flip(nm(b)), pitcher=p, pname=flip(pn(p)), hand=pthrow.get(p), stand=sd,
                             s=sv, pp=sv * ST_PA * TB_PER_GAME_TO_PP, cell=mm[F], u=mm.u, ul=mm.ul, n=mm.n,
                             e=mm.e, post=mm.post, held=mm.held, n26=mm.n_26, e26=mm.e_26,
                             plat=plat.post.iloc[0] if len(plat) else np.nan))
M = pd.DataFrame(rows)
M['pp_plat'] = M.plat.fillna(0) * 0.68 * ST_PA * TB_PER_GAME_TO_PP   # ~68% of PAs end in contact
today = dt.date.today().isoformat()
out = [f"# Player edge scan, {today} (run {st['run'] + 1}), lineup: {team}", '',
       f"Heat-map family: true player-to-player spread sd {np.sqrt(max(t2, 0)):.3f} xTB per PA (odd/even split r={r_oe:.2f}). "
       f"Out of sample, the top-10% 2024-25 cells held in 2026 {held_rate:.0%} of the time vs ~{chance:.0%} by chance.", '']
def line(r):
    tag = 'VALIDATED (held in 2026)' if r.held is True else ('hunch (did not hold in 2026)' if r.held is False else 'hunch (no 2026 check)')
    t = (f"- **{r.hitter} vs {r.pname}** ({r.hand}HP): about {r.pp:+.1f}pp on P(TB>=2) from the heat map. "
         f"Driver: {say(r.cell)}. {r.pname.split()[-1]} {'throws there' if r.u >= r.ul else 'stays away from there, only'} {r.u:.0%} vs {r.stand}HB (league {r.ul:.0%}); "
         f"{r.hitter.replace(' Jr.', '').split()[-1]} does {r.e:+.2f} xTB per PA there vs his own norm on {r.n:.0f} PAs, shrunk to {r.post:+.2f}. [{tag}")
    if r.n26 == r.n26: t += f"; 2026 alone {r.e26:+.2f} on {r.n26:.0f} PAs"
    t += ']'
    return t
if len(M):
    out += ['## Best matchups for this lineup (vs 2026 starters with 10+ starts)']
    out += [line(r) for r in M.sort_values('pp', ascending=False).drop_duplicates('batter').head(6).itertuples()]
    out += ['', '## Matchups to avoid']
    out += [line(r) for r in M.sort_values('pp').drop_duplicates('batter').head(4).itertuples()]
# spotlight: biggest validated cells league-wide among 2026 regulars, not yet reported
reg26 = p26.batter.value_counts(); reg26 = reg26[reg26 >= 250].index
sp = ALL[ALL.batter.isin(reg26) & (ALL.held == True) & (ALL.n >= 40)].copy()
sp['key'] = sp.batter.astype(str) + '|' + sp[F]
sp = sp[~sp.key.isin(st['reported'])]; sp = sp.loc[sp.post.abs().sort_values(ascending=False).index].head(3)
out += ['', '## Heat-map spotlight (held out of sample, new this run)']
for r in sp.itertuples():
    who = flip(nm(r.batter)); sd0 = p26[p26.batter == r.batter].stand.mode().iloc[0]
    best = U[(U[F] == r.hcell) & (U.stand == sd0)].sort_values('u', ascending=False).head(3)
    ex = ', '.join(f"{flip(pn(p)).split()[-1]} {u:.0%}" for p, u in zip(best.pitcher, best.u))
    out.append(f"- **{who}**: {say(r.hcell)} vs {r.hcell[-1]}HP {r.post:+.2f} xTB per PA shrunk (raw {r.e:+.2f} on {r.n:.0f} PAs; "
               f"2024-25 said {r.post_2425:+.2f}, 2026 alone {r.e_26:+.2f} on {r.n_26:.0f}). Starters who live there most vs {sd0}HB: {ex}.")
st['reported'] += list(sp.key)
# platoon contact spotlight
pl = PL[PL.batter.isin(reg26) & (PL.n >= 80)]; pl = pl.loc[pl.post.abs().sort_values(ascending=False).index]
pl = pl[~(pl.batter.astype(str) + '|pl').isin(st['reported'])].drop_duplicates('batter').head(2)
out += ['', '## Contact platoon split spotlight (quality on contact is not platoon-split in the base model)']
for r in pl.itertuples():
    out.append(f"- **{flip(nm(r.batter))}** on contact vs {r.p_throws}HP: {r.post:+.3f} xSLG per ball in play vs his other side "
               f"(raw {r.e:+.3f}, {r.n:.0f} BIP vs {r.p_throws}HP).")
st['reported'] += list(pl.batter.astype(str) + '|pl')

# spin-weak hunch (12-07): hitters with a big breaking-ball whiff gap vs starters who throw 40%+ breaking balls to that side
_pw = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['batter', 'pitcher', 'year', 'stand', 'pg', 'swing', 'whiff'])
_pw['brk'] = _pw.pg.isin(BRK); _sw = _pw[_pw.swing == 1]
_g = _sw.groupby(['batter', 'brk']).whiff.agg(['sum', 'size']).unstack(); _g.columns = ['wo', 'wb', 'no', 'nb']; _g = _g.dropna()
_g['gap'] = _g.wb / _g.nb - _g.wo / _g.no; _lg = _g.gap.mean(); _g['gs'] = _lg + (_g.gap - _lg) * _g.nb / (_g.nb + 150)
_reg = p26.batter.value_counts(); _g = _g[_g.index.isin(_reg[_reg >= 250].index)]; _g['pct'] = _g.gs.rank(pct=True)
_q = _pw[(_pw.year == 2026) & _pw.pg.notna() & _pw.pitcher.isin(SP)].groupby(['pitcher', 'stand']).agg(b=('brk', 'mean'), n=('brk', 'size'))
_q = _q[_q.n >= 300].reset_index()
sl = []
for b_, r_ in regs.iterrows():
    if b_ in _g.index and _g.loc[b_, 'pct'] >= 0.85:
        top = _q[_q.stand == r_.stand].sort_values('b', ascending=False).head(4)
        sl.append(f"- **{flip(nm(b_))}**: breaking-ball whiff gap {100*_g.loc[b_,'gs']:+.0f} pts vs his other pitches (worse than {100*_g.loc[b_,'pct']:.0f}% of regulars). "
                  f"Spin-heaviest starters to his side: " + ', '.join(f"{flip(pn(p)).split()[-1]} {u:.0%}" for p, u in zip(top.pitcher, top.b)) + ". [hunch: spin override not validated on outcomes]")
out += ['', '## Spin-weak hitters (hunch)'] + (sl or ['- none in this lineup'])
# validated per-hitter split profiles (item 34/35, 12-08): pitch-class damage + platoon on contact, shrunk, held 22-24 -> 25-26
_P = pd.read_parquet(f'{ROOT}/profiles.parquet')
_P = _P[_P.batter.isin(regs.index) & (_P.kind == 'xtb') & (_P.held == True) & (_P.post.abs() >= 0.03)]
_P = _P.sort_values('post', key=abs, ascending=False).groupby('batter').head(3)   # top 3 per hitter
_mix = _pw[(_pw.year == 2026) & _pw.pg.notna() & _pw.pitcher.isin(SP)].assign(cls=lambda d: np.select([d.pg.isin(HARD), d.pg.isin(BRK), d.pg.isin(OFF)], ['hard', 'brk', 'off'], 'oth'))
_mix = _mix.groupby(['pitcher', 'stand']).cls.value_counts(normalize=True).unstack(fill_value=0); _mix = _mix[_mix.sum(axis=1) > 0]
_zp = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['pitcher', 'year', 'stand', 'pg', 'cell'])
_zp = _zp[(_zp.year == 2026) & _zp.cell.notna() & _zp.pitcher.isin(SP)].copy(); _zp['row'] = _zp.cell.astype(str).str[:2]; _zp['side'] = _zp.cell.astype(str).str[3:]
_RW = {'hi': 'up', 'md': 'middle height', 'lo': 'down', 'in': 'inside', 'aw': 'away'}
_LOC = {'row': ('row', lambda z: z.row.isin(['hi', 'lo']), lambda a: f"pitches {_RW[a]}"),
        'side': ('side', lambda z: z.side.isin(['in', 'aw']), lambda a: f"pitches {_RW[a]}"),
        'hrow': ('row', lambda z: z.pg.isin(HARD) & z.row.isin(['hi', 'lo']), lambda a: f"fastballs {_RW[a]}"),
        'hside': ('side', lambda z: z.pg.isin(HARD) & z.side.isin(['in', 'aw']), lambda a: f"fastballs {_RW[a]}"),
        'brow': ('row', lambda z: z.pg.isin(BRK) & z.row.isin(['md', 'lo']), lambda a: f"breaking balls {_RW[a]}"),
        'bside': ('side', lambda z: z.pg.isin(BRK) & z.side.isin(['in', 'aw']), lambda a: f"breaking balls {_RW[a]}")}
_word = {'brk': 'breaking balls', 'off': 'changeups/splitters', 'hard': 'fastballs'}
pl_lines = []
for r in _P.sort_values('post', key=abs, ascending=False).itertuples():
    who = flip(nm(r.batter)); sd0 = regs.loc[r.batter, 'stand']
    if r.A == 'R':
        side = 'RHP' if r.post > 0 else 'LHP'
        pl_lines.append(f"- **{who}**: hits the ball harder on contact vs {side} by {abs(r.post):.3f} xSLG per BIP beyond his platoon norm (shrunk; held 22-24 -> 25-26).")
        continue
    if r.col in _LOC:
        f, zsel, desc = _LOC[r.col]; better, worse = (r.A, r.B) if r.post > 0 else (r.B, r.A)
        zz = _zp[(_zp.stand == sd0)]; zz = zz[zsel(zz)]
        zz = zz.assign(hit=zz[f] == better).groupby('pitcher').hit.mean().sort_values(ascending=False).head(3)
        pl_lines.append(f"- **{who}**: {desc(better)} beats {desc(worse)} by {abs(r.post):.3f} xTB per PA beyond league norm (shrunk; held 22-24 -> 25-26). "
                        f"Starters who live most at {desc(better)} vs {sd0}HB: " + ', '.join(f"{flip(pn(p)).split()[-1]} {u:.0%}" for p, u in zz.items()) + '.')
        continue
    mx = _mix.xs(sd0, level='stand')[r.A].sort_values(ascending=False).head(3)
    good = 'better' if r.post > 0 else 'worse'
    pl_lines.append(f"- **{who}**: {good} vs {_word[r.A]} than vs fastballs by {abs(r.post):.3f} xTB per PA (shrunk; held 22-24 -> 25-26). "
                    f"Starters heaviest in {_word[r.A]} to {sd0}HB: " + ', '.join(f"{flip(pn(p)).split()[-1]} {u:.0%}" for p, u in mx.items()) + '.')
out += ['', '## Validated player profiles (pitch type, location and platoon; held out of sample)'] + (pl_lines or ['- none in this lineup'])
out += ['', 'Approximate pp conversion: score x 2.6 starter PAs x 28pp per extra expected TB (calibrated 12-07). Not yet in production; matchup score '
        'family checked chronologically on xTB per PA (1.0 = fully real): 2023 1.4, 2024 1.0, 2025 0.7, 2026 1.7, all CIs above 0. '
        'On 2025 TB>=2 games vs Mbase: slope 0.7 (CI -0.1..1.6) and top-500 -2.2pp / top-1000 -1.2pp when added blanket (CIs cross 0). '
        'So: real but small; use as per-player color, not a board-wide adjustment yet.']
txt = '\n'.join(out)
open(f'{ROOT}/reports/{today}-{team}.md', 'w').write(txt)
led = M.assign(date=today, team=team)[['date', 'team', 'batter', 'hitter', 'pitcher', 'pname', 'cell', 'pp', 'held']] if len(M) else pd.DataFrame()
if len(led):
    led.to_csv(f'{ROOT}/ledger.csv', mode='a', header=not os.path.exists(f'{ROOT}/ledger.csv'), index=False)
st['run'] += 1; st['last_team'] = team
json.dump(st, open(STATE, 'w'))
print(txt)
