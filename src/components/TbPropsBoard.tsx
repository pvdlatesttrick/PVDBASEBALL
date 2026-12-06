import { useState } from 'react'
import { useTbProps } from '@/hooks/useTbProps'
import type { TbPick } from '@/types/tbProps'

const pct = (x: number | null) => (x == null ? '—' : `${(x * 100).toFixed(1)}%`)
const price = (x: number) => (x > 0 ? `+${x}` : `${x}`)

function ResultBadge({ r, tb }: { r: TbPick['result']; tb: number | null }) {
  const cls =
    r === 'WIN'
      ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300'
      : r === 'LOSS'
        ? 'bg-rose-100 text-rose-800 dark:bg-rose-900/40 dark:text-rose-300'
        : 'bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-400'
  return (
    <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${cls}`}>
      {r}
      {tb != null ? ` (${tb} TB)` : ''}
    </span>
  )
}

export function TbPropsBoard() {
  const { todays, picks, record, busy, status, requestsRemaining, hasKey, refreshToday, grade } = useTbProps()
  const [onlyOvers, setOnlyOvers] = useState(true)
  const rows = onlyOvers ? todays.filter((p) => p.call === 'OVER') : todays
  const history = picks
    .filter((p) => p.call === 'OVER' && p.result !== 'PENDING')
    .sort((a, b) => b.date.localeCompare(a.date))
    .slice(0, 50)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          disabled={busy || !hasKey}
          onClick={() => void refreshToday()}
          className="rounded-md bg-blue-600 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
        >
          {busy ? 'Working…' : 'Pull today’s TB props'}
        </button>
        <button
          type="button"
          onClick={() => void grade()}
          className="rounded-md border border-zinc-300 px-3 py-1.5 text-sm dark:border-zinc-700"
        >
          Grade finished games
        </button>
        <label className="flex items-center gap-1.5 text-sm">
          <input type="checkbox" checked={onlyOvers} onChange={(e) => setOnlyOvers(e.target.checked)} />
          Only show picks
        </label>
        <span className="text-xs text-zinc-500">
          Costs 1 Odds API credit per game.
          {requestsRemaining != null ? ` ${requestsRemaining} credits left.` : ''}
        </span>
        {status && <span className="text-xs text-zinc-500">{status}</span>}
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label="Over 1.5 picks" value={`${record.wins}-${record.losses}`} />
        <Stat label="Units" value={`${record.units >= 0 ? '+' : ''}${record.units.toFixed(2)}`} />
        <Stat label="ROI" value={`${record.roi.toFixed(1)}%`} />
        <Stat
          label="All lines: model vs actual"
          value={`${pct(record.allLines.avgModelProb)} / ${pct(record.allLines.hitRate)}`}
        />
      </div>

      <section>
        <h2 className="mb-2 text-sm font-semibold">Today — Over 1.5 total bases</h2>
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead className="text-left text-xs uppercase text-zinc-500">
              <tr>
                <th className="py-1 pr-3">Hitter</th>
                <th className="pr-3">Game</th>
                <th className="pr-3">Slot</th>
                <th className="pr-3">Best Over</th>
                <th className="pr-3">Market</th>
                <th className="pr-3">Model</th>
                <th className="pr-3">Edge</th>
                <th className="pr-3">EV</th>
                <th className="pr-3">Call</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 && (
                <tr>
                  <td colSpan={10} className="py-3 text-zinc-500">
                    {todays.length === 0 ? 'No lines pulled today yet.' : 'The model is not above the market on any hitter today.'}
                  </td>
                </tr>
              )}
              {rows.map((p) => (
                <tr key={p.id} className="border-t border-zinc-200 dark:border-zinc-800">
                  <td className="py-1 pr-3 font-medium" title={p.notes?.join('\n')}>
                    {p.playerName}
                    {p.opposingStarter && (
                      <div className="text-xs font-normal text-zinc-500">
                        vs {p.opposingStarter}
                        {p.starterHand ? ` (${p.starterHand}HP)` : ''}
                      </div>
                    )}
                  </td>
                  <td className="pr-3">
                    {p.awayTeam} @ {p.homeTeam}
                  </td>
                  <td className="pr-3">{p.battingOrder ?? '?'}</td>
                  <td className="pr-3">
                    {price(p.overPrice)} <span className="text-xs text-zinc-500">{p.overBook}</span>
                  </td>
                  <td className="pr-3">{pct(p.fairOverProb)}</td>
                  <td className="pr-3">{pct(p.modelProb)}</td>
                  <td className="pr-3">{p.edge == null ? '—' : `${(p.edge * 100).toFixed(1)} pts`}</td>
                  <td className="pr-3">{(p.ev * 100).toFixed(1)}%</td>
                  <td className="pr-3">{p.call}</td>
                  <td>
                    <ResultBadge r={p.result} tb={p.actualTotalBases} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {history.length > 0 && (
        <section>
          <h2 className="mb-2 text-sm font-semibold">Recent graded picks</h2>
          <ul className="space-y-1 text-sm">
            {history.map((p) => (
              <li key={p.id} className="flex gap-3">
                <span className="w-24 text-zinc-500">{p.date}</span>
                <span className="w-48">{p.playerName}</span>
                <span className="w-16">{price(p.overPrice)}</span>
                <ResultBadge r={p.result} tb={p.actualTotalBases} />
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
      <div className="text-xs text-zinc-500">{label}</div>
      <div className="text-lg font-semibold">{value}</div>
    </div>
  )
}
