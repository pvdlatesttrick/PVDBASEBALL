/**
 * Real hitter counting stats from the MLB Stats API (no key needed), used by the
 * total-bases model. Looks up both teams' active rosters, then season stats.
 */
import type { HittingCounts } from '@/utils/tbModel'
import { normalizePlayerName } from '@/utils/tbOdds'
import { normAbbr } from '@/utils/gradingService'

const BASE = 'https://statsapi.mlb.com/api/v1'

export type HitterRecord = {
  id: number
  name: string
  team: string
  current: HittingCounts | null
  prior: HittingCounts | null
  vsL: { current: HittingCounts | null; prior: HittingCounts | null }
  vsR: { current: HittingCounts | null; prior: HittingCounts | null }
}

type StatJson = {
  plateAppearances?: number
  battersFaced?: number
  hits?: number
  doubles?: number
  triples?: number
  homeRuns?: number
}

let teamIdCache: Map<string, number> | null = null

async function teamIds(): Promise<Map<string, number>> {
  if (teamIdCache) return teamIdCache
  const res = await fetch(`${BASE}/teams?sportId=1`)
  if (!res.ok) throw new Error(`MLB teams ${res.status}`)
  const j = (await res.json()) as { teams?: { id: number; abbreviation?: string }[] }
  teamIdCache = new Map()
  for (const t of j.teams ?? []) {
    if (t.abbreviation) teamIdCache.set(normAbbr(t.abbreviation), t.id)
  }
  return teamIdCache
}

function toCounts(s: StatJson | undefined): HittingCounts | null {
  const pa = s?.plateAppearances ?? s?.battersFaced
  if (!s || !pa) return null
  return {
    pa,
    hits: s.hits ?? 0,
    doubles: s.doubles ?? 0,
    triples: s.triples ?? 0,
    hr: s.homeRuns ?? 0,
  }
}

async function seasonStats(
  ids: number[],
  season: number,
  group: 'hitting' | 'pitching'
): Promise<Map<number, HittingCounts>> {
  const out = new Map<number, HittingCounts>()
  for (let i = 0; i < ids.length; i += 50) {
    const chunk = ids.slice(i, i + 50)
    const url = `${BASE}/people?personIds=${chunk.join(',')}&hydrate=stats(group=[${group}],type=[season],season=${season})`
    const res = await fetch(url)
    if (!res.ok) continue
    const j = (await res.json()) as {
      people?: { id: number; stats?: { splits?: { stat?: StatJson }[] }[] }[]
    }
    for (const p of j.people ?? []) {
      // Traded players can return per-team splits plus a total; the total has the most PA.
      const splits = p.stats?.[0]?.splits ?? []
      let best: StatJson | undefined
      for (const s of splits) {
        if ((s.stat?.plateAppearances ?? 0) > (best?.plateAppearances ?? 0)) best = s.stat
      }
      const c = toCounts(best)
      if (c) out.set(p.id, c)
    }
  }
  return out
}

type Splits = Map<number, { vl: HittingCounts | null; vr: HittingCounts | null }>

/** Hitters' season stats vs left- and right-handed pitchers. */
async function seasonPlatoonSplits(ids: number[], season: number): Promise<Splits> {
  const out: Splits = new Map()
  for (let i = 0; i < ids.length; i += 50) {
    const chunk = ids.slice(i, i + 50)
    const url = `${BASE}/people?personIds=${chunk.join(',')}&hydrate=stats(group=[hitting],type=[statSplits],sitCodes=[vl,vr],season=${season})`
    const res = await fetch(url)
    if (!res.ok) continue
    const j = (await res.json()) as {
      people?: { id: number; stats?: { splits?: { split?: { code?: string }; stat?: StatJson }[] }[] }[]
    }
    for (const p of j.people ?? []) {
      const row = { vl: null as HittingCounts | null, vr: null as HittingCounts | null }
      for (const s of p.stats?.[0]?.splits ?? []) {
        if (s.split?.code === 'vl') row.vl = toCounts(s.stat)
        if (s.split?.code === 'vr') row.vr = toCounts(s.stat)
      }
      out.set(p.id, row)
    }
  }
  return out
}

export type PitcherRecord = { id: number; current: HittingCounts | null; prior: HittingCounts | null }

/** A starter's allowed hits by type, this season and last (pa = batters faced). */
export async function fetchPitcherAllowed(id: number, season: number): Promise<PitcherRecord> {
  const [cur, prev] = await Promise.all([
    seasonStats([id], season, 'pitching'),
    seasonStats([id], season - 1, 'pitching'),
  ])
  return { id, current: cur.get(id) ?? null, prior: prev.get(id) ?? null }
}

/** Hitters on both teams' active rosters, keyed by normalized name. */
export async function fetchHittersForGame(
  awayAbbr: string,
  homeAbbr: string,
  season: number
): Promise<Map<string, HitterRecord>> {
  const ids = await teamIds()
  const people: { id: number; name: string; team: string }[] = []
  for (const abbr of [awayAbbr, homeAbbr]) {
    const teamId = ids.get(normAbbr(abbr))
    if (!teamId) continue
    const res = await fetch(`${BASE}/teams/${teamId}/roster?rosterType=active&season=${season}`)
    if (!res.ok) continue
    const j = (await res.json()) as {
      roster?: { person: { id: number; fullName: string }; position?: { abbreviation?: string } }[]
    }
    for (const r of j.roster ?? []) {
      if (r.position?.abbreviation === 'P') continue
      people.push({ id: r.person.id, name: r.person.fullName, team: normAbbr(abbr) })
    }
  }
  const pid = people.map((p) => p.id)
  const [cur, prev, splitCur, splitPrev] = await Promise.all([
    seasonStats(pid, season, 'hitting'),
    seasonStats(pid, season - 1, 'hitting'),
    seasonPlatoonSplits(pid, season).catch(() => new Map() as Splits),
    seasonPlatoonSplits(pid, season - 1).catch(() => new Map() as Splits),
  ])
  const out = new Map<string, HitterRecord>()
  for (const p of people) {
    out.set(normalizePlayerName(p.name), {
      ...p,
      current: cur.get(p.id) ?? null,
      prior: prev.get(p.id) ?? null,
      vsL: { current: splitCur.get(p.id)?.vl ?? null, prior: splitPrev.get(p.id)?.vl ?? null },
      vsR: { current: splitCur.get(p.id)?.vr ?? null, prior: splitPrev.get(p.id)?.vr ?? null },
    })
  }
  return out
}
