import { useEffect, useState, type CSSProperties } from 'react';

// Technical analysis from /api/technical/{symbol}. Numbers are computed in code on stored daily data.

interface Technical {
  symbol: string;
  as_of: string;
  price: number | null;
  live_price: number | null;
  live_as_of: string | null;
  bias: string;
  trend: string;
  moving_averages: { sma20: number | null; sma50: number | null; sma200: number | null; ema20: number | null; position: string; cross: string };
  momentum: { rsi14: number | null; rsi_state: string | null; macd: { macd: number; signal: number; histogram: number } | null; macd_state: string | null };
  volume: { last: number | null; avg20: number | null; ratio: number | null; state: string };
  pattern: string;
  levels: { resistance_2: number | null; resistance_1: number | null; support_1: number | null; support_2: number | null; high_52w: number | null; low_52w: number | null };
  scenarios: {
    bullish: { trigger: string; target: number | string; invalidation: number | string } | null;
    bearish: { trigger: string; target: number | string; invalidation: number | string } | null;
  };
  notes: string[];
  disclaimer: string;
}

// Targets and invalidation can be a number or a short text when no level exists.
const fmt = (v: number | string | null | undefined) =>
  v === null || v === undefined ? 'n/a' : typeof v === 'string' ? v : `₹${v.toFixed(2)}`;

const biasColour = (bias: string) =>
  bias === 'bullish' ? 'rgb(16, 185, 129)' : bias === 'bearish' ? 'rgb(239, 68, 68)' : 'rgb(107, 114, 128)';

export default function TechnicalPanel({ symbol }: { symbol: string }) {
  const [data, setData] = useState<Technical | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetch(`http://localhost:8000/api/technical/${encodeURIComponent(symbol)}`)
      .then(async (res) => {
        const body = await res.json();
        if (!res.ok) throw new Error(body.detail || `HTTP ${res.status}`);
        return body as Technical;
      })
      .then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(String(e.message || e)))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [symbol]);

  const box: CSSProperties = { border: '1px solid rgb(229, 231, 235)', borderRadius: '8px', padding: '12px' };
  const label: CSSProperties = { fontSize: '12px', color: 'rgb(107, 114, 128)' };

  return (
    <div style={{ marginTop: '24px' }}>
      <h3 style={{ fontSize: '18px', fontWeight: 'bold', marginBottom: '8px' }}>Technical analysis</h3>
      {loading && <p style={{ color: 'rgb(107, 114, 128)' }}>Loading technical analysis…</p>}
      {error && <p style={{ color: 'rgb(239, 68, 68)' }}>Technical analysis not available: {error}</p>}
      {data && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          <div style={{ ...box, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div>
              <div style={label}>Overall bias (closes to {data.as_of})</div>
              <div style={{ fontSize: '22px', fontWeight: 'bold', color: biasColour(data.bias) }}>{data.bias}</div>
            </div>
            <div style={{ textAlign: 'right' }}>
              <div style={label}>Trend</div>
              <div>{data.trend}</div>
            </div>
          </div>

          <div style={box}>
            <div style={{ fontWeight: 'bold', marginBottom: '6px' }}>Key levels</div>
            <table style={{ width: '100%', fontSize: '14px' }}>
              <tbody>
                <tr><td>Resistance 2</td><td style={{ textAlign: 'right' }}>{fmt(data.levels.resistance_2)}</td></tr>
                <tr><td>Resistance 1</td><td style={{ textAlign: 'right' }}>{fmt(data.levels.resistance_1)}</td></tr>
                <tr><td><b>Current price (live)</b></td><td style={{ textAlign: 'right' }}><b>{fmt(data.live_price ?? data.price)}</b>{data.live_as_of ? <div style={{ fontSize: '11px', color: 'rgb(107, 114, 128)' }}>{new Date(data.live_as_of).toLocaleString()}</div> : null}</td></tr>
                <tr><td>Support 1</td><td style={{ textAlign: 'right' }}>{fmt(data.levels.support_1)}</td></tr>
                <tr><td>Support 2</td><td style={{ textAlign: 'right' }}>{fmt(data.levels.support_2)}</td></tr>
                <tr><td>52-week high / low</td><td style={{ textAlign: 'right' }}>{fmt(data.levels.high_52w)} / {fmt(data.levels.low_52w)}</td></tr>
              </tbody>
            </table>
          </div>

          <div style={box}>
            <div style={{ fontWeight: 'bold', marginBottom: '6px' }}>Moving averages and momentum</div>
            <table style={{ width: '100%', fontSize: '14px' }}>
              <tbody>
                <tr><td>SMA 20 / EMA 20</td><td style={{ textAlign: 'right' }}>{fmt(data.moving_averages.sma20)} / {fmt(data.moving_averages.ema20)}</td></tr>
                <tr><td>SMA 50</td><td style={{ textAlign: 'right' }}>{fmt(data.moving_averages.sma50)}</td></tr>
                <tr><td>SMA 200</td><td style={{ textAlign: 'right' }}>{fmt(data.moving_averages.sma200)}</td></tr>
                <tr><td>Price vs averages</td><td style={{ textAlign: 'right' }}>{data.moving_averages.position}</td></tr>
                <tr><td>Cross</td><td style={{ textAlign: 'right' }}>{data.moving_averages.cross}</td></tr>
                <tr><td>RSI (14)</td><td style={{ textAlign: 'right' }}>{data.momentum.rsi14 ?? 'n/a'} {data.momentum.rsi_state ? `(${data.momentum.rsi_state})` : ''}</td></tr>
                <tr><td>MACD / signal / histogram</td><td style={{ textAlign: 'right' }}>
                  {data.momentum.macd ? `${data.momentum.macd.macd.toFixed(2)} / ${data.momentum.macd.signal.toFixed(2)} / ${data.momentum.macd.histogram.toFixed(2)}` : 'n/a'}
                </td></tr>
                <tr><td>Volume vs 20-day average</td><td style={{ textAlign: 'right' }}>{data.volume.ratio ? `${data.volume.ratio}x (${data.volume.state})` : data.volume.state}</td></tr>
                <tr><td>Last candle pattern</td><td style={{ textAlign: 'right' }}>{data.pattern}</td></tr>
              </tbody>
            </table>
          </div>

          <div style={box}>
            <div style={{ fontWeight: 'bold', marginBottom: '6px' }}>Scenarios</div>
            {data.scenarios.bullish ? (
              <p style={{ fontSize: '14px', marginBottom: '6px' }}>
                <b>Bullish:</b> {data.scenarios.bullish.trigger}; next target {fmt(data.scenarios.bullish.target)}; invalid below {fmt(data.scenarios.bullish.invalidation)}.
              </p>
            ) : (
              <p style={{ fontSize: '14px', marginBottom: '6px' }}><b>Bullish:</b> no resistance above the price in the stored levels.</p>
            )}
            {data.scenarios.bearish ? (
              <p style={{ fontSize: '14px' }}>
                <b>Bearish:</b> {data.scenarios.bearish.trigger}; next target {fmt(data.scenarios.bearish.target)}; invalid above {fmt(data.scenarios.bearish.invalidation)}.
              </p>
            ) : (
              <p style={{ fontSize: '14px' }}><b>Bearish:</b> no support below the price in the stored levels.</p>
            )}
          </div>

          {data.notes.length > 0 && (
            <p style={{ fontSize: '12px', color: 'rgb(107, 114, 128)' }}>Data notes: {data.notes.join('; ')}.</p>
          )}
          <p style={{ fontSize: '12px', color: 'rgb(107, 114, 128)' }}>{data.disclaimer}</p>
        </div>
      )}
    </div>
  );
}
