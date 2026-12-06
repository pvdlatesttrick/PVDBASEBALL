/**
 * First-pass model for P(hitter total bases ≥ 2) — the Over on a 1.5 TB prop.
 *
 * Method: per-PA rates of 1B / 2B / 3B / HR from the hitter's real counting stats,
 * regressed toward league average, nudged for park, then summed over the
 * plate appearances his lineup slot usually gets. With n PA and hit rate h:
 *   P(TB = 0) = (1 − h)^n
 *   P(TB = 1) = n · p1B · (1 − h)^(n−1)
 *   P(TB ≥ 2) = 1 − P(0) − P(1)
 * n is fractional, so we mix the floor and ceil.
 *
 * Every constant marked GUESS is a starting value to tune once graded picks exist.
 */
import type { TbModelOutput } from '@/types/tbProps'

export type HittingCounts = {
  pa: number
  hits: number
  doubles: number
  triples: number
  hr: number
}

/** MLB-wide per-PA rates, roughly 2023–2025 averages. GUESS (approximate league totals). */
export const LEAGUE_PER_PA = {
  single: 0.142,
  double: 0.044,
  triple: 0.0037,
  hr: 0.03,
} as const

/** PA of league-average performance mixed into every hitter. GUESS. */
export const REGRESSION_PA = 200

/** Weight on last season's counts when blended with this season's. GUESS. */
export const PRIOR_SEASON_WEIGHT = 0.5

/**
 * Average PA per game by batting-order slot (1–9). GUESS, rounded from public
 * lineup-slot averages; real values vary by team and home/away.
 */
export const PA_BY_SLOT = [4.65, 4.55, 4.45, 4.35, 4.25, 4.15, 4.05, 3.95, 3.85] as const
/** When the lineup is not posted yet. GUESS. */
export const PA_UNKNOWN_SLOT = 4.2

/** How much of the run-scoring park factor carries into hit rates. GUESS. */
export const PARK_FACTOR_WEIGHT = 0.5

function addCounts(a: HittingCounts, b: HittingCounts, wb: number): HittingCounts {
  return {
    pa: a.pa + b.pa * wb,
    hits: a.hits + b.hits * wb,
    doubles: a.doubles + b.doubles * wb,
    triples: a.triples + b.triples * wb,
    hr: a.hr + b.hr * wb,
  }
}

export function expectedPaForSlot(battingOrder: number | null): number {
  if (battingOrder == null || battingOrder < 1 || battingOrder > 9) return PA_UNKNOWN_SLOT
  return PA_BY_SLOT[battingOrder - 1]
}

/** P(TB ≥ 2) over an integer number of independent PAs. */
function probAtLeastTwo(n: number, h: number, p1: number): number {
  if (n <= 0) return 0
  const miss = 1 - h
  const p0 = Math.pow(miss, n)
  const pOne = n * p1 * Math.pow(miss, n - 1)
  return Math.max(0, Math.min(1, 1 - p0 - pOne))
}

export function modelTotalBasesOver(input: {
  current: HittingCounts | null
  prior: HittingCounts | null
  battingOrder: number | null
  /** Run park factor, 1.00 = neutral. */
  parkFactor?: number
}): TbModelOutput {
  const notes: string[] = []
  const zero: HittingCounts = { pa: 0, hits: 0, doubles: 0, triples: 0, hr: 0 }
  let counts = input.current ?? zero
  if (input.prior && input.prior.pa > 0) counts = addCounts(counts, input.prior, PRIOR_SEASON_WEIGHT)
  const samplePa = counts.pa
  if (samplePa < 100) notes.push(`Small sample (${Math.round(samplePa)} PA), mostly league average`)

  const singles = Math.max(0, counts.hits - counts.doubles - counts.triples - counts.hr)
  const denom = counts.pa + REGRESSION_PA
  const rate = (n: number, lg: number) => (n + REGRESSION_PA * lg) / denom

  const park = input.parkFactor ?? 1
  const parkMult = 1 + (park - 1) * PARK_FACTOR_WEIGHT
  if (Math.abs(park - 1) >= 0.03) notes.push(`Park factor ${park.toFixed(2)}`)

  const perPa = {
    single: rate(singles, LEAGUE_PER_PA.single) * parkMult,
    double: rate(counts.doubles, LEAGUE_PER_PA.double) * parkMult,
    triple: rate(counts.triples, LEAGUE_PER_PA.triple) * parkMult,
    hr: rate(counts.hr, LEAGUE_PER_PA.hr) * parkMult,
  }
  const h = perPa.single + perPa.double + perPa.triple + perPa.hr

  const expectedPa = expectedPaForSlot(input.battingOrder)
  if (input.battingOrder == null) notes.push('Lineup not posted; assumed average PA')
  const lo = Math.floor(expectedPa)
  const wHi = expectedPa - lo
  const probOver = (1 - wHi) * probAtLeastTwo(lo, h, perPa.single) + wHi * probAtLeastTwo(lo + 1, h, perPa.single)

  return { probOver, expectedPa, perPa, samplePa, notes }
}

/** Minimum model-minus-market gap to call an Over. GUESS. */
export const MIN_EDGE = 0.03
/** Minimum expected value per unit at the best price. GUESS. */
export const MIN_EV = 0.04

export function decideCall(modelProb: number, fairOverProb: number | null, ev: number): 'OVER' | 'PASS' {
  if (ev < MIN_EV) return 'PASS'
  if (fairOverProb != null && modelProb - fairOverProb < MIN_EDGE) return 'PASS'
  return 'OVER'
}
