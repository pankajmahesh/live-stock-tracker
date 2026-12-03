import { useEffect, useState } from 'react'

// US stocks, indices and ETFs from the backend's cached quote feed (refreshed every 15 minutes).
// Grouped by segment (theme), with the area (country or region) shown on each row.
// Prices are in US dollars. Rows are market data only, not recommendations.

const API = 'http://localhost:8000/api/us-market'
const REFRESH_MS = 15 * 60 * 1000

type Row = {
  segment: string
  area: string
  symbol: string
  name: string
  price: number | null
  prevClose: number | null
  changePct: number | null
  volume: number | null
}

const fmtPrice = (v: number | null) => (v === null ? '-' : `$${v.toFixed(2)}`)
const fmtChange = (v: number | null) => (v === null ? '-' : `${v > 0 ? '+' : ''}${v.toFixed(2)}%`)
const fmtVolume = (v: number | null) => {
  if (v === null) return '-'
  if (v >= 1e9) return `${(v / 1e9).toFixed(2)}B`
  if (v >= 1e6) return `${(v / 1e6).toFixed(2)}M`
  if (v >= 1e3) return `${(v / 1e3).toFixed(1)}K`
  return String(v)
}

export default function UsStocksPanel() {
  const [rows, setRows] = useState<Row[]>([])
  const [segments, setSegments] = useState<string[]>([])
  const [asOf, setAsOf] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const load = () => {
    fetch(API)
      .then(r => r.json())
      .then(d => {
        if (d.status !== 'ok') throw new Error(d.error || 'US quotes unavailable')
        setRows(d.rows ?? [])
        setSegments(d.segments ?? [])
        setAsOf(d.asOf ?? null)
        setError(null)
      })
      .catch(e => setError(e.message || 'Could not load US stocks'))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
    const id = setInterval(load, REFRESH_MS)
    return () => clearInterval(id)
  }, [])

  // Group rows by segment, keeping the backend's segment order
  const groups = segments
    .map(seg => ({ seg, items: rows.filter(r => r.segment === seg) }))
    .filter(g => g.items.length > 0)

  const th = 'py-2 pr-4 text-left text-gray-600 font-medium'
  const thNum = 'py-2 pr-4 text-right text-gray-600 font-medium'

  return (
    <div className="bg-white border rounded-lg p-6 mb-8">
      <div className="flex items-baseline justify-between mb-4">
        <h2 className="text-xl font-semibold text-gray-900">US Stocks</h2>
        <span className="text-xs text-gray-500">
          {asOf ? `Updated ${new Date(asOf).toLocaleTimeString()} · refreshes every 15 min` : ''}
        </span>
      </div>

      {loading && <div className="text-sm text-gray-600">Loading US quotes…</div>}
      {error && <div className="text-sm text-red-700">{error}</div>}

      {!loading && !error && groups.map(g => (
        <div key={g.seg} className="mb-6 last:mb-0">
          <div className="text-sm font-semibold text-gray-800 mb-2">
            {g.seg} <span className="text-xs font-normal text-gray-500">({g.items.length})</span>
          </div>
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead>
                <tr className="border-b">
                  <th className={th}>Symbol</th>
                  <th className={th}>Name</th>
                  <th className={th}>Area</th>
                  <th className={thNum}>Price</th>
                  <th className={thNum}>Change</th>
                  <th className={thNum}>Volume</th>
                </tr>
              </thead>
              <tbody>
                {g.items.map(r => (
                  <tr key={r.symbol} className="border-b last:border-0">
                    <td className="py-2 pr-4 font-semibold">{r.symbol}</td>
                    <td className="py-2 pr-4 text-gray-700">{r.name}</td>
                    <td className="py-2 pr-4 text-gray-600">{r.area}</td>
                    <td className="py-2 pr-4 text-right">{fmtPrice(r.price)}</td>
                    <td className={`py-2 pr-4 text-right ${(r.changePct ?? 0) >= 0 ? 'text-green-700' : 'text-red-700'}`}>{fmtChange(r.changePct)}</td>
                    <td className="py-2 text-right text-gray-700">{fmtVolume(r.volume)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
    </div>
  )
}
