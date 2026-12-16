import { useEffect, useMemo, useRef, useState } from 'react';
import { AgCharts, AllCommunityModule, ModuleRegistry } from 'ag-charts-community';
import TechnicalPanel from './TechnicalPanel';

ModuleRegistry.registerModules([AllCommunityModule]);

// One Top 15 list. Ranking is the momentum_only rule (code on stored data, see db/top15_rule.py).
// The rule is not validated: its back-test record is shown with the list. Click a row for its trends.

type RuleStock = {
  rank: number;
  symbol: string;
  company_name: string | null;
  momentum_12_1_pct: number;
  profit_growth_latest_pct: number;
  roce_latest_pct: number;
  pe_now: number | null;
};
type RuleResponse = {
  rule_id: string;
  as_of: string;
  universe_checked: number;
  qualified?: number;
  status: string;
  note?: string;
  track_record: {
    cost_per_replacement_pct: number;
    summary: { months_scored: number; months_skipped: number; avg_net_excess_pct: number; t_stat_naive: number | null; months_beating_universe_pct: number; avg_turnover_pct: number } | null;
  } | null;
  stocks: RuleStock[];
};
type Trends = {
  symbol: string;
  monthly: { month: string; close: number }[];
  annual: { fiscal_year_end: string; profit_growth_pct: number | null; roce_pct: number | null; opm_pct: number | null;
            eps: number | null; pe_year_end: number | null }[];
};

const API = '';
const GROWTH_CAP = 100;
const COLORS = { price: '#2563eb', growth: '#ea580c', roce: '#16a34a', pe: '#dc2626' };
const fmt1 = (v: number | null | undefined) => (v === null || v === undefined ? '-' : v.toFixed(1));
const fyLabel = (iso: string) => `FY${iso.slice(2, 4)}`;
const tip = (label: string, get: (d: any) => number | null | undefined, fmt: (v: number) => string) => ({
  enabled: true,
  renderer: (p: any) => {
    const v = get(p.datum);
    return {
      heading: p.datum?.fy ?? (p.datum?.month ? new Date(p.datum.month).toLocaleDateString('en-IN', { month: 'short', year: 'numeric' }) : undefined),
      data: [{ label, value: v === null || v === undefined ? 'no data' : fmt(v) }],
    };
  },
});

function Chart({ options, height }: { options: any; height: number }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const chart = AgCharts.create({ ...options, container: ref.current, height });
    return () => { chart.destroy(); };
  }, [options, height]);
  return <div ref={ref} style={{ width: '100%', height }} />;
}

