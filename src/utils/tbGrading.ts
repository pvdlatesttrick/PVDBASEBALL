/**
 * Grades total-bases picks. Reuses the game grader's schedule lookup and team
 * normalization (gradingService), then reads each player's TB from the box score.
 */
import type { TbPick } from '@/types/tbProps'
import { fetchScheduleForDate, normAbbr, type ScheduleGame } from '@/utils/gradingService'
import { normalizePlayerName } from '@/utils/tbOdds'

type BoxPlayer = {
  person: { id: number; fullName: string }
  stats?: { batting?: { totalBases?: number; plateAppearances?: number } }
}
type BoxTeam = { players?: Record<string, BoxPlayer> }
type Boxscore = { teams?: { away?: BoxTeam; home?: BoxTeam } }

async function fetchBoxscore(gamePk: number): Promise<Boxscore> {
  const res = await fetch(`https://statsapi.mlb.com/api/v1/game/${gamePk}/boxscore`)
  if (!res.ok) throw new Error(`MLB boxscore ${res.status}`)
  return (await res.json()) as Boxscore
}

/** Total bases for a player in a box score; null if he did not bat. */
export function totalBasesFromBoxscore(
  box: Boxscore,
  playerId: number | null,
  playerName: string
): number | null {
  const want = normalizePlayerName(playerName)
  for (const side of [box.teams?.away, box.teams?.home]) {
    for (const p of Object.values(side?.players ?? {})) {
      const match = playerId != null ? p.person.id === playerId : normalizePlayerName(p.person.fullName) === want
      if (!match) continue
      const b = p.stats?.batting
      if (!b || !b.plateAppearances) return null
      return b.totalBases ?? 0
    }
  }
  return null
}

export function gradeTbResult(pick: TbPick, tb: number | null): TbPick['result'] {
  if (tb == null) return 'VOID' // did not play / no PA: books void the bet
  if (tb === pick.point) return 'PUSH'
  // PASS rows are graded as if Over, so we can see how the model's leans would have done.
  return tb > pick.point ? 'WIN' : 'LOSS'
}

export async function gradeTbPicks(picks: TbPick[]): Promise<TbPick[]> {
  const pending = picks.filter((p) => p.result === 'PENDING')
  const byDate = new Map<string, TbPick[]>()
  for (const p of pending) byDate.set(p.date, [...(byDate.get(p.date) ?? []), p])

  const boxCache = new Map<number, Boxscore>()
  for (const [date, list] of byDate) {
    let schedule: ScheduleGame[]
    try {
      schedule = await fetchScheduleForDate(date)
    } catch (e) {
      console.warn(`TB grading: no schedule for ${date}`, e)
      continue
    }
    for (const pick of list) {
      try {
        const g =
          (pick.mlbGamePk != null && schedule.find((s) => s.gamePk === pick.mlbGamePk)) ||
          schedule.find(
            (s) =>
              normAbbr(s.teams?.away?.team?.abbreviation ?? '') === normAbbr(pick.awayTeam) &&
              normAbbr(s.teams?.home?.team?.abbreviation ?? '') === normAbbr(pick.homeTeam)
          )
        if (!g) continue
        const state = g.status?.abstractGameState
        const detailed = g.status?.detailedState ?? ''
        if (/postponed|cancelled/i.test(detailed)) {
          Object.assign(pick, { result: 'VOID', gradedAt: new Date().toISOString(), mlbGamePk: g.gamePk })
          continue
        }
        if (state !== 'Final') continue
        let box = boxCache.get(g.gamePk)
        if (!box) {
          box = await fetchBoxscore(g.gamePk)
          boxCache.set(g.gamePk, box)
        }
        const tb = totalBasesFromBoxscore(box, pick.mlbPlayerId, pick.playerName)
        pick.actualTotalBases = tb
        pick.result = gradeTbResult(pick, tb)
        pick.gradedAt = new Date().toISOString()
        pick.mlbGamePk = g.gamePk
      } catch (err) {
        console.warn(`TB grading failed for ${pick.playerName}`, err)
      }
    }
  }
  return picks
}

export type TbRecord = {
  wins: number
  losses: number
  voids: number
  /** Units won/lost at the recorded price, 1 unit per pick. */
  units: number
  roi: number
  /** Same, for every graded line including PASS (how well the model ranks). */
  allLines: { wins: number; losses: number; avgModelProb: number; hitRate: number }
}

export function computeTbRecord(picks: TbPick[]): TbRecord {
  let wins = 0
  let losses = 0
  let voids = 0
  let units = 0
  let aw = 0
  let al = 0
  let probSum = 0
  for (const p of picks) {
    if (p.result === 'PENDING') continue
    if (p.result === 'VOID' || p.result === 'PUSH') {
      if (p.call === 'OVER') voids++
      continue
    }
    const won = p.result === 'WIN'
    if (won) aw++
    else al++
    probSum += p.modelProb
    if (p.call !== 'OVER') continue
    if (won) {
      wins++
      units += p.overPrice > 0 ? p.overPrice / 100 : 100 / Math.abs(p.overPrice)
    } else {
      losses++
      units -= 1
    }
  }
  const n = wins + losses
  const all = aw + al
  return {
    wins,
    losses,
    voids,
    units,
    roi: n ? (units / n) * 100 : 0,
    allLines: { wins: aw, losses: al, avgModelProb: all ? probSum / all : 0, hitRate: all ? aw / all : 0 },
  }
}
