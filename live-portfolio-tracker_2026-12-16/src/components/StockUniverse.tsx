import { useCallback, useEffect, useRef, useState } from 'react'
import type { CSSProperties } from 'react'

// Stock Universe: every stock, sorted by quality by default, 15 at a time (loads more on scroll).
// Left panel: quality checklist and segment filter. Verdict and conviction come from nemotron-3-super.
// Undervalued = PEG above 0 and below 1.0. Rows are candidates, not validated signals.

const API = 'http://localhost:8000/api/universe'
const PAGE = 15

type Row = {
  symbol: string
  company: string | null
  sector: string | null
  segment: string | null
  price: number | null
  quality: number | null
  pb: number | null
  roe: number | null
  roce: number | null
  de: number | null
  promoter: number | null
  opm: number | null
  npm: number | null
  pe: number | null
  peg: number | null
  undervalued: boolean
  conviction: number | null
  verdict: string | null
}

type Checklist = { capital: boolean; safety: boolean; pricing: boolean; governance: boolean; valuation: boolean }

type Filters = {
  symbol: string
  sector: string
  segment: string
  verdict: string
  undervalued: boolean
  checklist: Checklist
  quality_min: string; quality_max: string
  price_min: string; price_max: string
  pb_min: string; pb_max: string
  roe_min: string; roe_max: string
  pe_min: string; pe_max: string
  peg_min: string; peg_max: string
}

const EMPTY_CHECKLIST: Checklist = { capital: false, safety: false, pricing: false, governance: false, valuation: false }

const EMPTY: Filters = {
  symbol: '', sector: '', segment: '', verdict: '', undervalued: false, checklist: EMPTY_CHECKLIST,
  quality_min: '', quality_max: '', price_min: '', price_max: '',
  pb_min: '', pb_max: '', roe_min: '', roe_max: '', pe_min: '', pe_max: '', peg_min: '', peg_max: '',
}

// Thresholds for the Quality checklist (from the summary checklist). P/E range is our assumption; change it here.
const PE_MAX_REASONABLE = 25

const SEGMENTS = [
  'Banking', 'NBFC & Lending', 'Insurance', 'Asset Management & Broking', 'Information Technology',
  'Pharma & Healthcare', 'Consumer Goods (FMCG)', 'Retail & E-commerce', 'Automobile & Auto Ancillaries',
  'Capital Goods & Engineering', 'Power & Utilities', 'Oil, Gas & Fuel', 'Metals & Mining', 'Chemicals',
  'Cement & Building Materials', 'Real Estate', 'Telecom & Media', 'Textiles & Apparel',
  'Agriculture & Food Processing', 'Logistics & Transport', 'Hospitality & Travel', 'Other',
]

const NUMERIC: { key: keyof Row; label: string; prefix: string }[] = [
  { key: 'quality', label: 'Quality', prefix: 'quality' },
  { key: 'price', label: 'Price (₹)', prefix: 'price' },
  { key: 'pb', label: 'P/B', prefix: 'pb' },
  { key: 'roe', label: 'ROE %', prefix: 'roe' },
  { key: 'pe', label: 'P/E', prefix: 'pe' },
  { key: 'peg', label: 'PEG', prefix: 'peg' },
]

const VERDICT_COLOR: Record<string, string> = { BUY: '#15803d', HOLD: '#a16207', SELL: '#b91c1c' }

const fmt = (v: number | null, d = 2) => (v === null || v === undefined ? '-' : v.toFixed(d))
const pct = (v: number | null) => (v === null || v === undefined ? '-' : `${(v * 100).toFixed(1)}%`)

// Checklist -> query parameters. Each item sets the thresholds it tests.
function checklistParams(c: Checklist): Record<string, string> {
  const p: Record<string, string> = {}
  if (c.capital) { p.roce_min = '15'; p.roe_min = '15' }
  if (c.safety) { p.de_max = '0.5' }
  if (c.pricing) { p.opm_min = '0.15'; p.npm_min = '0.10' }
  if (c.governance) { p.promoter_min = '50' }
  if (c.valuation) { p.pe_min = '0'; p.pe_max = String(PE_MAX_REASONABLE) }
  return p
}

