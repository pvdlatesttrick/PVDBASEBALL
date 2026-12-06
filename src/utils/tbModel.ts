/**
 * First-pass model for P(hitter total bases ≥ 2), the Over on a 1.5 TB prop.
 *
 * Method:
 * 1. Per-PA rates of 1B / 2B / 3B / HR from the hitter's real counting stats,
 *    each regressed toward league average by its own stabilization amount
 *    (HR rate becomes reliable fast, doubles slowly).
 * 2. Versus the opposing starter: the hitter's rates against that pitcher's hand,
 *    combined with the starter's own allowed rates via the odds-ratio (log5) method.
 *    The rest of his PAs (bullpen) use his overall rates.
 * 3. Park nudge, then summed over the PAs his lineup slot usually gets.
 *
 * With n PA, hit rate h and single rate p1:
 *   P(TB = 0) = (1 − h)^n
 *   P(TB = 1) = n · p1 · (1 − h)^(n−1)
 *   P(TB ≥ 2) = 1 − P(0) − P(1)
 * n is fractional, so we mix floor and ceil.
 *
 * Constants marked GUESS are starting values to tune once graded picks exist.
 */
import type { TbModelOutput } from '@/types/tbProps'

export type HittingCounts = {
  pa: number
  hits: number
  doubles: number
  triples: number
  hr: number
}

export type Rates = { single: number; double: number; triple: number; hr: number }
type Kind = keyof Rates
const KINDS: Kind[] = ['single', 'double', 'triple', 'hr']

/** MLB-wide per-PA rates, roughly 2023–2025 averages. GUESS (approximate league totals). */
export const LEAGUE_PER_PA: Rates = {
  single: 0.142,
  double: 0.044,
  triple: 0.0037,
  hr: 0.03,
}

/**
 * PA of league-average performance mixed into a hitter's rate, per hit type.
 * Roughly the published stabilization points (Carleton / Pizza Cutter): HR rate
 * ~170 PA, 1B rate ~290 PA, 2B/3B rate ~1600 PA. Approximate.
 */
export const HITTER_REGRESSION_PA: Rates = { single: 290, double: 1600, triple: 1600, hr: 170 }

/** Batters faced of league average mixed into a pitcher's allowed rates. GUESS. */
export const PITCHER_REGRESSION_BF: Rates = { single: 1200, double: 1600, triple: 1600, hr: 1000 }

/** PA of the hitter's overall rate mixed into his vs-L or vs-R split. GUESS. */
export const PLATOON_REGRESSION_PA = 600

/** Share of a hitter's PAs that come against the starting pitcher. GUESS. */
export const STARTER_PA_SHARE = 0.65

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

export function blendSeasons(current: HittingCounts | null, prior: HittingCounts | null): HittingCounts {
  const c = current ?? { pa: 0, hits: 0, doubles: 0, triples: 0, hr: 0 }
  if (!prior || prior.pa <= 0) return c
  const w = PRIOR_SEASON_WEIGHT
  return {
    pa: c.pa + prior.pa * w,
    hits: c.hits + prior.hits * w,
    doubles: c.doubles + prior.doubles * w,
    triples: c.triples + prior.triples * w,
    hr: c.hr + prior.hr * w,
  }
}

function rawCounts(c: HittingCounts): Rates {
  return {
    single: Math.max(0, c.hits - c.doubles - c.triples - c.hr),
    double: c.doubles,
    triple: c.triples,
    hr: c.hr,
  }
}

/** Counts regressed toward `toward`, with `amount[k]` PA of the target per hit type. */
export function regressedRates(c: HittingCounts, toward: Rates, amount: Rates | number): Rates {
  const n = rawCounts(c)
  const out = {} as Rates
  for (const k of KINDS) {
    const a = typeof amount === 'number' ? amount : amount[k]
    out[k] = (n[k] + a * toward[k]) / (c.pa + a)
  }
  return out
}

