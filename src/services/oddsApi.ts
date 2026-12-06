/** Raw shapes from https://the-odds-api.com/liveapi/guides/v4/ */
export type OddsApiOutcome = {
  name: string
  price: number
  point?: number
}

export type OddsApiMarket = {
  key: string
  outcomes: OddsApiOutcome[]
}

export type OddsApiBookmaker = {
  key: string
  title: string
  markets: OddsApiMarket[]
}

export type OddsApiEvent = {
  id: string
  sport_key: string
  commence_time: string
  home_team: string
  away_team: string
  bookmakers: OddsApiBookmaker[]
}

export type OddsFetchMeta = {
  requestsUsed: number | null
  requestsRemaining: number | null
}

function readQuotaHeaders(res: Response): OddsFetchMeta {
  const used = res.headers.get('x-requests-used')
  const remaining = res.headers.get('x-requests-remaining')
  const requestsUsed = used != null ? Number(used) : null
  const requestsRemaining = remaining != null ? Number(remaining) : null
  // eslint-disable-next-line no-console -- required by spec
  console.log('[Odds API] x-requests-remaining:', remaining, 'x-requests-used:', used)
  return {
    requestsUsed: Number.isFinite(requestsUsed as number) ? requestsUsed : null,
    requestsRemaining: Number.isFinite(requestsRemaining as number) ? requestsRemaining : null,
  }
}

/**
 * Live MLB odds (US books, h2h / totals / spreads, American odds, ISO dates).
 * Key must come from `import.meta.env.VITE_ODDS_API_KEY` (see `getOddsApiKey`).
 */
export async function fetchMlbOdds(apiKey: string): Promise<{
  events: OddsApiEvent[]
  meta: OddsFetchMeta
}> {
  const url = new URL('https://api.the-odds-api.com/v4/sports/baseball_mlb/odds')
  url.searchParams.set('apiKey', apiKey)
  url.searchParams.set('regions', 'us')
  url.searchParams.set('markets', 'h2h,totals,spreads')
  url.searchParams.set('oddsFormat', 'american')
  url.searchParams.set('dateFormat', 'iso')

  const res = await fetch(url.toString())
  const meta = readQuotaHeaders(res)

  if (!res.ok) {
    const text = await res.text()
    throw new Error(`Odds API ${res.status}: ${text.slice(0, 200)}`)
  }

  const data = (await res.json()) as OddsApiEvent[]
  return { events: Array.isArray(data) ? data : [], meta }
}

/** Lightweight event listing (does not count against the Odds API quota). */
export type OddsApiEventStub = {
  id: string
  sport_key: string
  commence_time: string
  home_team: string
  away_team: string
}

export async function fetchMlbEventList(apiKey: string): Promise<OddsApiEventStub[]> {
  const url = new URL('https://api.the-odds-api.com/v4/sports/baseball_mlb/events')
  url.searchParams.set('apiKey', apiKey)
  url.searchParams.set('dateFormat', 'iso')
  const res = await fetch(url.toString())
  readQuotaHeaders(res)
  if (!res.ok) {
    const text = await res.text()
    throw new Error(`Odds API events ${res.status}: ${text.slice(0, 200)}`)
  }
  const data = (await res.json()) as OddsApiEventStub[]
  return Array.isArray(data) ? data : []
}

/**
 * Player-prop outcome. For batter props The Odds API puts Over/Under in `name`
 * and the player's name in `description`.
 */
export type OddsApiPropOutcome = OddsApiOutcome & { description?: string }

export type OddsApiPropEvent = Omit<OddsApiEvent, 'bookmakers'> & {
  bookmakers: {
    key: string
    title: string
    markets: { key: string; outcomes: OddsApiPropOutcome[] }[]
  }[]
}

/**
 * Player props for one event (`batter_total_bases` by default). Props are only
 * available per event. Cost: 1 credit per market per region per event.
 */
export async function fetchEventPlayerProps(
  apiKey: string,
  eventId: string,
  markets: string[] = ['batter_total_bases']
): Promise<{ event: OddsApiPropEvent | null; meta: OddsFetchMeta }> {
  const url = new URL(
    `https://api.the-odds-api.com/v4/sports/baseball_mlb/events/${encodeURIComponent(eventId)}/odds`
  )
  url.searchParams.set('apiKey', apiKey)
  url.searchParams.set('regions', 'us')
  url.searchParams.set('markets', markets.join(','))
  url.searchParams.set('oddsFormat', 'american')
  url.searchParams.set('dateFormat', 'iso')

  const res = await fetch(url.toString())
  const meta = readQuotaHeaders(res)
  if (res.status === 404 || res.status === 422) return { event: null, meta }
  if (!res.ok) {
    const text = await res.text()
    throw new Error(`Odds API props ${res.status}: ${text.slice(0, 200)}`)
  }
  return { event: (await res.json()) as OddsApiPropEvent, meta }
}
