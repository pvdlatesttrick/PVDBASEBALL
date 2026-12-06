/** One book's Over/Under prices for a hitter's total-bases line. */
export type TbBookLine = {
  bookKey: string
  bookTitle: string
  point: number
  overPrice: number | null
  underPrice: number | null
}

/** All books' prices for one hitter at one line (normally 1.5). */
export type TbPropMarket = {
  eventId: string
  commenceTime: string
  awayTeam: string
  homeTeam: string
  playerName: string
  point: number
  books: TbBookLine[]
  bestOver: { price: number; bookKey: string } | null
  /** Vig-free market probability of the Over (avg of per-book devigged probs). */
  fairOverProb: number | null
}

/** Inputs and output of the per-hitter TB model. */
export type TbModelOutput = {
  /** P(total bases ≥ 2), i.e. Over 1.5. */
  probOver: number
  expectedPa: number
  perPa: { single: number; double: number; triple: number; hr: number }
  /** Plate appearances in the stats the rates came from (before regression). */
  samplePa: number
  notes: string[]
}

export type TbPick = {
  /** `${date}|${eventId}|${normalized player}` */
  id: string
  date: string
  eventId: string
  mlbGamePk: number | null
  awayTeam: string
  homeTeam: string
  playerName: string
  mlbPlayerId: number | null
  team: string | null
  battingOrder: number | null
  point: number
  overPrice: number
  overBook: string
  fairOverProb: number | null
  modelProb: number
  /** modelProb − fairOverProb (percentage points as a fraction). */
  edge: number | null
  /** Expected profit per 1 unit staked at `overPrice` (shown, not used to pick). */
  ev: number
  opposingStarter?: string | null
  starterHand?: 'L' | 'R' | null
  /** Short reasons from the model (platoon, starter, park, lineup). */
  notes?: string[]
  call: 'OVER' | 'PASS'
  actualTotalBases: number | null
  result: 'WIN' | 'LOSS' | 'PUSH' | 'VOID' | 'PENDING'
  gradedAt: string | null
}
