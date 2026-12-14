import { useEffect, useMemo, useRef, useState } from 'react';
import { AgCharts, AllCommunityModule, ModuleRegistry } from 'ag-charts-community';

// AG Charts v14 refuses to draw until its modules are registered. Community edition: all free modules.
ModuleRegistry.registerModules([AllCommunityModule]);

type HpeStock = {
  rank: number;
  symbol: string;
  company_name: string | null;
  current_pe: number | null;
  hist_median_pe: number | null;
  peg_ratio: number | null;
  opm_pct: number | null;
  eps_cagr_3y_pct: number | null;
  profit_growth_pct: number | null;
  roce_latest_pct: number | null;
  roce_3y_ago_pct: number | null;
};
type HpeResponse = { as_of: string | null; qualifying: number; stocks: HpeStock[] };
type DailyPoint = { date: string; pe: number; close: number };
type AnnualPoint = { date: string; opm: number | null; profit_growth: number | null };
type DailyResponse = { status: string; series: DailyPoint[]; annual: AnnualPoint[] };

type Daily = { date: Date; pe: number; close: number };
type Annual = { date: Date; opm: number | null; profit_growth: number | null };
type Loaded = { status: 'loading' | 'ready' | 'empty' | 'error'; daily: Daily[]; annual: Annual[] };

const API = 'http://localhost:8000';
const GROWTH_CAP = 100; // yearly profit growth is drawn up to +/-100% so one outlier year does not flatten the bars
const COLORS = { pe: '#dc2626', median: '#6b7280', close: '#2563eb', opm: '#16a34a', growth: '#ea580c' };

const fmt1 = (v: number | null | undefined) => (v === null || v === undefined ? '-' : v.toFixed(1));
const fmtDate = (d: Date) => d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
const fmtRupee = (v: number) => `₹${v.toLocaleString('en-IN', { maximumFractionDigits: 1 })}`;
const fmtX = (v: number) => `${v.toFixed(1)}x`;
const fmtPct = (v: number) => `${v.toFixed(1)}%`;

// Hover tooltip: the date (or fiscal year), then the line name and its value at that point.
const tip = (label: string, get: (d: any) => number | null | undefined, fmt: (v: number) => string) => ({
  enabled: true,
  renderer: (p: any) => {
    const v = get(p.datum);
    return {
      heading: p.datum?.date ? fmtDate(new Date(p.datum.date)) : p.datum?.fy,
      data: [{ label, value: v === null || v === undefined ? 'no data' : fmt(v) }],
    };
  },
});

// Loads one stock's daily P/E and yearly figures.
function useDailyData(symbol: string): Loaded {
  const [state, setState] = useState<Loaded>({ status: 'loading', daily: [], annual: [] });
  useEffect(() => {
    let cancelled = false;
    setState({ status: 'loading', daily: [], annual: [] });
    fetch(`${API}/api/top15/hpe/daily?symbol=${encodeURIComponent(symbol)}&years=5`)
      .then(r => r.json())
      .then((d: DailyResponse) => {
        if (cancelled) return;
        if (!d.series || d.series.length === 0) { setState({ status: 'empty', daily: [], annual: [] }); return; }
        setState({
          status: 'ready',
          daily: d.series.map(p => ({ date: new Date(p.date), pe: p.pe, close: p.close })),
          annual: (d.annual || []).map(a => ({ date: new Date(a.date), opm: a.opm, profit_growth: a.profit_growth })),
        });
      })
      .catch(() => { if (!cancelled) setState({ status: 'error', daily: [], annual: [] }); });
    return () => { cancelled = true; };
  }, [symbol]);
  return state;
}

// Draws an AG Chart from prebuilt options. Rebuilt only when options or height change.
function Chart({ options, height }: { options: any; height: number }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const chart = AgCharts.create({ ...options, container: ref.current, height });
    return () => { chart.destroy(); };
  }, [options, height]);
  return <div ref={ref} style={{ width: '100%', height }} />;
}

