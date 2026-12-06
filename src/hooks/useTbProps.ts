import { useCallback, useEffect, useMemo, useState } from 'react'
import { getOddsApiKey } from '@/config/env'
import { fetchEventPlayerProps, fetchMlbEventList } from '@/services/oddsApi'
import { fetchMlbGamesForDate, todayYmdET } from '@/services/mlbSchedule'
import { fetchHittersForGame, fetchPitcherAllowed, type HitterRecord, type PitcherRecord } from '@/services/hitterStats'
import { getParkFactorForVenue } from '@/utils/runProjection'
import { americanToDecimal, americanToImplied, normalizePlayerName, parseTotalBasesEvent } from '@/utils/tbOdds'
import { decideCall, modelTotalBasesOver } from '@/utils/tbModel'
import { computeTbRecord, gradeTbPicks } from '@/utils/tbGrading'
import { fetchScheduleForDate, normAbbr } from '@/utils/gradingService'
import type { TbPick } from '@/types/tbProps'
import type { MLBGame } from '@/types/matchup'

const STORAGE_KEY = 'mlb_tb_props_v1'

function readPicks(): TbPick[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    const arr = raw ? (JSON.parse(raw) as TbPick[]) : []
    return Array.isArray(arr) ? arr : []
  } catch {
    return []
  }
}

function writePicks(picks: TbPick[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(picks))
  } catch {
    /* quota */
  }
}

function ymdEt(iso: string): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' }).format(new Date(iso))
}

function battingOrderFor(game: MLBGame | undefined, name: string): number | null {
  if (!game) return null
  const want = normalizePlayerName(name)
  for (const slot of [...game.awayLineup, ...game.homeLineup]) {
    if (normalizePlayerName(slot.playerName) === want) return slot.battingOrder
  }
  return null
}

