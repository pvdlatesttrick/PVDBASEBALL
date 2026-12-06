"""Score one clean season: one number per park vs park x zone vs hitter spray x park, all unfitted.

Usage: python model/spray_park/evaluate_season.py <spray_park.parquet> <mbase_raw_YYYY.parquet> [start_date]
  <spray_park.parquet> from build_spray_park.py (needs the r*_pk columns), <mbase_raw> from the local
  build_mbase.py for that season (park-neutral mechanistic base). start_date default = April 1 of that season.
Rankers: base (no park), base x park (one number per park, same machinery), base x zone park (generic park x zone),
base x spray (hitter's own spray x park). Top-500 / top-1000 / hitters, halves, day-clustered bootstrap.
"""
import sys, os, json, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from evaluate import adjust, table, bootrows


def main(sp, mb, start=None):
    S = pd.read_parquet(sp); Z = pd.read_parquet(mb)
    yr = Z.gd.str[:4].iloc[0]
    Z = Z[Z.gd >= (start or f'{yr}-04-01')].reset_index(drop=True)
    Z = Z.merge(S[['game_pk', 'batter', 'r1_h', 'r2_h', 'r1_lg', 'r2_lg', 'r1_pk', 'r2_pk']], on=['game_pk', 'batter'], how='left')
    print('%s rows without a spray row (filled with 1.0): %.2f%%' % (yr, 100 * Z.r2_h.isna().mean()))
    Z = Z.fillna({c: 1.0 for c in ['r1_h', 'r2_h', 'r1_lg', 'r2_lg', 'r1_pk', 'r2_pk']})
    A = lambda r1, r2: adjust(Z.Mbase.values, Z.m_b.values, Z.m_e.values, Z[r1].values, Z[r2].values)
    Z['base'] = Z.Mbase
    Z['base x park'] = A('r1_pk', 'r2_pk')
    Z['base x zone park'] = A('r1_lg', 'r2_lg')
    Z['base x spray'] = A('r1_h', 'r2_h')
    cols = ['base', 'base x park', 'base x zone park', 'base x spray']
    R = {}
    for lab, d in ((f'{yr} full season', Z), (f'{yr} Jul-Sep', Z[Z.gd >= f'{yr}-07-01'])):
        table(lab, d, cols, R)
        bootrows(lab, d, [('base', 'base x park'), ('base x park', 'base x zone park'), ('base x zone park', 'base x spray')], R)
    json.dump(R, open(os.path.splitext(sp)[0] + f'_eval_{yr}.json', 'w'), indent=1, default=float)


if __name__ == '__main__':
    main(*sys.argv[1:4])