// P/E line: red area for daily P/E, grey dashed line for the 5-year median. One axis only.
function peOptions(daily: Daily[], median: number | null, compact: boolean) {
  const series: any[] = [
    { type: 'area', xKey: 'date', yKey: 'pe', yName: 'P/E (daily)', stroke: COLORS.pe, fill: COLORS.pe, fillOpacity: 0.18,
      strokeWidth: 1.5, marker: { enabled: false }, tooltip: tip('P/E (daily)', d => d.pe, fmtX) },
  ];
  if (median !== null) {
    series.push({ type: 'line', xKey: 'date', yKey: 'median', yName: 'P/E median (5y)', stroke: COLORS.median, lineDash: [4, 3],
      strokeWidth: 1, marker: { enabled: false }, tooltip: tip('P/E median (5y)', d => d.median, fmtX) });
  }
  return {
    data: daily.map(p => ({ date: p.date, pe: p.pe, median, close: p.close })),
    legend: { enabled: false },
    series,
    axes: {
      x: { type: 'time', position: 'bottom', label: { fontSize: compact ? 9 : 11 } },
      y: { type: 'number', position: 'left', label: { fontSize: compact ? 9 : 11 } },
    },
  };
}

// Price line: daily close in rupees.
function priceOptions(daily: Daily[]) {
  return {
    data: daily,
    legend: { enabled: false },
    series: [
      { type: 'line', xKey: 'date', yKey: 'close', yName: 'Price (₹)', stroke: COLORS.close, strokeWidth: 1.5,
        marker: { enabled: false }, tooltip: tip('Price (₹)', d => d.close, fmtRupee) },
    ],
    axes: {
      x: { type: 'time', position: 'bottom', label: { fontSize: 11 } },
      y: { type: 'number', position: 'left', label: { fontSize: 11 } },
    },
  };
}

// Yearly bars: OPM and profit growth per fiscal year. Growth is drawn capped; tooltip shows the real value.
function yearlyOptions(annual: Annual[]) {
  const rows = annual.map(a => ({
    fy: `FY${String(a.date.getFullYear()).slice(2)}`,
    opm: a.opm,
    growth_shown: a.profit_growth === null ? null : Math.max(-GROWTH_CAP, Math.min(GROWTH_CAP, a.profit_growth)),
    growth_actual: a.profit_growth,
  }));
  return {
    data: rows,
    legend: { enabled: true, position: 'bottom' },
    series: [
      { type: 'bar', xKey: 'fy', yKey: 'opm', yName: 'OPM %', fill: COLORS.opm, tooltip: tip('OPM %', d => d.opm, fmtPct) },
      { type: 'bar', xKey: 'fy', yKey: 'growth_shown', yName: 'Profit growth %', fill: COLORS.growth,
        tooltip: tip('Profit growth %', d => d.growth_actual, fmtPct) },
    ],
    axes: {
      x: { type: 'category', position: 'bottom', label: { fontSize: 11 } },
      y: { type: 'number', position: 'left', label: { fontSize: 11 } },
    },
  };
}

// Percentage change in price over the last `days` calendar days.
function priceChange(daily: Daily[], days: number): number | null {
  if (daily.length === 0) return null;
  const last = daily[daily.length - 1];
  const target = last.date.getTime() - days * 86400000;
  let ref: Daily | null = null;
  for (const p of daily) { if (p.date.getTime() <= target) ref = p; else break; }
  return ref ? (last.close / ref.close - 1) * 100 : null;
}

// Row chart: small P/E line only, shown inside the 50% column.
function MiniPeChart({ symbol, median }: { symbol: string; median: number | null }) {
  const d = useDailyData(symbol);
  const options = useMemo(() => (d.status === 'ready' ? peOptions(d.daily, median, true) : null), [d, median]);
  if (d.status !== 'ready' || !options) {
    return (
      <div className="text-xs text-gray-400 py-2">
        {d.status === 'loading' && 'Loading chart…'}
        {d.status === 'empty' && 'No daily P/E yet.'}
        {d.status === 'error' && 'Chart unavailable.'}
      </div>
    );
  }
  return <Chart options={options} height={110} />;
}

type Tab = 'pe' | 'price' | 'yearly' | 'data';
const TABS: { key: Tab; label: string }[] = [
  { key: 'pe', label: 'P/E' },
  { key: 'price', label: 'Price' },
  { key: 'yearly', label: 'Yearly' },
  { key: 'data', label: 'Data' },
];

