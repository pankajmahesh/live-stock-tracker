import { useEffect, useState } from 'react'

type Check = { check: string; status: 'PASS' | 'WARN' | 'FAIL'; detail: string }
type Step = { step: string; allowed?: boolean; messages?: string[]; exit_code?: number; flagged?: number }
type Run = { session: string; started: string; outcome: string; steps: Step[] }
type Job = { name: string; lastStatus: string; lastRun: string | null; schedule: string }
type Data = {
  validation: { run_at: string; counts: Record<string, number>; checks: Check[] } | null
  runs: Run[]
  jobs: Job[]
  asOf: string
}

const COLOR: Record<string, string> = {
  PASS: '#15803d', ok: '#15803d', WARN: '#b45309', unknown: '#6b7280', FAIL: '#b91c1c', error: '#b91c1c',
}

const badge = (s: string) => (
  <span style={{ color: COLOR[s] || '#374151', fontWeight: 600 }}>{s}</span>
)

export default function HarnessPanel() {
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')

  const load = () =>
    fetch('http://localhost:8000/api/operations')
      .then(r => r.json())
      .then(d => {
        if (d.status !== 'ok') throw new Error(d.error || 'endpoint returned no data')
        setData({ validation: d.validation ?? null, runs: d.runs ?? [], jobs: d.jobs ?? [], asOf: d.asOf ?? '' })
        setError('')
      })
      .catch(e => setError(String(e)))

  useEffect(() => {
    load()
    const t = setInterval(load, 60000)
    return () => clearInterval(t)
  }, [])

  if (error) return <div style={{ color: '#b91c1c' }}>Could not load harness data: {error}</div>
  if (!data) return <div>Loading harness…</div>

  const v = data.validation
  return (
    <div style={{ display: 'grid', gap: '16px' }}>
      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, padding: 16 }}>
        <h3 style={{ margin: '0 0 8px 0' }}>Validation (last run)</h3>
        {!v && <div>No validation report yet. Run tools/harness/validate.py.</div>}
        {v && (
          <>
            <div style={{ marginBottom: 8, fontSize: 13, color: '#374151' }}>
              Run {v.run_at}: {v.counts.PASS ?? 0} pass, {v.counts.WARN ?? 0} warn, {v.counts.FAIL ?? 0} fail
            </div>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
              <tbody>
                {(v.checks ?? []).map(c => (
                  <tr key={c.check} style={{ borderTop: '1px solid #f3f4f6' }}>
                    <td style={{ padding: '6px 8px', width: 70 }}>{badge(c.status)}</td>
                    <td style={{ padding: '6px 8px', fontWeight: 600 }}>{c.check}</td>
                    <td style={{ padding: '6px 8px', color: '#374151' }}>{c.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </section>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, padding: 16 }}>
        <h3 style={{ margin: '0 0 8px 0' }}>Gated runs (daily close)</h3>
        {data.runs.length === 0 && <div>No gated runs yet.</div>}
        {(data.runs ?? []).map((r, i) => (
          <div key={i} style={{ borderTop: '1px solid #f3f4f6', padding: '8px 0', fontSize: 13 }}>
            <div>
              <strong>{r.session}</strong> · {r.started} · <span>{r.outcome}</span>
            </div>
            {(r.steps ?? []).map((s, j) => (
              <div key={j} style={{ color: '#374151', paddingLeft: 12 }}>
                {s.step}
                {s.allowed !== undefined && <> : {s.allowed ? badge('PASS') : badge('FAIL')}</>}
                {s.exit_code !== undefined && <> (exit {s.exit_code})</>}
                {s.flagged !== undefined && <> : {s.flagged} flagged</>}
                {s.messages?.map((m, k) => <div key={k} style={{ paddingLeft: 12 }}>{m}</div>)}
              </div>
            ))}
          </div>
        ))}
      </section>

      <section style={{ border: '1px solid #e5e7eb', borderRadius: 8, padding: 16 }}>
        <h3 style={{ margin: '0 0 8px 0' }}>Scheduled jobs</h3>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
          <tbody>
            {(data.jobs ?? []).map(j => (
              <tr key={j.name} style={{ borderTop: '1px solid #f3f4f6' }}>
                <td style={{ padding: '6px 8px', fontWeight: 600 }}>{j.name}</td>
                <td style={{ padding: '6px 8px' }}>{badge(j.lastStatus)}</td>
                <td style={{ padding: '6px 8px', color: '#374151' }}>{j.schedule}</td>
                <td style={{ padding: '6px 8px', color: '#374151' }}>{j.lastRun ? new Date(j.lastRun).toLocaleString('en-IN') : 'never'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}
