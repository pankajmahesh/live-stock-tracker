import { useState, useEffect } from 'react';

interface AgentActivity {
  name: string;
  status: 'active' | 'idle';
  lastActivity: string | null;
  currentTask?: string | null;
}

interface Metric {
  label: string;
  value: string;
  state: 'ok' | 'warn' | 'info';
  note?: string;
}

const REFRESH_MS = 5000;

interface ActivityEvent {
  time: string;
  agent: string;
  symbol: string | null;
  message: string;
}

function formatWhen(iso: string | null | undefined): string {
  if (!iso) return 'never';
  const t = new Date(iso);
  return isNaN(t.getTime()) ? iso : t.toLocaleString();
}

export default function LiveSystemStatus() {
  const [systemRunning, setSystemRunning] = useState(false);
  const [agents, setAgents] = useState<AgentActivity[]>([]);
  const [jobs, setJobs] = useState<any[]>([]);
  const [metrics, setMetrics] = useState<Metric[]>([]);
  const [lastUpdate, setLastUpdate] = useState('');
  const [error, setError] = useState('');
  const [activity, setActivity] = useState<ActivityEvent[]>([]);

  const refresh = async () => {
    try {
      const [liveRes, healthRes, actRes] = await Promise.all([
        fetch('/api/agents/live'),
        fetch('/api/health'),
        fetch('/api/agents/activity?limit=25'),
      ]);
      if (!liveRes.ok) throw new Error(`agents/live HTTP ${liveRes.status}`);
      const live = await liveRes.json();
      const health = healthRes.ok ? await healthRes.json() : {};
      setAgents(live.agents || []);
      setJobs(live.jobs || []);
      setMetrics(live.metrics || []);
      if (actRes.ok) setActivity((await actRes.json()).events || []);
      // Provider selection is environment-specific: Gemini on EC2, Ollama locally.
      const providerReady =
        (health.ai_provider === 'gemini' && health.gemini === 'configured') ||
        (health.ai_provider === 'ollama' && health.ollama === 'ok');
      setSystemRunning(health.backend === 'ok' && providerReady);
      setLastUpdate(new Date().toLocaleTimeString());
      setError('');
    } catch (err: any) {
      setSystemRunning(false);
      setError(err.message || 'backend unreachable');
    }
  };

  useEffect(() => {
    refresh();
    const interval = setInterval(refresh, REFRESH_MS);
    return () => clearInterval(interval);
  }, []);

  const activeAgents = agents.filter(a => a.status === 'active').length;
  const totalAgents = agents.length;
  const priceAgent = agents.find(a => a.name === 'Price Fetcher');
  const dataFlowActive = priceAgent?.status === 'active';

  return (
    <div style={{
      backgroundColor: '#ffffff',
      border: '2px solid #d1d5db',
      borderRadius: '8px',
      padding: '20px',
      marginBottom: '24px'
    }}>
      {/* Header with Status */}
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        marginBottom: '16px',
        paddingBottom: '16px',
        borderBottom: '1px solid #d1d5db'
      }}>
        <div>
          <h2 style={{ margin: '0 0 8px 0', fontSize: '20px', fontWeight: 'bold', color: '#000000' }}>
            🔴 LIVE System Status
          </h2>
          <p style={{ margin: 0, fontSize: '13px', color: '#6b7280' }}>
            Last update: {lastUpdate || '...'}{error ? ` (${error})` : ''}
          </p>
        </div>
        <div style={{
          display: 'flex',
          gap: '16px',
          textAlign: 'center'
        }}>
          <div>
            <div style={{
              fontSize: '28px',
              fontWeight: 'bold',
              color: systemRunning ? '#22c55e' : '#ef4444'
            }}>
              {systemRunning ? '✅' : '❌'}
            </div>
            <p style={{ margin: '4px 0 0 0', fontSize: '12px', color: '#6b7280', fontWeight: 'bold' }}>
              {systemRunning ? 'RUNNING' : 'OFFLINE'}
            </p>
          </div>
          <div>
            <div style={{
              fontSize: '28px',
              fontWeight: 'bold',
              color: dataFlowActive ? '#22c55e' : '#ef4444'
            }}>
              📡
            </div>
            <p style={{ margin: '4px 0 0 0', fontSize: '12px', color: '#6b7280', fontWeight: 'bold' }}>
              {dataFlowActive ? 'FETCHING' : 'IDLE'}
            </p>
          </div>
          <div>
            <div style={{
              fontSize: '24px',
              fontWeight: 'bold',
              color: '#000000'
            }}>
              {activeAgents}/{totalAgents}
            </div>
            <p style={{ margin: '4px 0 0 0', fontSize: '12px', color: '#6b7280', fontWeight: 'bold' }}>
              ACTIVE
            </p>
          </div>
        </div>
      </div>

      {/* Scheduled jobs: time-based runs, reported separately from agents */}
      {jobs.length > 0 && (
        <div>
          <h3 style={{ margin: '0 0 12px 0', fontSize: '14px', fontWeight: 'bold', color: '#000000' }}>
            Scheduled
          </h3>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
            {jobs.map((job: any) => (
              <div key={job.name} style={{ border: '1px solid #e5e7eb', borderRadius: '6px', padding: '10px 12px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '13px', fontWeight: 600 }}>
                  <span>{job.name}</span>
                  <span style={{ color: job.lastStatus === 'ok' ? '#15803d' : job.lastStatus === 'error' ? '#b91c1c' : '#6b7280' }}>
                    {job.lastStatus}
                  </span>
                </div>
                <div style={{ fontSize: '12px', color: '#6b7280', marginTop: '4px' }}>
                  {job.schedule} | last run {job.lastRun ? new Date(job.lastRun).toLocaleString('en-IN') : 'never'}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Agent Activity List */}
      <div>
        <h3 style={{ margin: '0 0 12px 0', fontSize: '14px', fontWeight: 'bold', color: '#000000' }}>
          Agent Activity
        </h3>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
          {agents.map((agent, idx) => (
            <div
              key={idx}
              style={{
                padding: '10px',
                backgroundColor: agent.status === 'active' ? '#dcfce7' : '#f9fafb',
                border: `1px solid ${agent.status === 'active' ? '#86efac' : '#d1d5db'}`,
                borderRadius: '6px',
                transition: 'all 0.3s'
              }}
            >
              <div style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                marginBottom: '4px'
              }}>
                <p style={{
                  margin: 0,
                  fontSize: '12px',
                  fontWeight: 'bold',
                  color: agent.status === 'active' ? '#166534' : '#374151'
                }}>
                  {agent.status === 'active' ? '🟢' : '⚪'} {agent.name}
                </p>
                <span style={{
                  fontSize: '11px',
                  fontWeight: 'bold',
                  color: agent.status === 'active' ? '#16a34a' : '#9ca3af'
                }}>
                  {agent.status === 'active' ? 'ACTIVE' : 'IDLE'}
                </span>
              </div>
              {agent.currentTask && (
                <p style={{
                  margin: 0,
                  fontSize: '11px',
                  color: '#166534',
                  fontStyle: 'italic'
                }}>
                  → {agent.currentTask}
                </p>
              )}
              <p style={{
                margin: '4px 0 0 0',
                fontSize: '10px',
                color: agent.status === 'active' ? '#4b5563' : '#9ca3af'
              }}>
                Last activity: {formatWhen(agent.lastActivity)}
              </p>
            </div>
          ))}
        </div>
      </div>

      {/* Data and analysis metrics */}
      {metrics.length > 0 && (
        <div style={{ marginTop: '16px' }}>
          <h3 style={{ margin: '0 0 12px 0', fontSize: '14px', fontWeight: 'bold', color: '#000000' }}>
            Data and Analysis
          </h3>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '8px' }}>
            {metrics.map((m, idx) => (
              <div
                key={idx}
                style={{
                  padding: '10px',
                  backgroundColor: m.state === 'ok' ? '#f0fdf4' : m.state === 'warn' ? '#fff7ed' : '#f9fafb',
                  border: `1px solid ${m.state === 'ok' ? '#86efac' : m.state === 'warn' ? '#fdba74' : '#d1d5db'}`,
                  borderRadius: '6px'
                }}
              >
                <p style={{ margin: 0, fontSize: '11px', color: '#6b7280', fontWeight: 'bold' }}>{m.label}</p>
                <p style={{
                  margin: '4px 0 0 0',
                  fontSize: '16px',
                  fontWeight: 'bold',
                  color: m.state === 'ok' ? '#166534' : m.state === 'warn' ? '#c2410c' : '#000000'
                }}>
                  {m.value}
                </p>
                {m.note && (
                  <p style={{ margin: '4px 0 0 0', fontSize: '10px', color: '#6b7280' }}>{m.note}</p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Real agent activity feed (what each agent actually wrote) */}
      {activity.length > 0 && (
        <div style={{ marginTop: '16px' }}>
          <h3 style={{ margin: '0 0 12px 0', fontSize: '14px', fontWeight: 'bold', color: '#000000' }}>
            Agent Activity Feed (live, every 5 seconds)
          </h3>
          <div style={{ maxHeight: '320px', overflowY: 'auto', border: '1px solid #e5e7eb', borderRadius: '6px' }}>
            {activity.map((e, idx) => (
              <div
                key={`${e.time}-${e.agent}-${idx}`}
                style={{
                  display: 'grid',
                  gridTemplateColumns: '150px 190px 1fr',
                  gap: '8px',
                  padding: '6px 10px',
                  fontSize: '12px',
                  borderTop: idx ? '1px solid #f3f4f6' : 'none',
                  backgroundColor: idx === 0 ? '#f0fdf4' : '#ffffff'
                }}
              >
                <span style={{ color: '#6b7280' }}>{formatWhen(e.time)}</span>
                <span style={{ color: '#166534', fontWeight: 'bold' }}>{e.agent}</span>
                <span style={{ color: '#111827' }}>{e.message}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Status Summary */}
      <div style={{
        marginTop: '16px',
        paddingTop: '12px',
        borderTop: '1px solid #d1d5db',
        display: 'flex',
        gap: '16px',
        flexWrap: 'wrap'
      }}>
        <div>
          <span style={{ fontSize: '12px', color: '#6b7280', fontWeight: 'bold' }}>System: </span>
          <span style={{
            fontSize: '12px',
            fontWeight: 'bold',
            color: systemRunning ? '#22c55e' : '#ef4444'
          }}>
            {systemRunning ? '✅ Operational' : '❌ Down'}
          </span>
        </div>
        <div>
          <span style={{ fontSize: '12px', color: '#6b7280', fontWeight: 'bold' }}>Data Flow: </span>
          <span style={{
            fontSize: '12px',
            fontWeight: 'bold',
            color: dataFlowActive ? '#22c55e' : '#ef4444'
          }}>
            {dataFlowActive ? '📡 Active' : '📡 Paused'}
          </span>
        </div>
        <div>
          <span style={{ fontSize: '12px', color: '#6b7280', fontWeight: 'bold' }}>Agents Running: </span>
          <span style={{
            fontSize: '12px',
            fontWeight: 'bold',
            color: activeAgents > 2 ? '#22c55e' : activeAgents > 0 ? '#f97316' : '#ef4444'
          }}>
            {activeAgents}/{totalAgents}
          </span>
        </div>
      </div>
    </div>
  );
}