// Detail panel for the selected stock. Opens under the table.
function DetailPanel({ stock, onClose }: { stock: HpeStock; onClose: () => void }) {
  const [tab, setTab] = useState<Tab>('pe');

  // Escape closes the flyout.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  const d = useDailyData(stock.symbol);
  const peOpts = useMemo(() => (d.status === 'ready' ? peOptions(d.daily, stock.hist_median_pe, false) : null), [d, stock.hist_median_pe]);
  const priceOpts = useMemo(() => (d.status === 'ready' ? priceOptions(d.daily) : null), [d]);
  const yearlyOpts = useMemo(() => (d.status === 'ready' ? yearlyOptions(d.annual) : null), [d]);

  const downloadCsv = () => {
    const lines = ['date,pe,close,pe_median_5y'];
    for (const p of d.daily) {
      lines.push([p.date.toISOString().slice(0, 10), p.pe, p.close, stock.hist_median_pe ?? ''].join(','));
    }
    const blob = new Blob([lines.join('\n')], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${stock.symbol}_daily_pe.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const ch1 = priceChange(d.daily, 365);
  const ch5 = priceChange(d.daily, 365 * 5);
  const lastClose = d.daily.length ? d.daily[d.daily.length - 1].close : null;
  const signed = (v: number | null) => (v === null ? '-' : `${v > 0 ? '+' : ''}${v.toFixed(1)}%`);
  const peVsMedian = stock.current_pe !== null && stock.hist_median_pe !== null ? (stock.current_pe / stock.hist_median_pe - 1) * 100 : null;
  const checks = [
    { label: '5-year median P/E is below today\'s P/E', pass: stock.hist_median_pe !== null && stock.current_pe !== null && stock.hist_median_pe < stock.current_pe },
    { label: 'ROCE is higher than 3 years ago', pass: stock.roce_latest_pct !== null && stock.roce_3y_ago_pct !== null && stock.roce_latest_pct > stock.roce_3y_ago_pct },
    { label: 'Latest year profit is up', pass: stock.profit_growth_pct !== null && stock.profit_growth_pct > 0 },
  ];

  return (
    <>
      {/* Click outside the flyout to close it */}
      <div onClick={onClose} style={{ position: 'fixed', inset: 0, background: 'rgba(15, 23, 42, 0.25)', zIndex: 1990 }} />
      <aside
        role="dialog"
        aria-label={`${stock.symbol} details`}
        style={{
          position: 'fixed', top: 0, right: 0, height: '100vh', width: 'min(680px, 94vw)',
          background: '#fff', zIndex: 2000, boxShadow: '-8px 0 24px rgba(0, 0, 0, 0.15)',
          overflowY: 'auto', padding: 20, animation: 'hpeSlideIn 0.22s ease-out',
        }}
      >
        <style>{`@keyframes hpeSlideIn { from { transform: translateX(100%); } to { transform: translateX(0); } }`}</style>
        <div className="flex items-start justify-between mb-3">
          <div className="flex items-baseline gap-3">
            <div className="font-semibold text-gray-900">{stock.symbol}</div>
            <div className="text-sm text-gray-500">{stock.company_name}</div>
          </div>
          <button onClick={onClose} aria-label="Close" className="text-xl leading-none px-2 text-gray-500 hover:text-gray-900">×</button>
        </div>
      <div className="grid grid-cols-3 gap-3 mb-4">
        {[
          { k: 'P/E today', v: `${fmt1(stock.current_pe)}x` },
          { k: '5-year median P/E', v: `${fmt1(stock.hist_median_pe)}x` },
          { k: 'P/E vs median', v: signed(peVsMedian) },
          { k: 'Price (latest close)', v: lastClose === null ? '-' : fmtRupee(lastClose) },
          { k: 'Price change, 1 year', v: signed(ch1) },
          { k: 'Price change, 5 years', v: signed(ch5) },
          { k: 'PEG ratio', v: fmt1(stock.peg_ratio) },
          { k: 'Operating margin', v: `${fmt1(stock.opm_pct)}%` },
          { k: 'EPS growth, 3 years a year', v: `${fmt1(stock.eps_cagr_3y_pct)}%` },
        ].map(t => (
          <div key={t.k} className="border border-gray-200 rounded p-2">
            <div className="text-xs text-gray-500">{t.k}</div>
            <div className="text-base font-semibold text-gray-900">{t.v}</div>
          </div>
        ))}
      </div>
      <div className="mb-4">
        <div className="text-sm font-semibold text-gray-900 mb-1">Screen checks</div>
        <ul className="text-sm">
          {checks.map(c => (
            <li key={c.label} className="flex justify-between border-b border-gray-100 py-1">
              <span className="text-gray-700">{c.label}</span>
              <span className={c.pass ? 'text-green-700 font-semibold' : 'text-red-700 font-semibold'}>{c.pass ? 'Pass' : 'Fail'}</span>
            </li>
          ))}
        </ul>
        <div className="text-xs text-gray-500 mt-1">ROCE: {fmt1(stock.roce_3y_ago_pct)}% three years ago, {fmt1(stock.roce_latest_pct)}% now.</div>
      </div>
      <div className="flex gap-2 mb-4">
        {TABS.map(t => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-3 py-1 text-sm rounded border ${tab === t.key ? 'bg-gray-900 text-white border-gray-900' : 'bg-white text-gray-700 border-gray-300'}`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {d.status !== 'ready' && (
        <div className="text-sm text-gray-500 py-6">
          {d.status === 'loading' && 'Loading…'}
          {d.status === 'empty' && 'No data for this stock yet.'}
          {d.status === 'error' && 'Could not load this stock.'}
        </div>
      )}

      {d.status === 'ready' && tab === 'pe' && peOpts && (
        <>
          <Chart options={peOpts} height={320} />
          <div className="text-xs text-gray-500 mt-2">
            Red: daily P/E (close divided by EPS). Dashed grey: 5-year median of year-end P/E.
          </div>
        </>
      )}

      {d.status === 'ready' && tab === 'price' && priceOpts && (
        <>
          <div className="flex gap-6 text-sm mb-3">
            <div>1 year: <span className={ch1 !== null && ch1 < 0 ? 'text-red-700' : 'text-green-700'}>{ch1 === null ? '-' : `${ch1.toFixed(1)}%`}</span></div>
            <div>5 years: <span className={ch5 !== null && ch5 < 0 ? 'text-red-700' : 'text-green-700'}>{ch5 === null ? '-' : `${ch5.toFixed(1)}%`}</span></div>
          </div>
          <Chart options={priceOpts} height={320} />
        </>
      )}

      {d.status === 'ready' && tab === 'yearly' && yearlyOpts && (
        <>
          <Chart options={yearlyOpts} height={320} />
          <div className="text-xs text-gray-500 mt-2">
            Profit growth is drawn up to ±{GROWTH_CAP}%. Hover a bar to see the actual figure. Yearly OPM and profit growth come from Screener annual results.
          </div>
        </>
      )}

      {d.status === 'ready' && tab === 'data' && (
        <>
          <div className="flex items-center justify-between mb-3">
            <div className="text-sm font-semibold text-gray-900">Yearly figures</div>
            <button onClick={downloadCsv} className="px-3 py-1 text-sm rounded border border-gray-300 bg-white text-gray-700">
              Download daily data (CSV)
            </button>
          </div>
          <table className="w-full text-sm mb-4">
            <thead>
              <tr className="border-b border-gray-200">
                <th className="text-left py-2 px-3 font-semibold text-gray-900">Fiscal year end</th>
                <th className="text-right py-2 px-3 font-semibold text-gray-900">OPM %</th>
                <th className="text-right py-2 px-3 font-semibold text-gray-900">Profit growth %</th>
              </tr>
            </thead>
            <tbody>
              {d.annual.map(a => (
                <tr key={a.date.toISOString()} className="border-b border-gray-100">
                  <td className="py-2 px-3">{fmtDate(a.date)}</td>
                  <td className="py-2 px-3 text-right">{fmt1(a.opm)}</td>
                  <td className="py-2 px-3 text-right">{fmt1(a.profit_growth)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="text-sm font-semibold text-gray-900 mb-2">Last 10 days of daily data</div>
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200">
                <th className="text-left py-2 px-3 font-semibold text-gray-900">Date</th>
                <th className="text-right py-2 px-3 font-semibold text-gray-900">Close (₹)</th>
                <th className="text-right py-2 px-3 font-semibold text-gray-900">P/E</th>
              </tr>
            </thead>
            <tbody>
              {d.daily.slice(-10).reverse().map(p => (
                <tr key={p.date.toISOString()} className="border-b border-gray-100">
                  <td className="py-2 px-3">{fmtDate(p.date)}</td>
                  <td className="py-2 px-3 text-right">{p.close.toFixed(2)}</td>
                  <td className="py-2 px-3 text-right">{p.pe.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      </aside>
    </>
  );
}

export default function HistoricalPEPanel() {
  const [data, setData] = useState<HpeResponse | null>(null);
  const [error, setError] = useState('');
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    fetch(`${API}/api/top15/hpe?limit=15`)
      .then(r => r.json())
      .then((d: HpeResponse) => setData(d))
      .catch(e => setError(String(e)));
  }, []);

  if (error) return <div className="text-sm text-red-700">Could not load the historical P/E list: {error}</div>;
  if (!data) return <div className="text-sm text-gray-500">Loading…</div>;
  if (data.stocks.length === 0) return <div className="text-sm text-gray-500">No stock passes the historical P/E screen today.</div>;

  const selectedStock = data.stocks.find(s => s.symbol === selected) ?? null;

  return (
    <div className="mb-4">
      <div className="text-xs text-gray-500 mb-2">
        Updated {data.as_of} · {data.qualifying} stocks pass the screen, top 15 shown. Dashed grey line = 5-year median of year-end P/E.
        Latest P/E uses Screener's EPS, so it matches Screener. Click a row for price, yearly figures and the data table.
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" style={{ tableLayout: 'fixed' }}>
          <colgroup>
            <col style={{ width: '3%' }} />
            <col style={{ width: '27%' }} />
            <col style={{ width: '10%' }} />
            <col style={{ width: '10%' }} />
            <col style={{ width: '50%' }} />
          </colgroup>
          <thead>
            <tr className="border-b border-gray-200">
              <th className="text-left py-2 px-3 font-semibold text-gray-900">#</th>
              <th className="text-left py-2 px-3 font-semibold text-gray-900">Stock</th>
              <th className="text-right py-2 px-3 font-semibold text-gray-900">P/E now</th>
              <th className="text-right py-2 px-3 font-semibold text-gray-900">P/E median</th>
              <th className="text-left py-2 px-3 font-semibold text-gray-900">Daily P/E, 5 years</th>
            </tr>
          </thead>
          <tbody>
            {data.stocks.map(s => (
              <tr
                key={s.symbol}
                onClick={() => setSelected(cur => (cur === s.symbol ? null : s.symbol))}
                className={`border-b border-gray-100 align-middle cursor-pointer ${selected === s.symbol ? 'bg-blue-50' : 'hover:bg-gray-50'}`}
              >
                <td className="py-2 px-3 text-gray-600">{s.rank}</td>
                <td className="py-2 px-3">
                  <div className="font-semibold text-gray-900">{s.symbol}</div>
                  <div className="text-xs text-gray-500">{s.company_name}</div>
                  <div className="text-xs text-gray-400 mt-1">
                    PEG {fmt1(s.peg_ratio)} · margin {fmt1(s.opm_pct)}% · EPS CAGR {fmt1(s.eps_cagr_3y_pct)}% ·
                    ROCE {fmt1(s.roce_3y_ago_pct)}→{fmt1(s.roce_latest_pct)}%
                  </div>
                </td>
                <td className="py-2 px-3 text-right">{fmt1(s.current_pe)}</td>
                <td className="py-2 px-3 text-right">{fmt1(s.hist_median_pe)}</td>
                <td className="py-2 px-3">
                  <MiniPeChart symbol={s.symbol} median={s.hist_median_pe} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {selectedStock && <DetailPanel stock={selectedStock} onClose={() => setSelected(null)} />}
    </div>
  );
}
