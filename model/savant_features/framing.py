"""Catcher framing, strikeout-only check (no TB target).
Framing = called strikes above a league location expectation (plate_x x plate_z-normalized grid x batter side), per
called pitch, from Statcast, for the catcher (fielder_2).  Catcher for a game = the defensive team's fielder_2 on its
first pitch of the game (lineup card, known pregame).  Rating as of day d: prior season + this season before d,
shrunk with 1500 called pitches.  Check: hitter-game strikeouts minus npa*m_k (base's K prob per PA) regressed on the
opposing catcher's rating -> extra K per PA per framing unit; and expected TB>=2 effect size."""
import numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
U = '/mnt/user-data/uploads/baseball-model/statcast_data/'
C = ['game_date', 'game_pk', 'description', 'plate_x', 'plate_z', 'sz_top', 'sz_bot', 'stand', 'fielder_2', 'inning_topbot',
     'home_team', 'away_team', 'at_bat_number', 'pitch_number', 'game_type', 'batter', 'events']
S = pd.concat([pd.read_parquet(f'{U}statcast_{y}.parquet', columns=C).assign(year=y) for y in (2024, 2025, 2026)])
S = S[S.game_type == 'R']; S['gd'] = pd.to_datetime(S.game_date).dt.strftime('%Y-%m-%d')
c = S[S.description.isin(['called_strike', 'ball', 'blocked_ball'])].dropna(subset=['plate_x', 'plate_z', 'sz_top', 'sz_bot']).copy()
c['cs'] = (c.description == 'called_strike').astype(float)
zn = (c.plate_z - c.sz_bot) / (c.sz_top - c.sz_bot)
c['gx'] = np.digitize(c.plate_x, np.arange(-1.5, 1.55, 0.1)); c['gz'] = np.digitize(zn, np.arange(-0.6, 1.65, 0.075))
c['exp'] = c.groupby(['year', 'stand', 'gx', 'gz']).cs.transform('mean')   # league call rate, same season (no catcher info)
c['fr'] = c.cs - c.exp
d = c.groupby(['fielder_2', 'year', 'gd']).agg(s=('fr', 'sum'), n=('fr', 'size')).reset_index()
# catcher of each defensive team per game: fielder_2 on its first pitch
S['def_home'] = S.inning_topbot == 'Top'
f = S.sort_values(['game_pk', 'at_bat_number', 'pitch_number']).groupby(['game_pk', 'def_home']).agg(catcher=('fielder_2', 'first'), gd=('gd', 'first'), year=('year', 'first')).reset_index()
# hitter-game strikeouts
pa = S[S.events.notna()].assign(k=lambda x: x.events.isin(['strikeout', 'strikeout_double_play']).astype(int))
hg = pa.groupby(['game_pk', 'batter', 'inning_topbot']).agg(K=('k', 'sum'), npa=('k', 'size')).reset_index()
hg['def_home'] = hg.inning_topbot == 'Top'
hg = hg.merge(f, on=['game_pk', 'def_home'])
R = '/mnt/user-data/uploads/baseball-model/rebuild-2026-12-05/'
for Y, fn in ((2025, 'mbase_raw_2025.parquet'), (2026, 'mbase_raw_2026_wk.parquet')):
    M = pd.read_parquet(R + fn).astype({'game_pk': 'int64', 'batter': 'int64'})
    h = hg[hg.year == Y].astype({'game_pk': 'int64', 'batter': 'int64'}).merge(M[['game_pk', 'batter', 'm_k', 'hit', 'Mbase']], on=['game_pk', 'batter'])
    prior = d[d.year == Y - 1].groupby('fielder_2')[['s', 'n']].sum()
    cur = d[d.year == Y].sort_values('gd')
    cur[['cs_', 'cn_']] = cur.groupby('fielder_2')[['s', 'n']].cumsum().values
    cur[['cs_', 'cn_']] = cur[['cs_', 'cn_']].values - cur[['s', 'n']].values          # strictly before d
    h = h.merge(cur[['fielder_2', 'gd', 'cs_', 'cn_']].rename(columns={'fielder_2': 'catcher'}), on=['catcher', 'gd'], how='left').fillna({'cs_': 0, 'cn_': 0})
    h['ps'] = h.catcher.map(prior.s).fillna(0); h['pn'] = h.catcher.map(prior.n).fillna(0)
    h['fr'] = (h.ps + h.cs_) / (h.pn + h.cn_ + 1500)          # extra called strikes per called pitch
    y = h.K - h.npa * h.m_k; x = h.fr * h.npa; xc = x - x.mean()
    b = (xc * (y - y.mean())).sum() / (xc ** 2).sum(); se = np.sqrt(((y - y.mean() - b * xc) ** 2).sum() / (xc ** 2).sum() / len(h))
    sd = h.fr.std()
    print(f'{Y}: {len(h):,} hitter-games, framing sd {100*sd:.2f} called strikes per 100 called pitches; '
          f'extra K per PA per unit {b:+.3f} +/- {1.96*se:.3f}; 1 sd catcher = {100*b*sd:+.2f}pp K per PA')
    q = pd.qcut(h.fr, 5, labels=False)
    print('   K per PA minus base, by catcher quintile (pp):', (100 * (h.K - h.npa * h.m_k).groupby(q).sum() / h.npa.groupby(q).sum()).round(2).tolist(),
          '| hit - Mbase (pp):', (100 * (h.hit - h.Mbase).groupby(q).mean()).round(2).tolist())