/** Odds-ratio (log5) combination of batter rate x, pitcher rate y, league rate z. */
export function oddsRatio(x: number, y: number, z: number): number {
  if (x <= 0 || y <= 0) return 0
  const o = (x / (1 - x)) * (y / (1 - y)) / (z / (1 - z))
  return o / (1 + o)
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

export type TbModelInput = {
  current: HittingCounts | null
  prior: HittingCounts | null
  /** Hitter's counts vs the starter's throwing hand (current + prior seasons). */
  vsHandCurrent?: HittingCounts | null
  vsHandPrior?: HittingCounts | null
  /** Opposing starter's allowed counts (pa = batters faced). */
  starterCurrent?: HittingCounts | null
  starterPrior?: HittingCounts | null
  starterName?: string | null
  starterHand?: 'L' | 'R' | null
  battingOrder: number | null
  /** Run park factor, 1.00 = neutral. */
  parkFactor?: number
}

export function modelTotalBasesOver(input: TbModelInput): TbModelOutput {
  const notes: string[] = []

  // 1. Hitter overall.
  const overall = blendSeasons(input.current, input.prior)
  const samplePa = overall.pa
  if (samplePa < 100) notes.push(`Small sample (${Math.round(samplePa)} PA), mostly league average`)
  const base = regressedRates(overall, LEAGUE_PER_PA, HITTER_REGRESSION_PA)

  // 2a. Platoon: his split vs this hand, shrunk toward his own overall rates.
  let vsHand = base
  const split = blendSeasons(input.vsHandCurrent ?? null, input.vsHandPrior ?? null)
  if (input.starterHand && split.pa > 0) {
    vsHand = regressedRates(split, base, PLATOON_REGRESSION_PA)
    const d = (sum(vsHand) - sum(base)) * 1000
    if (Math.abs(d) >= 5) notes.push(`vs ${input.starterHand}HP: ${d > 0 ? '+' : ''}${d.toFixed(0)} hits per 1000 PA`)
  }

  // 2b. Starter: his allowed rates, combined by odds ratio.
  let perPa = base
  const sp = blendSeasons(input.starterCurrent ?? null, input.starterPrior ?? null)
  const haveStarter = sp.pa > 0 || input.starterHand != null
  if (haveStarter) {
    const pit = sp.pa > 0 ? regressedRates(sp, LEAGUE_PER_PA, PITCHER_REGRESSION_BF) : LEAGUE_PER_PA
    const vsStarter = {} as Rates
    for (const k of KINDS) vsStarter[k] = oddsRatio(vsHand[k], pit[k], LEAGUE_PER_PA[k])
    perPa = {} as Rates
    for (const k of KINDS) perPa[k] = STARTER_PA_SHARE * vsStarter[k] + (1 - STARTER_PA_SHARE) * base[k]
    if (sp.pa > 0) {
      const tbAllowed = pit.single + 2 * pit.double + 3 * pit.triple + 4 * pit.hr
      const tbLg = LEAGUE_PER_PA.single + 2 * LEAGUE_PER_PA.double + 3 * LEAGUE_PER_PA.triple + 4 * LEAGUE_PER_PA.hr
      const pct = (tbAllowed / tbLg - 1) * 100
      notes.push(`Starter ${input.starterName ?? ''}: TB allowed ${pct >= 0 ? '+' : ''}${pct.toFixed(0)}% vs avg`.replace('  ', ' '))
    }
  } else {
    notes.push('Starter unknown; assumed average')
  }

  // 3. Park.
  const park = input.parkFactor ?? 1
  const parkMult = 1 + (park - 1) * PARK_FACTOR_WEIGHT
  if (Math.abs(park - 1) >= 0.03) notes.push(`Park factor ${park.toFixed(2)}`)
  for (const k of KINDS) perPa = { ...perPa, [k]: perPa[k] * parkMult }

  const h = sum(perPa)
  const expectedPa = expectedPaForSlot(input.battingOrder)
  if (input.battingOrder == null) notes.push('Lineup not posted; assumed average PA')
  const lo = Math.floor(expectedPa)
  const wHi = expectedPa - lo
  const probOver =
    (1 - wHi) * probAtLeastTwo(lo, h, perPa.single) + wHi * probAtLeastTwo(lo + 1, h, perPa.single)

  return { probOver, expectedPa, perPa, samplePa, notes }
}

function sum(r: Rates): number {
  return r.single + r.double + r.triple + r.hr
}

/**
 * Minimum gap between model and market (no-vig) probability to call the Over.
 * 0 = call it whenever the model is above the market.
 */
export const MIN_EDGE = 0

export function decideCall(modelProb: number, marketProb: number | null): 'OVER' | 'PASS' {
  if (marketProb == null) return 'PASS'
  return modelProb - marketProb > MIN_EDGE ? 'OVER' : 'PASS'
}