function TrendsPanel({ stock, onClose }: { stock: RuleStock; onClose: () => void }) {
  const [data, setData] = useState<Trends | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  useEffect(() => {
    setData(null);
    setError('');
    fetch(`${API}/api/top15/trends?symbol=${encodeURIComponent(stock.symbol)}`)
      .then(r => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
      .then((d: Trends) => setData(d))
      .catch(e => setError(String(e)));
  }, [stock.symbol]);

  const priceOpts = useMemo(() => (data ? {
    data: data.monthly.map(m => ({ month: m.month, close: m.close })),
    legend: { enabled: false },
    series: [{ type: 'line', xKey: 'month', yKey: 'close', name: 'Price (₹)', stroke: COLORS.price, strokeWidth: 2,
      marker: { enabled: false }, tooltip: tip('Price (₹)', d => d.close, v => `₹${v.toFixed(1)}`) }],
    axes: { x: { type: 'time', position: 'bottom', label: { fontSize: 11 } }, y: { type: 'number', position: 'left', label: { fontSize: 11 } } },
  } : null), [data]);

  const growthOpts = useMemo(() => (data ? {
    data: data.annual.map(a => ({
      fy: fyLabel(a.fiscal_year_end),
      growth_shown: a.profit_growth_pct === null ? null : Math.max(-GROWTH_CAP, Math.min(GROWTH_CAP, a.profit_growth_pct)),
      growth_actual: a.profit_growth_pct,
      fiscal_year_end: a.fiscal_year_end,
    })),
    legend: { enabled: false },
    series: [{ type: 'bar', xKey: 'fy', yKey: 'growth_shown', name: 'Profit growth %', fill: COLORS.growth,
      tooltip: tip('Profit growth %', d => d.growth_actual, v => `${v.toFixed(1)}%`) }],
    axes: { x: { type: 'category', position: 'bottom', label: { fontSize: 11 } }, y: { type: 'number', position: 'left', label: { fontSize: 11 } } },
  } : null), [data]);

  const roceOpts = useMemo(() => (data ? {
    data: data.annual.map(a => ({ fy: fyLabel(a.fiscal_year_end), roce: a.roce_pct, opm: a.opm_pct })),
    legend: { enabled: true, position: 'bottom' },
    series: [
      { type: 'line', xKey: 'fy', yKey: 'roce', name: 'ROCE %', stroke: COLORS.roce, strokeWidth: 2, marker: { enabled: true, size: 5 },
        tooltip: tip('ROCE %', d => d.roce, v => `${v.toFixed(1)}%`) },
      { type: 'line', xKey: 'fy', yKey: 'opm', name: 'OPM %', stroke: '#6b7280', strokeWidth: 2, marker: { enabled: true, size: 5 },
        tooltip: tip('OPM %', d => d.opm, v => `${v.toFixed(1)}%`) },
    ],
    axes: { x: { type: 'category', position: 'bottom', label: { fontSize: 11 } }, y: { type: 'number', position: 'left', label: { fontSize: 11 } } },
  } : null), [data]);

  const peOpts = useMemo(() => (data ? {
    data: data.annual.map(a => ({ fy: fyLabel(a.fiscal_year_end), pe: a.pe_year_end })),
    legend: { enabled: false },
    series: [{ type: 'line', xKey: 'fy', yKey: 'pe', name: 'Year-end P/E', stroke: COLORS.pe, strokeWidth: 2, marker: { enabled: true, size: 5 },
      tooltip: tip('Year-end P/E', d => d.pe, v => `${v.toFixed(1)}x`) }],
    axes: { x: { type: 'category', position: 'bottom', label: { fontSize: 11 } }, y: { type: 'number', position: 'left', label: { fontSize: 11 } } },
  } : null), [data]);

  return (
    <>
      <div onClick={onClose} style={{ position: 'fixed', inset: 0, background: 'rgba(15, 23, 42, 0.25)', zIndex: 1990 }} />
      <aside
        role="dialog"
        aria-label={`${stock.symbol} trends`}
        style={{
          position: 'fixed', top: 0, right: 0, height: '100vh', width: 'min(680px, 94vw)', background: '#fff', zIndex: 2000,
          boxShadow: '-8px 0 24px rgba(0, 0, 0, 0.15)', overflowY: 'auto', padding: 20, animation: 'top15SlideIn 0.22s ease-out',
        }}
      >
        <style>{`@keyframes top15SlideIn { from { transform: translateX(100%); } to { transform: translateX(0); } }`}</style>
        <div className="flex items-start justify-between mb-3">
          <div className="flex items-baseline gap-3">
            <div className="font-semibold text-gray-900">{stock.symbol}</div>
            <div className="text-sm text-gray-500">{stock.company_name}</div>
          </div>
          <button onClick={onClose} aria-label="Close" className="text-xl leading-none px-2 text-gray-500 hover:text-gray-900">×</button>
        </div>
        <div className="grid grid-cols-3 gap-3 mb-4">
          {[
            { k: 'Momentum, 12 months', v: `${fmt1(stock.momentum_12_1_pct)}%` },
            { k: 'Profit growth, latest year', v: `${fmt1(stock.profit_growth_latest_pct)}%` },
            { k: 'P/E now', v: fmt1(stock.pe_now) },
          ].map(t => (
            <div key={t.k} className="border border-gray-200 rounded p-2">
              <div className="text-xs text-gray-500">{t.k}</div>
              <div className="text-base font-semibold text-gray-900">{t.v}</div>
            </div>
          ))}
        </div>
        {error && <div className="text-sm text-red-700">Could not load trends: {error}</div>}
        {!data && !error && <div className="text-sm text-gray-500">Loading…</div>}
        {data && (
          <>
            <div className="text-sm font-semibold text-gray-900 mb-1">Price, last 36 months (month-end)</div>
            {priceOpts && <Chart options={priceOpts} height={220} />}
            <div className="text-sm font-semibold text-gray-900 mt-4 mb-1">Profit growth by year (drawn up to ±{GROWTH_CAP}%)</div>
            {growthOpts && <Chart options={growthOpts} height={200} />}
            <div className="text-sm font-semibold text-gray-900 mt-4 mb-1">ROCE and OPM by year</div>
            {roceOpts && <Chart options={roceOpts} height={200} />}
            <div className="text-sm font-semibold text-gray-900 mt-4 mb-1">Year-end P/E (year-end close divided by EPS)</div>
            {peOpts && <Chart options={peOpts} height={200} />}
            <div className="text-sm font-semibold text-gray-900 mt-4 mb-1">Yearly figures (check any number here)</div>
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-200">
                  <th className="text-left py-2 px-2 font-semibold text-gray-900">Fiscal year end</th>
                  <th className="text-right py-2 px-2 font-semibold text-gray-900">Profit growth %</th>
                  <th className="text-right py-2 px-2 font-semibold text-gray-900">ROCE %</th>
                  <th className="text-right py-2 px-2 font-semibold text-gray-900">OPM %</th>
                  <th className="text-right py-2 px-2 font-semibold text-gray-900">EPS</th>
                  <th className="text-right py-2 px-2 font-semibold text-gray-900">P/E year-end</th>
                </tr>
              </thead>
              <tbody>
                {data.annual.map(a => (
                  <tr key={a.fiscal_year_end} className="border-b border-gray-100">
                    <td className="py-2 px-2">{a.fiscal_year_end}</td>
                    <td className="py-2 px-2 text-right">{fmt1(a.profit_growth_pct)}</td>
                    <td className="py-2 px-2 text-right">{fmt1(a.roce_pct)}</td>
                    <td className="py-2 px-2 text-right">{fmt1(a.opm_pct)}</td>
                    <td className="py-2 px-2 text-right">{a.eps === null ? '-' : a.eps.toFixed(2)}</td>
                    <td className="py-2 px-2 text-right">{fmt1(a.pe_year_end)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="text-xs text-gray-500 mt-2">Blank means the value is not in the stored data. Nothing is estimated.</div>
          </>
        )}
        <TechnicalPanel symbol={stock.symbol} />
      </aside>
    </>
  );
}

export default function Top15RuleView() {
  const [data, setData] = useState<RuleResponse | null>(null);
  const [error, setError] = useState('');
  const [selected, setSelected] = useState<RuleStock | null>(null);
  const [checks, setChecks] = useState<Record<string, { a: boolean; b: boolean; c: boolean }>>({});

  // The three approved screen checks per stock, from stored data. Facts only; no buy, hold or sell label.
  useEffect(() => {
    if (!data) return;
    Promise.all(data.stocks.map(s =>
      fetch(`${API}/api/top15/hpe/decision?symbol=${encodeURIComponent(s.symbol)}`)
        .then(r => (r.ok ? r.json() : null))
        .then(d => (d ? [s.symbol, { a: d.gates.median_pe_below_todays_pe, b: d.gates.profit_up_3_years, c: d.gates.roce_up_3_years }] as const : null))
        .catch(() => null)
    )).then(entries => setChecks(Object.fromEntries(entries.filter(e => e !== null) as [string, { a: boolean; b: boolean; c: boolean }][])));
  }, [data]);

  const [refreshing, setRefreshing] = useState(false);
  const [refreshMsg, setRefreshMsg] = useState('');

  const loadList = () =>
    fetch(`${API}/api/top15/rule`)
      .then(r => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((d: RuleResponse) => { setData(d); setError(''); })
      .catch(e => setError(String(e)));

  useEffect(() => { loadList(); }, []);

  const refreshList = async () => {
    setRefreshing(true);
    setRefreshMsg('');
    try {
      const r = await fetch(`${API}/api/top15/rule/refresh`, { method: 'POST' });
      const body = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(body.detail || `HTTP ${r.status}`);
      setRefreshMsg(body.message || 'Rebuilt');
      await loadList();
    } catch (e) {
      setRefreshMsg(`Refresh failed: ${String(e)}`);
    } finally {
      setRefreshing(false);
    }
  };

  if (error) return <div className="text-sm text-red-700">Could not load the Top 15 list: {error}</div>;
  if (!data) return <div className="text-sm text-gray-500">Loading…</div>;

  if (data.status === 'data unavailable') {
    return (
      <div className="mb-4 rounded border border-amber-200 bg-amber-50 p-3 text-sm text-gray-800">
        <div className="font-semibold">Historical Top 15 rule is waiting for daily-close coverage.</div>
        <div className="mt-1">{data.note || 'The list will appear after enough current daily-close data has been collected.'}</div>
        <div className="mt-2 flex items-center gap-3">
          <button
            onClick={refreshList}
            disabled={refreshing}
            className="px-3 py-1 text-sm rounded border border-blue-600 bg-blue-600 text-white disabled:opacity-50"
          >
            {refreshing ? 'Refreshing…' : 'Try again'}
          </button>
          {refreshMsg && <span className="text-xs text-gray-700">{refreshMsg}</span>}
        </div>
      </div>
    );
  }

  const tr = data.track_record?.summary;
  const close = () => setSelected(null);

  return (
    <div className="mb-4">
      <div className="mb-3 text-sm bg-amber-50 border border-amber-200 rounded p-3 text-gray-800">
        <div className="font-semibold mb-1">Not a recommendation. This rule is not validated.</div>
        <div>
          A stock is listed if it passes the three fundamentals gates and has a bullish technical read (score 2 or 3 of 3 from
          moving averages, RSI and MACD). Ranked by 12-month price momentum (skipping the last month). As of {data.as_of},
          {' '}{data.universe_checked} stocks were checked; {data.qualified} qualified and the top 15 are shown.
        </div>
        <div className="mt-2 flex items-center gap-3">
          <button
            onClick={refreshList}
            disabled={refreshing}
            className="px-3 py-1 text-sm rounded border border-blue-600 bg-blue-600 text-white disabled:opacity-50"
          >
            {refreshing ? 'Refreshing…' : 'Refresh list'}
          </button>
          {refreshMsg && <span className="text-xs text-gray-700">{refreshMsg}</span>}
        </div>
        {tr ? (
          <div className="mt-1">
            Back-test, {tr.months_scored} scored months ({tr.months_skipped} skipped for too few qualifiers), net of an assumed {data.track_record?.cost_per_replacement_pct}% cost per full
            replacement: average monthly excess return {tr.avg_net_excess_pct}% against the average stock in the universe, t-stat {tr.t_stat_naive}
            (overlapping windows make this optimistic; 2.0 is the usual bar), beat the universe in {tr.months_beating_universe_pct}% of months, average turnover {tr.avg_turnover_pct}%.
            Stocks that stop trading count as a total loss, so delisting is partly covered.
          </div>
        ) : (
          <div className="mt-1">No back-test record found.</div>
        )}
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-200">
              <th className="text-left py-2 px-3 font-semibold text-gray-900">#</th>
              <th className="text-left py-2 px-3 font-semibold text-gray-900">Stock</th>
              <th className="text-right py-2 px-3 font-semibold text-gray-900">Momentum, 12 months %</th>
              <th className="text-right py-2 px-3 font-semibold text-gray-900">Profit growth, latest year %</th>
              <th className="text-right py-2 px-3 font-semibold text-gray-900">ROCE, latest %</th>
              <th className="text-right py-2 px-3 font-semibold text-gray-900">P/E now</th>
              <th className="text-left py-2 px-3 font-semibold text-gray-900">Screen checks (of 3)</th>
            </tr>
          </thead>
          <tbody>
            {data.stocks.map(s => (
              <tr
                key={s.symbol}
                onClick={() => setSelected(cur => (cur?.symbol === s.symbol ? null : s))}
                className={`border-b border-gray-100 cursor-pointer ${selected?.symbol === s.symbol ? 'bg-blue-50' : 'hover:bg-gray-50'}`}
              >
                <td className="py-2 px-3 text-gray-600">{s.rank}</td>
                <td className="py-2 px-3">
                  <div className="font-semibold text-gray-900">{s.symbol}</div>
                  <div className="text-xs text-gray-500">{s.company_name}</div>
                </td>
                <td className="py-2 px-3 text-right">{fmt1(s.momentum_12_1_pct)}</td>
                <td className="py-2 px-3 text-right">{fmt1(s.profit_growth_latest_pct)}</td>
                <td className="py-2 px-3 text-right">{fmt1(s.roce_latest_pct)}</td>
                <td className="py-2 px-3 text-right">{fmt1(s.pe_now)}</td>
                <td className="py-2 px-3">
                  {checks[s.symbol] ? (() => {
                    const c = checks[s.symbol];
                    const passed = [c.a, c.b, c.c].filter(Boolean).length;
                    const failed = [!c.a && 'median P/E not below today\'s P/E', !c.b && 'profit not up 3 years', !c.c && 'ROCE not up 3 years'].filter(Boolean);
                    return (
                      <div>
                        <span className="font-semibold text-gray-900">{passed} of 3</span>
                        <div className="text-xs text-gray-500">{failed.length ? `Fails: ${failed.join('; ')}` : 'All three pass'}</div>
                      </div>
                    );
                  })() : <span className="text-xs text-gray-400">-</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="text-xs text-gray-500 mt-2">
        No valuation or quality filter is applied, so a high P/E can rank in the list. Click a row for its trends.
      </div>
      {selected && <TrendsPanel stock={selected} onClose={close} />}
    </div>
  );
}
