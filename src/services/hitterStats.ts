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
}

type StatJson = {
  plateAppearances?: number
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
  if (!s || !s.plateAppearances) return null
  return {
    pa: s.plateAppearances,
    hits: s.hits ?? 0,
    doubles: s.doubles ?? 0,
    triples: s.triples ?? 0,
    hr: s.homeRuns ?? 0,
  }
}

async function seasonHitting(ids: number[], season: number): Promise<Map<number, HittingCounts>> {
  const out = new Map<number, HittingCounts>()
  for (let i = 0; i < ids.length; i += 50) {
    const chunk = ids.slice(i, i + 50)
    const url = `${BASE}/people?personIds=${chunk.join(',')}&hydrate=stats(group=[hitting],type=[season],season=${season})`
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
  const [cur, prev] = await Promise.all([seasonHitting(pid, season), seasonHitting(pid, season - 1)])
  const out = new Map<string, HitterRecord>()
  for (const p of people) {
    out.set(normalizePlayerName(p.name), {
      ...p,
      current: cur.get(p.id) ?? null,
      prior: prev.get(p.id) ?? null,
    })
  }
  return out
}
