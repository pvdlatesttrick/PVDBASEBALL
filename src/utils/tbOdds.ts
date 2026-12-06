import type { OddsApiPropEvent } from '@/services/oddsApi'
import type { TbBookLine, TbPropMarket } from '@/types/tbProps'
import { normalizeTeamToAbbr } from '@/utils/teamNormalizer'

export function americanToImplied(american: number): number {
  if (american > 0) return 100 / (american + 100)
  return Math.abs(american) / (Math.abs(american) + 100)
}

export function americanToDecimal(american: number): number {
  return american > 0 ? 1 + american / 100 : 1 + 100 / Math.abs(american)
}

/** Lower-case, strip accents/punctuation/suffixes so "Ronald Acuña Jr." matches "Ronald Acuna". */
export function normalizePlayerName(name: string): string {
  return name
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[.'’,-]/g, ' ')
    .replace(/\b(jr|sr|ii|iii|iv)\b/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

/**
 * Turn one event's `batter_total_bases` response into per-player markets at `point`
 * (1.5 by default). Books that only post one side still count for best price but
 * are left out of the vig-free probability.
 */
export function parseTotalBasesEvent(event: OddsApiPropEvent, point = 1.5): TbPropMarket[] {
  const byPlayer = new Map<string, { name: string; books: TbBookLine[] }>()

  for (const book of event.bookmakers ?? []) {
    const market = book.markets.find((m) => m.key === 'batter_total_bases')
    if (!market) continue
    const lines = new Map<string, TbBookLine>()
    for (const o of market.outcomes) {
      if (o.point !== point) continue
      // Expected shape: name = Over/Under, description = player. Accept the reverse too.
      const side = /^(over|under)$/i.test(o.name) ? o.name.toLowerCase() : o.description?.toLowerCase()
      const player = /^(over|under)$/i.test(o.name) ? o.description : o.name
      if (!player || (side !== 'over' && side !== 'under')) continue
      const key = normalizePlayerName(player)
      const line = lines.get(key) ?? {
        bookKey: book.key,
        bookTitle: book.title,
        point,
        overPrice: null,
        underPrice: null,
      }
      if (side === 'over') line.overPrice = o.price
      else line.underPrice = o.price
      lines.set(key, line)
      if (!byPlayer.has(key)) byPlayer.set(key, { name: player, books: [] })
    }
    for (const [key, line] of lines) byPlayer.get(key)!.books.push(line)
  }

  const away = normalizeTeamToAbbr(event.away_team) ?? event.away_team
  const home = normalizeTeamToAbbr(event.home_team) ?? event.home_team

  const out: TbPropMarket[] = []
  for (const { name, books } of byPlayer.values()) {
    let bestOver: TbPropMarket['bestOver'] = null
    const fair: number[] = []
    for (const b of books) {
      if (b.overPrice != null) {
        if (!bestOver || americanToDecimal(b.overPrice) > americanToDecimal(bestOver.price)) {
          bestOver = { price: b.overPrice, bookKey: b.bookKey }
        }
      }
      if (b.overPrice != null && b.underPrice != null) {
        const po = americanToImplied(b.overPrice)
        const pu = americanToImplied(b.underPrice)
        fair.push(po / (po + pu))
      }
    }
    out.push({
      eventId: event.id,
      commenceTime: event.commence_time,
      awayTeam: away,
      homeTeam: home,
      playerName: name,
      point,
      books,
      bestOver,
      fairOverProb: fair.length ? fair.reduce((a, b) => a + b, 0) / fair.length : null,
    })
  }
  return out
}