const CHECKLIST_ITEMS: { key: keyof Checklist; metric: string; test: string }[] = [
  { key: 'capital', metric: 'Capital efficiency', test: 'ROCE and ROE above 15%' },
  { key: 'safety', metric: 'Safety', test: 'Debt to equity below 0.5' },
  { key: 'pricing', metric: 'Pricing power', test: 'OPM above 15% and NPM above 10%' },
  { key: 'governance', metric: 'Governance', test: 'Promoter holding above 50%' },
  { key: 'valuation', metric: 'Valuation', test: `P/E between 0 and ${PE_MAX_REASONABLE}` },
]

type PriceMove = {
  symbol: string
  company: string
  price: number
  prev_close: number
  prev_close_date: string
  move_pct: number
}

type Bucket = {
  bucket: 'large' | 'mid' | 'small'
  stocks: number
  up: number
  down: number
  median_move: number | null
  avg_move: number | null
}

const BUCKET_LABEL: Record<Bucket['bucket'], string> = {
  large: 'Large cap (≥ ₹20,000 cr)',
  mid: 'Mid cap (₹5,000 to 20,000 cr)',
  small: 'Small cap (< ₹5,000 cr)',
}

// Alert banner: market breadth by market-cap bucket, plus stocks at least 5% away from the last close before today.
// Alert only; it does not change any score or rank.
function PriceMoveBanner() {
  const [moves, setMoves] = useState<PriceMove[]>([])
  const [buckets, setBuckets] = useState<Bucket[]>([])
  const [basis, setBasis] = useState<string | null>(null)
  const [open, setOpen] = useState(false)

  useEffect(() => {
    let alive = true
    const load = () => {
      fetch('http://localhost:8000/api/price-moves?threshold=5')
        .then(r => r.json())
        .then(d => { if (alive) setMoves(d.rows ?? []) })
        .catch(() => { /* backend down: keep the last result, the page itself shows the error */ })
      fetch('http://localhost:8000/api/price-breadth')
        .then(r => r.json())
        .then(d => { if (alive) { setBuckets(d.buckets ?? []); setBasis(d.basis ?? null) } })
        .catch(() => { /* as above */ })
    }
    load()
    const t = setInterval(load, 60000)
    return () => { alive = false; clearInterval(t) }
  }, [])

  if (moves.length === 0 && buckets.length === 0) return null
  const basisDate = basis ?? (moves[0]?.prev_close_date ?? '')

  return (
    <div style={{ border: '1px solid #fde68a', background: '#fffbeb', borderRadius: 8, padding: '8px 12px', marginBottom: 12, fontSize: 13 }}>
      {buckets.length > 0 && (
        <table style={{ borderCollapse: 'collapse', width: '100%', marginBottom: 8, fontSize: 12 }}>
          <thead>
            <tr style={{ textAlign: 'left', color: '#6b7280' }}>
              <th style={{ padding: '4px 8px' }}>Market breadth vs {basisDate} close</th>
              <th style={{ padding: '4px 8px', textAlign: 'right' }}>Stocks</th>
              <th style={{ padding: '4px 8px', textAlign: 'right' }}>Up</th>
              <th style={{ padding: '4px 8px', textAlign: 'right' }}>Down</th>
              <th style={{ padding: '4px 8px', textAlign: 'right' }}>Median move</th>
              <th style={{ padding: '4px 8px', textAlign: 'right' }}>Average move</th>
            </tr>
          </thead>
          <tbody>
            {buckets.map(b => (
              <tr key={b.bucket} style={{ borderTop: '1px solid #fde68a' }}>
                <td style={{ padding: '4px 8px', fontWeight: 600 }}>{BUCKET_LABEL[b.bucket]}</td>
                <td style={{ padding: '4px 8px', textAlign: 'right' }}>{b.stocks}</td>
                <td style={{ padding: '4px 8px', textAlign: 'right', color: '#15803d' }}>{b.up}</td>
                <td style={{ padding: '4px 8px', textAlign: 'right', color: '#b91c1c' }}>{b.down}</td>
                <td style={{ padding: '4px 8px', textAlign: 'right', color: (b.median_move ?? 0) >= 0 ? '#15803d' : '#b91c1c', fontWeight: 600 }}>
                  {b.median_move == null ? '-' : `${b.median_move >= 0 ? '+' : ''}${b.median_move.toFixed(2)}%`}
                </td>
                <td style={{ padding: '4px 8px', textAlign: 'right', color: (b.avg_move ?? 0) >= 0 ? '#15803d' : '#b91c1c' }}>
                  {b.avg_move == null ? '-' : `${b.avg_move >= 0 ? '+' : ''}${b.avg_move.toFixed(2)}%`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
        <span>
          <strong>{moves.length} stocks</strong> moved 5% or more from the {basisDate} close (live sheet price).
        </span>
        <button onClick={() => setOpen(o => !o)} style={{ fontSize: 12, cursor: 'pointer', padding: '2px 8px' }}>
          {open ? 'Hide' : 'Show'}
        </button>
      </div>
      {open && (
        <table style={{ borderCollapse: 'collapse', width: '100%', marginTop: 8, fontSize: 12 }}>
          <thead>
            <tr style={{ textAlign: 'left', color: '#6b7280' }}>
              <th style={{ padding: '4px 8px' }}>Symbol</th>
              <th style={{ padding: '4px 8px' }}>Company</th>
              <th style={{ padding: '4px 8px', textAlign: 'right' }}>Price</th>
              <th style={{ padding: '4px 8px', textAlign: 'right' }}>Prev close</th>
              <th style={{ padding: '4px 8px', textAlign: 'right' }}>Move</th>
            </tr>
          </thead>
          <tbody>
            {moves.slice(0, 10).map(m => (
              <tr key={m.symbol} style={{ borderTop: '1px solid #fde68a' }}>
                <td style={{ padding: '4px 8px', fontWeight: 600 }}>{m.symbol}</td>
                <td style={{ padding: '4px 8px' }}>{m.company}</td>
                <td style={{ padding: '4px 8px', textAlign: 'right' }}>₹{m.price.toFixed(2)}</td>
                <td style={{ padding: '4px 8px', textAlign: 'right' }}>₹{m.prev_close.toFixed(2)}</td>
                <td style={{ padding: '4px 8px', textAlign: 'right', color: m.move_pct >= 0 ? '#15803d' : '#b91c1c', fontWeight: 600 }}>
                  {m.move_pct >= 0 ? '+' : ''}{m.move_pct.toFixed(2)}%
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

export default function StockUniverse() {
  const [rows, setRows] = useState<Row[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [filters, setFilters] = useState<Filters>(EMPTY)
  const [applied, setApplied] = useState<Filters>(EMPTY)
  const [sort, setSort] = useState('quality')
  const [dir, setDir] = useState<'asc' | 'desc'>('desc')
  const sentinel = useRef<HTMLDivElement | null>(null)
  const scroller = useRef<HTMLDivElement | null>(null)
  // Bumped on every filter or sort change, so a page that was requested before the change is dropped
  const generation = useRef(0)

  // Debounce filter typing so the query runs after the user pauses.
  // A filter change also puts the list back in quality order, highest first, so the top matches show first.
  useEffect(() => {
    const t = setTimeout(() => {
      setApplied(filters)
      setSort('quality')
      setDir('desc')
    }, 300)
    return () => clearTimeout(t)
  }, [filters])

  const buildUrl = useCallback((offset: number) => {
    const p = new URLSearchParams({ offset: String(offset), limit: String(PAGE), sort, dir })
    const a = applied
    if (a.symbol) p.set('symbol', a.symbol)
    if (a.sector) p.set('sector', a.sector)
    if (a.segment) p.set('segment', a.segment)
    if (a.verdict) p.set('verdict', a.verdict)
    if (a.undervalued) p.set('undervalued', 'true')
    for (const [k, v] of Object.entries(checklistParams(a.checklist))) p.set(k, v)
    for (const f of NUMERIC) {
      const lo = a[`${f.prefix}_min` as keyof Filters] as string
      const hi = a[`${f.prefix}_max` as keyof Filters] as string
      if (lo) p.set(`${f.prefix}_min`, lo)
      if (hi) p.set(`${f.prefix}_max`, hi)
    }
    return `${API}?${p.toString()}`
  }, [applied, sort, dir])

  // Reload from the first page whenever filters or sort change
  useEffect(() => {
    const gen = ++generation.current
    setLoading(true)
    setError(null)
    fetch(buildUrl(0))
      .then(r => r.json())
      .then(d => {
        if (gen !== generation.current) return
        setRows(d.rows ?? [])
        setTotal(d.total ?? 0)
      })
      .catch(() => { if (gen === generation.current) setError('Could not load the stock list. Is the backend running on port 8000?') })
      .finally(() => { if (gen === generation.current) setLoading(false) })
  }, [buildUrl])

  // Load the next 15 rows. Drops the result if the filters changed while it was loading.
  const loadMore = useCallback(() => {
    if (loading || rows.length >= total) return
    const gen = generation.current
    setLoading(true)
    fetch(buildUrl(rows.length))
      .then(r => r.json())
      .then(d => { if (gen === generation.current) setRows(prev => [...prev, ...(d.rows ?? [])]) })
      .catch(() => { if (gen === generation.current) setError('Could not load more stocks.') })
      .finally(() => { if (gen === generation.current) setLoading(false) })
  }, [loading, rows.length, total, buildUrl])

  // Load the next page when the bottom row is in view (checked against the table's own scroll area)
  useEffect(() => {
    const el = sentinel.current
    if (!el) return
    const obs = new IntersectionObserver(entries => {
      if (entries[0].isIntersecting) loadMore()
    }, { root: scroller.current, rootMargin: '150px' })
    obs.observe(el)
    return () => obs.disconnect()
  }, [loadMore])

  const sortBy = (key: string) => {
    if (sort === key) setDir(dir === 'desc' ? 'asc' : 'desc')
    else { setSort(key); setDir(key === 'symbol' || key === 'verdict' || key === 'segment' ? 'asc' : 'desc') }
  }

  const arrow = (key: string) => (sort === key ? (dir === 'desc' ? ' ▼' : ' ▲') : '')

  const th: CSSProperties = { padding: '8px 10px', textAlign: 'left', borderBottom: '1px solid #e5e7eb', cursor: 'pointer', whiteSpace: 'nowrap', background: '#f9fafb', position: 'sticky', top: 0 }
  const td: CSSProperties = { padding: '8px 10px', borderBottom: '1px solid #f1f5f9', whiteSpace: 'nowrap', fontSize: 14 }
  const input: CSSProperties = { width: '100%', minWidth: 56, padding: '4px 6px', fontSize: 12, border: '1px solid #d1d5db', borderRadius: 4, boxSizing: 'border-box' }

  const set = (k: keyof Filters, v: string | boolean) => setFilters(f => ({ ...f, [k]: v }))
  const toggle = (k: keyof Checklist) => setFilters(f => ({ ...f, checklist: { ...f.checklist, [k]: !f.checklist[k] } }))
  const clearAll = () => setFilters(EMPTY)
  const activeCount = Object.values(filters.checklist).filter(Boolean).length + (filters.segment ? 1 : 0)

  const panel: CSSProperties = { width: 250, flexShrink: 0, padding: 12, border: '1px solid #e5e7eb', borderRadius: 8, background: '#ffffff', alignSelf: 'flex-start', position: 'sticky', top: 16 }
  const group: CSSProperties = { marginBottom: 14 }
  const groupTitle: CSSProperties = { fontSize: 12, fontWeight: 700, color: '#374151', textTransform: 'uppercase', letterSpacing: 0.4, marginBottom: 6 }

  return (
    <div style={{ padding: 16, fontFamily: 'system-ui, sans-serif', display: 'flex', gap: 16, alignItems: 'flex-start' }}>
      <aside style={panel}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
          <strong style={{ fontSize: 15 }}>Filters</strong>
          <button onClick={clearAll} disabled={activeCount === 0 && !filters.undervalued && !filters.verdict} style={{ fontSize: 12, cursor: 'pointer', padding: '2px 8px' }}>Clear</button>
        </div>

        <div style={group}>
          <div style={groupTitle}>Quality checklist</div>
          {CHECKLIST_ITEMS.map(item => (
            <label key={item.key} style={{ display: 'flex', gap: 8, alignItems: 'flex-start', fontSize: 13, marginBottom: 8, cursor: 'pointer' }}>
              <input type="checkbox" checked={filters.checklist[item.key]} onChange={() => toggle(item.key)} style={{ marginTop: 2 }} />
              <span>
                <strong>{item.metric}</strong>
                <br />
                <span style={{ color: '#6b7280', fontSize: 12 }}>{item.test}</span>
              </span>
            </label>
          ))}
          <div style={{ marginTop: 6, padding: 8, background: '#f9fafb', borderRadius: 6, fontSize: 12, color: '#6b7280' }}>
            EV/EBITDA is not stored yet, so this check is not available.
          </div>
        </div>

        <div style={group}>
          <div style={groupTitle}>Business segment</div>
          <select style={{ ...input, minWidth: 0, padding: '6px 8px', fontSize: 13 }} value={filters.segment} onChange={e => set('segment', e.target.value)}>
            <option value="">All segments</option>
            {SEGMENTS.map(s => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>

        <div style={group}>
          <div style={groupTitle}>Verdict and other</div>
          <select style={{ ...input, minWidth: 0, padding: '6px 8px', fontSize: 13, marginBottom: 8 }} value={filters.verdict} onChange={e => set('verdict', e.target.value)}>
            <option value="">All verdicts</option>
            <option value="BUY">BUY</option>
            <option value="HOLD">HOLD</option>
            <option value="SELL">SELL</option>
          </select>
          <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13 }}>
            <input type="checkbox" checked={filters.undervalued} onChange={e => set('undervalued', e.target.checked)} />
            Undervalued only (PEG above 0 and below 1.0)
          </label>
        </div>
      </aside>

      <div style={{ flex: 1, minWidth: 0 }}>
        <PriceMoveBanner />
        <h2 style={{ margin: '0 0 4px' }}>Stock Universe</h2>
        <p style={{ margin: '0 0 12px', color: '#6b7280', fontSize: 13 }}>
          {total} stocks{activeCount > 0 ? ` (${activeCount} filter${activeCount > 1 ? 's' : ''} on)` : ''}. Sorted by {sort}, {dir === 'desc' ? 'highest first' : 'lowest first'}. Candidates, not validated signals.
        </p>

        <div ref={scroller} style={{ overflowX: 'auto', maxHeight: '75vh', overflowY: 'auto', border: '1px solid #e5e7eb', borderRadius: 8 }}>
          <table style={{ borderCollapse: 'collapse', width: '100%', minWidth: 1500 }}>
            <thead>
              <tr>
                <th style={th} onClick={() => sortBy('symbol')}>Symbol{arrow('symbol')}</th>
                <th style={th}>Company</th>
                <th style={th} onClick={() => sortBy('segment')}>Segment{arrow('segment')}</th>
                {NUMERIC.map(f => (
                  <th key={f.key} style={th} onClick={() => sortBy(f.prefix)}>
                    {f.label}{arrow(f.prefix)}
                  </th>
                ))}
                <th style={th} onClick={() => sortBy('roce')}>ROCE %{arrow('roce')}</th>
                <th style={th} onClick={() => sortBy('de')}>D/E{arrow('de')}</th>
                <th style={th} onClick={() => sortBy('promoter')}>Promoter{arrow('promoter')}</th>
                <th style={th} onClick={() => sortBy('opm')}>OPM{arrow('opm')}</th>
                <th style={th} onClick={() => sortBy('npm')}>NPM{arrow('npm')}</th>
                <th style={th} onClick={() => sortBy('conviction')}>Conviction / Verdict{arrow('conviction')}</th>
              </tr>
              <tr>
                <th style={{ ...th, cursor: 'default' }}><input style={input} placeholder="filter" value={filters.symbol} onChange={e => set('symbol', e.target.value)} /></th>
                <th style={{ ...th, cursor: 'default' }} />
                <th style={{ ...th, cursor: 'default' }} />
                {NUMERIC.map(f => (
                  <th key={f.key} style={{ ...th, cursor: 'default' }}>
                    <div style={{ display: 'flex', gap: 2 }}>
                      <input style={input} placeholder="min" value={filters[`${f.prefix}_min` as keyof Filters] as string} onChange={e => set(`${f.prefix}_min` as keyof Filters, e.target.value)} />
                      <input style={input} placeholder="max" value={filters[`${f.prefix}_max` as keyof Filters] as string} onChange={e => set(`${f.prefix}_max` as keyof Filters, e.target.value)} />
                    </div>
                  </th>
                ))}
                <th style={{ ...th, cursor: 'default' }} />
                <th style={{ ...th, cursor: 'default' }} />
                <th style={{ ...th, cursor: 'default' }} />
                <th style={{ ...th, cursor: 'default' }} />
                <th style={{ ...th, cursor: 'default' }} />
                <th style={{ ...th, cursor: 'default' }} />
              </tr>
            </thead>
            <tbody>
              {rows.map(r => (
                <tr key={r.symbol}>
                  <td style={{ ...td, fontWeight: 600 }}>{r.symbol}</td>
                  <td style={td}>{r.company ?? '-'}</td>
                  <td style={td}>{r.segment ?? '-'}</td>
                  <td style={td}>{fmt(r.quality, 1)}</td>
                  <td style={td}>{r.price === null ? '-' : `₹${fmt(r.price)}`}</td>
                  <td style={td}>{fmt(r.pb)}</td>
                  <td style={td}>{fmt(r.roe, 1)}</td>
                  <td style={td}>{fmt(r.pe, 1)}</td>
                  <td style={td}>
                    {fmt(r.peg)}{' '}
                    {r.undervalued && (
                      <span title="PEG above 0 and below 1.0" style={{ marginLeft: 4, padding: '1px 6px', borderRadius: 10, fontSize: 11, background: '#dcfce7', color: '#166534' }}>
                        Undervalued
                      </span>
                    )}
                  </td>
                  <td style={td}>{fmt(r.roce, 1)}</td>
                  <td style={td}>{fmt(r.de, 2)}</td>
                  <td style={td}>{r.promoter === null ? '-' : `${fmt(r.promoter, 1)}%`}</td>
                  <td style={td}>{pct(r.opm)}</td>
                  <td style={td}>{pct(r.npm)}</td>
                  <td style={td}>
                    {r.conviction === null ? '-' : fmt(r.conviction, 0)}
                    {' '}
                    {r.verdict && (
                      <strong style={{ color: VERDICT_COLOR[r.verdict] ?? '#374151' }}>{r.verdict}</strong>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div ref={sentinel} style={{ padding: 12, textAlign: 'center', color: '#6b7280', fontSize: 13 }}>
            <div>Showing {rows.length} of {total}</div>
            {error && <div style={{ color: '#b91c1c', marginTop: 4 }}>{error}</div>}
            <div style={{ marginTop: 6 }}>
              {loading ? 'Loading…' : rows.length >= total ? 'End of list' : (
                <button onClick={loadMore} style={{ padding: '4px 12px', fontSize: 13, cursor: 'pointer' }}>Load next 15</button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
