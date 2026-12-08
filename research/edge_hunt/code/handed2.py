import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
import matchup as Mx
from lib import *
pa, pit = Mx.pa, Mx.pit
pit['p_throws'] = pd.read_parquet(f'{CACHE}/pitches.parquet', columns=['p_throws']).p_throws.values
for d in (pa, pit): d['hcell'] = np.where(d.pgcell.notna(), d.pgcell.astype(str) + ':' + d.p_throws.astype(str), None)
names = pd.read_parquet(f'{CACHE}/batter_names.parquet').set_index('batter').name
flip = lambda s: ' '.join(s.split(', ')[::-1]) if isinstance(s, str) and ', ' in s else s
pn = pa.drop_duplicates('pitcher').set_index('pitcher').player_name
odd = pa.game_pk % 2 == 1
t2h, _, _ = tau2(effects(pa[odd], 'hcell'), effects(pa[~odd], 'hcell'), 'hcell'); Ph = shrink(effects(pa, 'hcell'), t2h)
t2p, _, _ = tau2(effects(pa[odd], 'pgcell'), effects(pa[~odd], 'pgcell'), 'pgcell'); Pp = shrink(effects(pa, 'pgcell'), t2p)
Ph['cell'] = Ph.hcell.str.rsplit(':', n=1).str[0]; Ph['hand'] = Ph.hcell.str[-1]
# old vs new halves check for handed cells
old = shrink(effects(pa[pa.year <= 2024], 'hcell'), t2h)[['batter', 'hcell', 'post', 'n']].rename(columns={'post': 'p_old', 'n': 'n_old'})
new = effects(pa[pa.year >= 2025], 'hcell')[['batter', 'hcell', 'e', 'n']].rename(columns={'e': 'e_new', 'n': 'n_new'})
Ph = Ph.merge(old, on=['batter', 'hcell'], how='left').merge(new, on=['batter', 'hcell'], how='left')
reg = pa[pa.year == 2026].batter.value_counts(); reg = reg[reg >= 300].index
W = Ph[Ph.batter.isin(reg)].pivot_table(index=['batter', 'cell'], columns='hand', values=['post', 'n', 'p_old', 'e_new', 'n_new'])
W.columns = [f'{a}_{b}' for a, b in W.columns]; W = W.dropna(subset=['post_L', 'post_R']).reset_index()
W['gap'] = W.post_R - W.post_L
W = W[(W.n_L >= 30) & (W.n_R >= 30)]
# held: old-half gap and new-half gap same sign
W['old_gap'] = W.p_old_R - W.p_old_L; W['new_gap'] = W.e_new_R - W.e_new_L
W['held'] = np.sign(W.old_gap) == np.sign(W.new_gap)
W['name'] = W.batter.map(names).map(flip)
top = W.reindex(W.gap.abs().sort_values(ascending=False).index).drop_duplicates('batter').head(12)
print(top[['name', 'cell', 'post_R', 'n_R', 'post_L', 'n_L', 'old_gap', 'new_gap', 'held']].round(3).to_string())
print('share of top-50 gaps that held old->new:', round(W.reindex(W.gap.abs().sort_values(ascending=False).index).head(50).held.mean(), 2))
for who in (671277, 670623):
    print(flip(names[who])); print(W[W.batter == who].sort_values('gap')[['cell', 'post_R', 'n_R', 'post_L', 'n_L', 'held']].round(3).to_string())
# pitcher side: biggest RHB vs LHB location difference among 2026 starters (hard up share, breaking down-away)
pp = pit[(pit.year == 2026) & pit.pgcell.notna()]
st = pd.read_parquet(f'{CACHE}/starters.parquet'); st = st[st.year == 2026].st.value_counts(); sp = st[st >= 15].index
pp = pp[pp.pitcher.isin(sp)]
sh = pp.groupby(['pitcher', 'stand']).pgcell.value_counts(normalize=True).unstack(fill_value=0)
d = (sh.xs('R', level='stand') - sh.xs('L', level='stand')).dropna()
m = d.abs().stack().sort_values(ascending=False)
m = m[~m.index.get_level_values(0).duplicated()].head(8)
print('\nstarters whose location map differs most by batter side (share to RHB minus to LHB):')
for (p, c), v in m.items(): print(f'  {flip(pn[p])}: {c} RHB {sh.loc[(p,"R"),c]:.0%} vs LHB {sh.loc[(p,"L"),c]:.0%}')
# matchups that change most when the hitter map is handed (2026 usage)
U = Mx.usage(2026, 'hcell')
te = pa[(pa.year == 2026) & (pa.vs_st == 1) & pa.batter.isin(reg)][['batter', 'pitcher', 'stand']].drop_duplicates()
a = te.merge(U, on=['pitcher', 'stand']).merge(Ph[['batter', 'hcell', 'post']], on=['batter', 'hcell']); a['c'] = a.lift * a.post
b = te.merge(U, on=['pitcher', 'stand']); b['pgcell'] = b.hcell.str.rsplit(':', n=1).str[0]; b = b.merge(Pp[['batter', 'pgcell', 'post']], on=['batter', 'pgcell']); b['c'] = b.lift * b.post
S = a.groupby(['batter', 'pitcher']).c.sum().rename('handed').to_frame().join(b.groupby(['batter', 'pitcher']).c.sum().rename('pooled'))
S['chg_pp'] = (S.handed - S.pooled) * 2.6 * 33; S['handed_pp'] = S.handed * 2.6 * 33; S['pooled_pp'] = S.pooled * 2.6 * 33
S = S.reset_index(); S['hitter'] = S.batter.map(names).map(flip); S['pname'] = S.pitcher.map(pn).map(flip)
print('\nbiggest changes, handed vs pooled hitter map (pp on P(TB>=2)):')
print(S.reindex(S.chg_pp.abs().sort_values(ascending=False).index).drop_duplicates('batter').head(10)[['hitter', 'pname', 'pooled_pp', 'handed_pp', 'chg_pp']].round(1).to_string())
S.to_parquet('/mnt/project-files/edge_hunt/handed_matchups_2026.parquet')
W.to_parquet('/mnt/project-files/edge_hunt/handed_hitter_cells.parquet')
