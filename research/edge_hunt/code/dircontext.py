"""Per-hitter batted-ball DIRECTION context (PVD: keep direction at player/matchup level even though it doesn't lift
top picks in aggregate). For each hitter: how much direction is worth (shrunk), which parks fit his spray pattern,
and which defenses (team OAA at the positions his balls go to) he can exploit.
Inputs: Statcast BIP 2022-26 (direction value), 2025-26 (parks, current dims), Savant OAA leaderboard 2026 (defense).
Output: direction_context.md + direction_chips.parquet (batter x park, batter x opp team)."""
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from lib import *
OUT = '/mnt/project-files/edge_hunt'
pa = load()
b = pa[(pa.k == 0) & (pa.bb == 0) & pa.launch_speed.notna() & pa.launch_angle.notna() & pa.hc_x.notna()].copy()
b['x2'] = (b.tb >= 2).astype(float)
ang = np.degrees(np.arctan2(b.hc_x - 125.42, 198.27 - b.hc_y)); b['pull'] = np.where(b.stand == 'R', -ang, ang)
b['cd'] = np.digitize(b.pull, [-27, -9, 9, 27])                       # 0 oppo line .. 4 pull line
b['tr'] = np.select([b.launch_angle < 10, b.launch_angle < 25, b.launch_angle < 50], ['gb', 'ld', 'fb'], 'pu')
b['ce'] = np.digitize(b.launch_speed, np.arange(40, 125, 3)); b['cl'] = np.digitize(b.launch_angle, np.arange(-60, 80, 4))
gA = b.groupby(['ce', 'cl']).x2.mean(); gB = b.groupby(['ce', 'cl', 'cd']).x2.agg(['mean', 'size'])
b['gA'] = b.set_index(['ce', 'cl']).index.map(gA).astype(float)
mB = np.nan_to_num(b.set_index(['ce', 'cl', 'cd']).index.map(gB['mean']).astype(float)); nB = np.nan_to_num(b.set_index(['ce', 'cl', 'cd']).index.map(gB['size']).astype(float))
w = nB / (nB + 20); b['gB'] = np.where(nB > 0, w * mB + (1 - w) * b.gA, b.gA); b['dg'] = b.gB - b.gA
# 1) direction value per hitter (shrunk, odd/even signal variance)
odd = b.game_pk % 2 == 1
a = b[odd].groupby('batter').dg.agg(['mean', 'size']); c = b[~odd].groupby('batter').dg.agg(['mean', 'size'])
m = a.join(c, lsuffix='a', rsuffix='c').dropna(); m = m[(m.sizea >= 50) & (m.sizec >= 50)]
t2 = np.cov(m.meana, m.meanc)[0, 1]; s2 = b.dg.var()
H = b.groupby('batter').agg(n=('dg', 'size'), dg=('dg', 'mean'), stand=('stand', lambda s: s.mode().iloc[0]))
H['dir_val'] = H.dg * t2 / (t2 + s2 / H.n)
air = b[b.tr.isin(['ld', 'fb'])]
H['pull_air'] = (b.cd >= 3).where(b.tr.isin(['ld', 'fb'])).groupby(b.batter).mean()   # pulled air as share of air balls
H['pull_air_bip'] = ((b.cd >= 3) & b.tr.isin(['ld', 'fb'])).groupby(b.batter).mean()
H['oppo_air'] = (b.cd <= 1).where(b.tr.isin(['ld', 'fb'])).groupby(b.batter).mean()
H['pull_gb'] = (b.cd >= 3).where(b.tr == 'gb').groupby(b.batter).mean()
lg_pull_air_bip = ((b.cd >= 3) & b.tr.isin(['ld', 'fb'])).mean()
# 2) park fit: park x stand x direction x trajectory 2+ rate vs league, 2025-26 (current dims), shrunk
r = b[b.year >= 2025]
lg = r.groupby(['stand', 'cd', 'tr']).x2.mean().rename('lg')
pk = r.groupby(['home_team', 'stand', 'cd', 'tr']).x2.agg(['mean', 'size']).join(lg, on=['stand', 'cd', 'tr'])
pk['pf'] = (pk['mean'] - pk.lg) * pk['size'] / (pk['size'] + 150)
mix = b[b.year >= 2023].groupby(['batter', 'stand', 'cd', 'tr']).size().rename('k').reset_index()
mix['sh'] = mix.k / mix.groupby('batter').k.transform('sum')
pkr = pk.reset_index()[['home_team', 'stand', 'cd', 'tr', 'pf']]
PF = mix.merge(pkr, on=['stand', 'cd', 'tr'])
PF['c'] = PF.sh * PF.pf
PF = PF.groupby(['batter', 'home_team']).c.sum().rename('park_gain').reset_index()       # 2+ bases per BIP vs avg park
# how much of a hitter's park gain comes from his own direction mix vs the park's general level
gen = mix.assign(sh=1).groupby(['stand', 'cd', 'tr']).size()   # placeholder not used
lgmix = b[b.year >= 2023].groupby(['stand', 'cd', 'tr']).size().rename('k').reset_index()
lgmix['sh'] = lgmix.k / lgmix.groupby('stand').k.transform('sum')
PG = lgmix.merge(pkr, on=['stand', 'cd', 'tr']); PG['c'] = PG.sh * PG.pf
PG = PG.groupby(['stand', 'home_team']).c.sum().rename('park_avg_gain').reset_index()
PF = PF.join(H.stand, on='batter').merge(PG, on=['stand', 'home_team']); PF['fit'] = PF.park_gain - PF.park_avg_gain
# 3) defense: 2026 OAA by team x position, exposure by where his balls go
o = pd.read_parquet('/mnt/user-data/uploads/baseball-model/data/lb_oaa.parquet')
o = o[(o.year == 2026) & (o.display_team_name != '---')]
TEAM = {'Nationals': 'WSH', 'Red Sox': 'BOS', 'Brewers': 'MIL', 'Angels': 'LAA', 'Braves': 'ATL', 'Mets': 'NYM', 'Astros': 'HOU',
        'Marlins': 'MIA', 'Cardinals': 'STL', 'Blue Jays': 'TOR', 'Cubs': 'CHC', 'White Sox': 'CWS', 'Reds': 'CIN', 'Dodgers': 'LAD',
        'Athletics': 'ATH', 'Padres': 'SD', 'Phillies': 'PHI', 'Guardians': 'CLE', 'Twins': 'MIN', 'Tigers': 'DET', 'Rays': 'TB',
        'Yankees': 'NYY', 'D-backs': 'AZ', 'Rockies': 'COL', 'Giants': 'SF', 'Orioles': 'BAL', 'Mariners': 'SEA', 'Pirates': 'PIT',
        'Rangers': 'TEX', 'Royals': 'KC'}
