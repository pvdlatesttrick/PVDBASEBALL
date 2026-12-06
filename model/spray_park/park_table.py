"""Step 5: print the park x zone table and example hitters (for the write-up).

Usage: python model/spray_park/park_table.py <work_dir> [rebuild_dir] [scheme]
Table = odds multiplier on 2+ bases vs the average park, from the last monthly fit (balls before 2026-09-01).
"""
import sys, numpy as np, pandas as pd

SECT = ['LF line', 'LC gap', 'CF', 'RC gap', 'RF line']
TRAJ = ['grounder', 'liner', 'soft fly', 'hard fly', 'popup']


def main(work, rebuild=None, scheme='5x5'):
    z = np.load(f'{work}/park_zone_{scheme}.npz', allow_pickle=True)
    parks = list(z['parks']); tot = z['d2'][:, None] + z['e2']
    lines = []
    for t in (3, 1):
        T = pd.DataFrame(np.exp(tot[:, [s * 5 + t for s in range(5)]]), index=parks, columns=SECT)
        T['all balls'] = np.exp(z['d2'])
        T = T.drop(index=[p for p in ('ATH_OAK', 'TB25', 'BAL') if p in T.index]).sort_values('all balls').round(2)
        lines.append(f'\n### {TRAJ[t]}: odds of 2+ bases vs the average park\n\n' + T.to_markdown())
    if rebuild:
        S = pd.read_parquet(f'{work}/spray_park_{scheme}.parquet')
        N = pd.read_parquet(f'{rebuild}/frame_true.parquet', columns=['batter', 'name']).drop_duplicates('batter')
        S = S[(S.game_date >= '2026-01-01') & (S.neff >= 150)].merge(N, on='batter')
        S['x2'] = S.r2_h / S.r2_lg - 1
        for p in ('SF', 'BAL25', 'BOS', 'HOU', 'NYY'):
            g = S[S.park == p].groupby('name').x2.mean().sort_values()
            lines.append(f'\n{p}: hitter vs generic park, 2+ bases per ball in play (2026 games there). '
                         f'Worst: ' + ', '.join(f'{n} {100 * v:+.1f}%' for n, v in g.head(3).items()) +
                         ' | Best: ' + ', '.join(f'{n} {100 * v:+.1f}%' for n, v in g.tail(3)[::-1].items()))
    print('\n'.join(lines))


if __name__ == '__main__':
    main(*sys.argv[1:4])