export function useTbProps() {
  const [picks, setPicks] = useState<TbPick[]>(() => readPicks())
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState<string | null>(null)
  const [requestsRemaining, setRequestsRemaining] = useState<number | null>(null)
  const apiKey = getOddsApiKey()

  const save = useCallback((next: TbPick[]) => {
    writePicks(next)
    setPicks(next)
  }, [])

  /** Pulls today's batter_total_bases lines (1 Odds API credit per game) and scores them. */
  const refreshToday = useCallback(async () => {
    if (!apiKey) {
      setStatus('No VITE_ODDS_API_KEY set, so no live prop lines.')
      return
    }
    setBusy(true)
    setStatus('Loading today’s games…')
    try {
      const date = todayYmdET()
      const season = Number(date.slice(0, 4))
      const events = (await fetchMlbEventList(apiKey)).filter(
        (e) => ymdEt(e.commence_time) === date && new Date(e.commence_time).getTime() > Date.now()
      )
      if (events.length === 0) {
        setStatus('No upcoming MLB games today.')
        return
      }
      const [mlbGames, schedule] = await Promise.all([
        fetchMlbGamesForDate(date).catch(() => [] as MLBGame[]),
        fetchScheduleForDate(date).catch(() => []),
      ])

      const existing = new Map(readPicks().map((p) => [p.id, p]))
      let done = 0
      for (const ev of events) {
        done++
        setStatus(`Pricing game ${done} of ${events.length}…`)
        const { event, meta } = await fetchEventPlayerProps(apiKey, ev.id)
        if (meta.requestsRemaining != null) setRequestsRemaining(meta.requestsRemaining)
        if (!event) continue
        const markets = parseTotalBasesEvent(event)
        if (markets.length === 0) continue
        const { awayTeam, homeTeam } = markets[0]
        const game = mlbGames.find(
          (g) => normAbbr(g.awayTeam) === normAbbr(awayTeam) && normAbbr(g.homeTeam) === normAbbr(homeTeam)
        )
        const sched = schedule.find(
          (s) =>
            normAbbr(s.teams?.away?.team?.abbreviation ?? '') === normAbbr(awayTeam) &&
            normAbbr(s.teams?.home?.team?.abbreviation ?? '') === normAbbr(homeTeam)
        )
        let hitters = new Map<string, HitterRecord>()
        try {
          hitters = await fetchHittersForGame(awayTeam, homeTeam, season)
        } catch (e) {
          console.warn('Hitter stats failed', e)
        }
        const park = game ? getParkFactorForVenue(game.venue) : 1

        // Opposing starters: the home starter faces away hitters and vice versa.
        const starters = new Map<string, PitcherRecord | null>()
        for (const side of ['away', 'home'] as const) {
          const sid = side === 'away' ? game?.awayStarterId : game?.homeStarterId
          let rec: PitcherRecord | null = null
          if (sid) rec = await fetchPitcherAllowed(sid, season).catch(() => null)
          starters.set(side, rec)
        }
        const starterFor = (team: string | null) => {
          if (!game || !team) return null
          const facingHome = normAbbr(team) === normAbbr(game.awayTeam)
          const name = facingHome ? game.homeStarter : game.awayStarter
          const handRaw = facingHome ? game.homeStarterHand : game.awayStarterHand
          const id = facingHome ? game.homeStarterId : game.awayStarterId
          return {
            name: name === 'TBD' ? null : name,
            // Hand defaults to R in the schedule service when unknown, so only trust it with an id.
            hand: id && (handRaw === 'L' || handRaw === 'R') ? handRaw : null,
            stats: starters.get(facingHome ? 'home' : 'away') ?? null,
          }
        }

        for (const m of markets) {
          if (!m.bestOver) continue
          const key = normalizePlayerName(m.playerName)
          const id = `${date}|${m.eventId}|${key}`
          const prev = existing.get(id)
          if (prev && prev.result !== 'PENDING') continue
          const h = hitters.get(key)
          const order = battingOrderFor(game, m.playerName)
          const sp = starterFor(h?.team ?? null)
          const split = sp?.hand === 'L' ? h?.vsL : sp?.hand === 'R' ? h?.vsR : undefined
          const model = modelTotalBasesOver({
            current: h?.current ?? null,
            prior: h?.prior ?? null,
            vsHandCurrent: split?.current ?? null,
            vsHandPrior: split?.prior ?? null,
            starterCurrent: sp?.stats?.current ?? null,
            starterPrior: sp?.stats?.prior ?? null,
            starterName: sp?.name ?? null,
            starterHand: sp?.hand ?? null,
            battingOrder: order,
            parkFactor: park,
          })
          const ev2 = model.probOver * americanToDecimal(m.bestOver.price) - 1
          // Market probability: no-vig when books post both sides, else the best Over's implied prob.
          const marketProb = m.fairOverProb ?? americanToImplied(m.bestOver.price)
          existing.set(id, {
            id,
            date,
            eventId: m.eventId,
            mlbGamePk: sched?.gamePk ?? game?.id ?? null,
            awayTeam,
            homeTeam,
            playerName: m.playerName,
            mlbPlayerId: h?.id ?? null,
            team: h?.team ?? null,
            battingOrder: order,
            point: m.point,
            overPrice: m.bestOver.price,
            overBook: m.bestOver.bookKey,
            fairOverProb: m.fairOverProb,
            modelProb: model.probOver,
            edge: model.probOver - marketProb,
            ev: ev2,
            opposingStarter: sp?.name ?? null,
            starterHand: sp?.hand ?? null,
            notes: model.notes,
            // No stats found → never bet it.
            call: h ? decideCall(model.probOver, marketProb) : 'PASS',
            actualTotalBases: null,
            result: 'PENDING',
            gradedAt: null,
          })
        }
      }
      save([...existing.values()])
      setStatus(`Updated ${events.length} games.`)
    } catch (e) {
      setStatus(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }, [apiKey, save])

  const grade = useCallback(async () => {
    const graded = await gradeTbPicks(readPicks())
    save([...graded])
  }, [save])

  useEffect(() => {
    if (readPicks().some((p) => p.result === 'PENDING')) void grade()
  }, [grade])

  const today = todayYmdET()
  const todays = useMemo(
    () => picks.filter((p) => p.date === today).sort((a, b) => b.ev - a.ev),
    [picks, today]
  )
  const record = useMemo(() => computeTbRecord(picks), [picks])

  return { picks, todays, record, busy, status, requestsRemaining, hasKey: !!apiKey, refreshToday, grade }
}
