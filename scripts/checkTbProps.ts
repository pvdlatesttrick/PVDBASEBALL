/**
 * Offline sanity checks for the total-bases pipeline (no network).
 * Run: npm run check-tb
 */
import assert from 'node:assert/strict'
import { decideCall, modelTotalBasesOver, oddsRatio } from '../src/utils/tbModel'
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

// Elite slugger, roughly a 2024 Aaron Judge line (704 PA, 180 H, 36 2B, 1 3B, 58 HR) batting 2nd.
const elite = modelTotalBasesOver({
  current: { pa: 704, hits: 180, doubles: 36, triples: 1, hr: 58 },
  prior: { pa: 458, hits: 98, doubles: 17, triples: 0, hr: 37 },
  battingOrder: 2,
})
console.log('Elite slugger P(TB>=2):', elite.probOver.toFixed(3))
assert.ok(elite.probOver > 0.5, 'elite slugger should be above 50%')

// 1b. Pitcher matchup: odds ratio is neutral for a league-average pitcher.
assert.ok(Math.abs(oddsRatio(0.05, 0.03, 0.03) - 0.05) < 1e-12)
const league = { pa: 0, hits: 0, doubles: 0, triples: 0, hr: 0 }
const ace = modelTotalBasesOver({
  current: null, prior: null, battingOrder: 5, starterHand: 'R',
  starterCurrent: { pa: 750, hits: 120, doubles: 22, triples: 2, hr: 12 }, // stingy
})
const batting = modelTotalBasesOver({
  current: null, prior: null, battingOrder: 5, starterHand: 'R',
  starterCurrent: { pa: 700, hits: 190, doubles: 40, triples: 4, hr: 32 }, // hittable
})
const neutral = modelTotalBasesOver({ current: league, prior: null, battingOrder: 5, starterHand: 'R' })
console.log('vs ace / neutral / hittable:', [ace, neutral, batting].map((m) => m.probOver.toFixed(3)).join(' / '))
assert.ok(ace.probOver < neutral.probOver && neutral.probOver < batting.probOver)
assert.ok(Math.abs(neutral.probOver - avg.probOver) < 1e-9, 'average starter changes nothing')

// 1c. Platoon: a hitter who crushes lefties gets a bump vs a LHP only.
const platoonGuy = {
  current: { pa: 600, hits: 150, doubles: 30, triples: 2, hr: 25 },
  prior: null,
  vsHandCurrent: { pa: 180, hits: 58, doubles: 13, triples: 1, hr: 12 },
  battingOrder: 4,
}
const vsLhp = modelTotalBasesOver({ ...platoonGuy, starterHand: 'L' })
const noHand = modelTotalBasesOver({ ...platoonGuy, vsHandCurrent: null })
console.log('platoon bat vs LHP / no matchup:', vsLhp.probOver.toFixed(3), noHand.probOver.toFixed(3))
assert.ok(vsLhp.probOver > noHand.probOver)

// 1d. Pick rule: Over whenever the model is above the market.
assert.equal(decideCall(0.42, 0.40), 'OVER')
assert.equal(decideCall(0.39, 0.40), 'PASS')
assert.equal(decideCall(0.6, null), 'PASS')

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