o['team'] = o.display_team_name.map(TEAM)
D = o.groupby(['team', 'primary_pos_formatted']).outs_above_average.sum().unstack().fillna(0)
Drank = D.rank()          # 1 = worst
def zones(stand):         # direction bin -> (infield pos for grounders, outfield pos for air)
    R = {0: ('2B', 'RF'), 1: ('2B', 'RF'), 2: ('SS', 'CF'), 3: ('SS', 'LF'), 4: ('3B', 'LF')}
    L = {0: ('SS', 'LF'), 1: ('SS', 'LF'), 2: ('2B', 'CF'), 3: ('2B', 'RF'), 4: ('1B', 'RF')}
    return R if stand == 'R' else L
ex = []
for (bt, sd), g in b[b.year >= 2024].groupby(['batter', 'stand']):
    z = zones(sd); n = len(g)
    if n < 150: continue
    gb = g[g.tr == 'gb']; ai = g[g.tr.isin(['ld', 'fb'])]
    e = {}
    for k, (ip, op) in z.items():
        e[ip] = e.get(ip, 0) + (gb.cd == k).sum() / n; e[op] = e.get(op, 0) + (ai.cd == k).sum() / n
    for pos, s in e.items(): ex.append((bt, pos, s))
EX = pd.DataFrame(ex, columns=['batter', 'pos', 'share'])
# keep each hitter's main stand
EX = EX.groupby(['batter', 'pos']).share.max().reset_index()
EX['stand'] = EX.batter.map(H.stand)
EX['avg'] = EX.groupby(['stand', 'pos']).share.transform('mean')
EX['excess'] = EX.share - EX.avg
DF = EX.merge(D.stack().rename('oaa').reset_index().rename(columns={'primary_pos_formatted': 'pos'}), on='pos')
DF['c'] = DF.excess * (-DF.oaa)      # weak defense where HIS balls go more than an average same-side hitter's = positive
DEF = DF.groupby(['batter', 'team']).c.sum().rename('def_exploit').reset_index()
top_pos = EX.sort_values('excess', ascending=False).groupby('batter').head(2).groupby('batter').pos.apply(list)
# assemble
names = pd.read_parquet(f'{CACHE}/batter_names.parquet').set_index('batter').name
flip = lambda s: ' '.join(s.split(', ')[::-1]) if isinstance(s, str) and ', ' in s else s
reg = pa[pa.year == 2026].batter.value_counts(); reg = reg[reg >= 250].index
Hr = H[H.index.isin(reg) & (H.n >= 400)].copy(); Hr['name'] = Hr.index.map(names).map(flip)
Hr['dir_rank'] = Hr.dir_val.rank(ascending=False).astype(int)
PFr = PF[PF.batter.isin(Hr.index)]; DEFr = DEF[DEF.batter.isin(Hr.index)]
chips = PFr.merge(DEFr, left_on=['batter', 'home_team'], right_on=['batter', 'team'], how='outer')
chips.to_parquet(f'{OUT}/direction_chips.parquet')
Hr.to_parquet(f'{OUT}/direction_hitters.parquet')
L = ['# Batted-ball direction: per-hitter context (built 2026-12-06)', '',
     'Direction value = extra 2+ base hits per 100 balls in play that his spray pattern is worth beyond exit velo / launch angle '
     '(shrunk; stable trait, odd/even r ~0.4). Park fit = his spray mix through each park\'s 2025-26 direction x trajectory 2+ rates, '
     'MINUS what an average hitter of his side gains there (so it is about HIM, not the park). Defense = 2026 team OAA at the positions '
     'his balls go to MORE than an average same-side hitter (hunch: OAA mostly measures outs, not extra bases; not validated on outcomes).', '',
     'Aggregate status: direction is real but has not lifted top picks (2023, 2025). Use as player/matchup context.', '',
     '## Top 30 hitters by direction value', f'| # | Hitter | Side | Dir value /100 BIP | Pulled air share of BIP (lg {100*lg_pull_air_bip:.0f}%) | Best-fit parks (per 100 BIP) | Worst-fit parks | Defenses to target (weakest at his spots) |',
     '|---|---|---|---|---|---|---|---|']
