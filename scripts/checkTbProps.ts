/**
 * Offline sanity checks for the total-bases pipeline (no network).
 * Run: npm run check-tb
 */
import assert from 'node:assert/strict'
import { modelTotalBasesOver } from '../src/utils/tbModel'
import { parseTotalBasesEvent } from '../src/utils/tbOdds'
import { gradeTbResult, totalBasesFromBoxscore, computeTbRecord } from '../src/utils/tbGrading'
import type { TbPick } from '../src/types/tbProps'

// 1. Model: league-average hitter, elite slugger, weak hitter.
const avg = modelTotalBasesOver({ current: null, prior: null, battingOrder: 5 })
const slugger = modelTotalBasesOver({
  current: { pa: 650, hits: 170, doubles: 35, triples: 2, hr: 45 },
  prior: { pa: 640, hits: 165, doubles: 30, triples: 1, hr: 40 },
  battingOrder: 3,
})
const weak = modelTotalBasesOver({
  current: { pa: 400, hits: 85, doubles: 12, triples: 1, hr: 3 },
  prior: null,
  battingOrder: 9,
})
console.log('P(TB>=2) avg / slugger / weak:', [avg, slugger, weak].map((m) => m.probOver.toFixed(3)).join(' / '))
assert.ok(avg.probOver > 0.3 && avg.probOver < 0.45, 'league-average hitter should land ~35–40%')
assert.ok(slugger.probOver > avg.probOver && avg.probOver > weak.probOver)

// 2. Odds parsing + devig.
const markets = parseTotalBasesEvent({
  id: 'ev1',
  sport_key: 'baseball_mlb',
  commence_time: '2026-07-01T23:05:00Z',
  home_team: 'New York Yankees',
  away_team: 'Boston Red Sox',
  bookmakers: [
    {
      key: 'draftkings',
      title: 'DraftKings',
      markets: [
        {
          key: 'batter_total_bases',
          outcomes: [
            { name: 'Over', description: 'Aaron Judge', price: -120, point: 1.5 },
            { name: 'Under', description: 'Aaron Judge', price: -110, point: 1.5 },
            { name: 'Over', description: 'Aaron Judge', price: 250, point: 2.5 },
          ],
        },
      ],
    },
    {
      key: 'fanduel',
      title: 'FanDuel',
      markets: [
        {
          key: 'batter_total_bases',
          outcomes: [
            { name: 'Over', description: 'Aaron Judge', price: -105, point: 1.5 },
            { name: 'Under', description: 'Aaron Judge', price: -125, point: 1.5 },
          ],
        },
      ],
    },
  ],
})
assert.equal(markets.length, 1)
const m = markets[0]
assert.equal(m.awayTeam, 'BOS')
assert.equal(m.books.length, 2)
assert.deepEqual(m.bestOver, { price: -105, bookKey: 'fanduel' })
console.log('Judge fair Over prob:', m.fairOverProb?.toFixed(3))
assert.ok(m.fairOverProb! > 0.49 && m.fairOverProb! < 0.53)

// 3. Grading.
const box = {
  teams: {
    away: { players: { ID1: { person: { id: 1, fullName: 'Rafael Devers' }, stats: { batting: { totalBases: 5, plateAppearances: 4 } } } } },
    home: { players: { ID2: { person: { id: 2, fullName: 'Aaron Judge' }, stats: { batting: { totalBases: 1, plateAppearances: 5 } } } } },
  },
}
assert.equal(totalBasesFromBoxscore(box, null, 'Aaron Judge'), 1)
assert.equal(totalBasesFromBoxscore(box, 1, 'whoever'), 5)
assert.equal(totalBasesFromBoxscore(box, null, 'Not Playing'), null)
const pick = { point: 1.5 } as TbPick
assert.equal(gradeTbResult(pick, 2), 'WIN')
assert.equal(gradeTbResult(pick, 1), 'LOSS')
assert.equal(gradeTbResult(pick, null), 'VOID')

const rec = computeTbRecord([
  { call: 'OVER', result: 'WIN', overPrice: 150, modelProb: 0.45 } as TbPick,
  { call: 'OVER', result: 'LOSS', overPrice: 130, modelProb: 0.44 } as TbPick,
  { call: 'PASS', result: 'WIN', overPrice: -120, modelProb: 0.5 } as TbPick,
])
assert.equal(rec.wins, 1)
assert.equal(rec.losses, 1)
assert.ok(Math.abs(rec.units - 0.5) < 1e-9)
assert.equal(rec.allLines.wins, 2)

console.log('All TB checks passed.')
