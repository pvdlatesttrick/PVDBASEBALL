export type LineupSlot = {
  battingOrder: number
  playerName: string
  pos: string
  bats: 'L' | 'R' | 'S'
}

export type MLBGame = {
  id: number
  gameTime: string
  awayTeam: string
  homeTeam: string
  awayStarter: string
  homeStarter: string
  awayStarterHand: 'L' | 'R' | 'S'
  /** MLB person id of the probable starter, when announced. */
  awayStarterId?: number | null
  homeStarterId?: number | null
  homeStarterHand: 'L' | 'R' | 'S'
  venue: string
  awayLineup: LineupSlot[]
  homeLineup: LineupSlot[]
}