for bt, r in Hr.sort_values('dir_val', ascending=False).head(30).iterrows():
    p = PFr[PFr.batter == bt].sort_values('fit', ascending=False)
    best = ', '.join(f"{h} {100*f:+.1f}" for h, f in zip(p.home_team.head(3), p.fit.head(3)))
    worst = ', '.join(f"{h} {100*f:+.1f}" for h, f in zip(p.home_team.tail(2), p.fit.tail(2)))
    d = DEFr[DEFr.batter == bt].sort_values('def_exploit', ascending=False).head(3)
    tp = top_pos.get(bt, [])
    dtxt = ', '.join(d.team) + (f" (he over-hits {'/'.join(tp)})" if tp else '')
    L.append(f"| {r.dir_rank} | {r['name']} | {r.stand} | {100*r.dir_val:+.1f} | {100*r.pull_air_bip:.0f}% | {best} | {worst} | {dtxt} |")
L += ['', '## Bottom 10 (direction works against them)']
for bt, r in Hr.sort_values('dir_val').head(10).iterrows():
    L.append(f"- {r['name']} ({r.stand}HB): {100*r.dir_val:+.1f} per 100 BIP, pulled air {100*r.pull_air_bip:.0f}% of BIP, oppo share of air balls {100*r.oppo_air:.0f}%")
# defense table
L += ['', '## 2026 team defense by position (OAA, Savant leaderboard; lower = weaker)', '| Team | 1B | 2B | SS | 3B | LF | CF | RF |', '|---|---|---|---|---|---|---|---|']
for t, r in D.iterrows():
    L.append(f"| {t} | " + ' | '.join(f"{r.get(p, 0):+.0f}" for p in ['1B', '2B', 'SS', '3B', 'LF', 'CF', 'RF']) + ' |')
open(f'{OUT}/direction_context.md', 'w').write('\n'.join(L))
print('\n'.join(L[:45]))
for who in (670623, 671277):
    if who in Hr.index:
        r = Hr.loc[who]; p = PFr[PFr.batter == who].sort_values('fit', ascending=False)
        print(r['name'], 'rank', r.dir_rank, 'val', round(100 * r.dir_val, 2), 'parks', p.head(4)[['home_team', 'fit', 'park_gain']].round(3).values.tolist(), 'worst', p.tail(3)[['home_team', 'fit']].round(3).values.tolist())
