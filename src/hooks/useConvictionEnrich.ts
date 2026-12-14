import { useCallback, useEffect, useSyncExternalStore } from 'react';

// Shared enrich flow for Top 15 and Legacy tabs.
// State and the polling loop live at module level, not in the component, so a
// running job keeps its message and progress when the user switches tabs.

const API = 'http://localhost:8000';
const POLL_MS = 2000;
const STALL_MS = 3 * 60 * 1000;   // no progress for 3 min: warn, keep waiting
const MAX_MS = 20 * 60 * 1000;    // stop waiting after 20 min (server job may still run)
export const AUTO_RETRY_ROUNDS = 2;   // automatic re-runs for failed stocks
const RETRY_BACKOFF_MS = 10 * 1000;

export interface FailedStock {
  symbol: string;
  status?: string;
  reason?: string;
}

interface JobStatus {
  ok: boolean;
  error?: string;
  state: 'running' | 'done' | 'failed';
  total: number;
  done: number;
  saved: number;
  failed: FailedStock[];
  missing: string[];
}

interface RoundResult {
  ok: boolean;
  saved: number;
  failed: FailedStock[];
  missing: string[];
}

interface EnrichState {
  enriching: boolean;
  message: string;
  failed: FailedStock[];
}

const IDLE: EnrichState = { enriching: false, message: '', failed: [] };

// Per-tab state, keyed by tab name ('top15' | 'legacy')
const states = new Map<string, EnrichState>();
const listeners = new Map<string, Set<() => void>>();
const busy = new Set<string>();
// Table refresh for the tab that is currently mounted; removed on unmount
const refreshers = new Map<string, () => Promise<void>>();

const getState = (key: string): EnrichState => states.get(key) ?? IDLE;

function patch(key: string, change: Partial<EnrichState>) {
  states.set(key, { ...getState(key), ...change });
  listeners.get(key)?.forEach(listener => listener());
}

function subscribe(key: string, listener: () => void) {
  if (!listeners.has(key)) listeners.set(key, new Set());
  listeners.get(key)!.add(listener);
  return () => { listeners.get(key)?.delete(listener); };
}

const sleep = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));

// One background job for these symbols, polled until it reports done.
async function runRound(key: string, symbols: string[], label: string): Promise<RoundResult> {
  const failedRound: RoundResult = { ok: false, saved: 0, failed: [], missing: [] };

  const startRes = await fetch(`${API}/api/enrichment/conviction/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ symbols })
  });
  const start = await startRes.json();
  if (!startRes.ok || !start.ok) {
    patch(key, { message: `❌ ${label}: could not start: ${start.error || start.detail || startRes.status}` });
    return failedRound;
  }

  if (start.attached) {
    patch(key, { message: `⏳ ${label}: another enrichment is already running, showing its progress...` });
  }

  const began = Date.now();
  let lastDone = -1;
  let lastChange = Date.now();

  while (true) {
    await sleep(POLL_MS);
    const res = await fetch(`${API}/api/enrichment/conviction/status/${start.job_id}`);
    const job: JobStatus = await res.json();

    if (!job.ok) {
      patch(key, { message: `❌ ${label}: ${job.error}` });
      return failedRound;
    }
    if (job.state === 'failed') {
      patch(key, { message: `❌ ${label}: enrichment failed: ${job.error}` });
      return failedRound;
    }
    if (job.state === 'done') {
      return { ok: true, saved: job.saved, failed: job.failed, missing: job.missing };
    }

    if (job.done !== lastDone) {
      lastDone = job.done;
      lastChange = Date.now();
    }
    const detail = job.failed.length ? `, ${job.failed.length} failed so far` : '';

    if (Date.now() - lastChange > STALL_MS) {
      patch(key, { message: `⚠️ ${label}: no progress for 3 minutes (${job.done}/${job.total}). Check that Ollama is running and not out of memory. Still waiting...` });
    } else {
      patch(key, { message: `⏳ ${label}: ${job.done}/${job.total} processed, ${job.saved} saved${detail}` });
    }

    if (Date.now() - began > MAX_MS) {
      patch(key, { message: `❌ ${label}: gave up after 20 minutes at ${job.done}/${job.total}. The job may still be running on the server.` });
      return failedRound;
    }
  }
}

async function enrichAll(key: string, symbols: string[]) {
  if (busy.has(key) || symbols.length === 0) return;
  busy.add(key);
  patch(key, { enriching: true, failed: [], message: `⏳ Starting enrichment of ${symbols.length} stocks...` });

  const total = symbols.length;
  let pending = symbols;
  let saved = 0;
  let missing: string[] = [];
  let lastFailed: FailedStock[] = [];
  let errored = false;

  try {
    for (let round = 0; round <= AUTO_RETRY_ROUNDS; round++) {
      if (round > 0) {
        patch(key, { message: `⏳ Retry ${round} of ${AUTO_RETRY_ROUNDS}: ${pending.length} failed stock(s), starting in ${RETRY_BACKOFF_MS / 1000}s...` });
        await sleep(RETRY_BACKOFF_MS);
      }

      const result = await runRound(key, pending, round ? `Retry ${round}` : 'Enrich');
      if (!result.ok) {
        errored = true; // runRound already set the error message; keep it
        break;
      }

      saved += result.saved;
      missing = result.missing;
      lastFailed = result.failed;
      await refreshers.get(key)?.();

      pending = result.failed.map(f => f.symbol);
      if (pending.length === 0) break;
    }

    if (!errored) {
      if (lastFailed.length === 0) {
        const notInDb = missing.length ? ` (${missing.length} not in database: ${missing.join(', ')})` : '';
        patch(key, { message: `✅ Done: ${saved}/${total} saved${notInDb}` });
      } else {
        const examples = lastFailed.slice(0, 3)
          .map(f => `${f.symbol}: ${(f.reason || f.status || 'failed').slice(0, 80)}`)
          .join('; ');
        patch(key, { message: `⚠️ Done: ${saved}/${total} saved, ${lastFailed.length} still failing after ${AUTO_RETRY_ROUNDS} automatic retries (e.g. ${examples}). Use "Retry failed" to try again.` });
      }
    }
  } catch (err) {
    patch(key, { message: `❌ Enrichment failed: ${err}` });
  } finally {
    patch(key, { failed: lastFailed, enriching: false });
    busy.delete(key);
  }
}

export function useConvictionEnrich(key: string, onSaved: () => Promise<void>) {
  const state = useSyncExternalStore(
    useCallback((listener: () => void) => subscribe(key, listener), [key]),
    () => getState(key)
  );

  // Refresh the table only while this tab is mounted; the job keeps running either way
  useEffect(() => {
    refreshers.set(key, onSaved);
    return () => {
      if (refreshers.get(key) === onSaved) refreshers.delete(key);
    };
  }, [key, onSaved]);

  const start = useCallback((symbols: string[]) => { void enrichAll(key, symbols); }, [key]);
  const retryFailed = useCallback(() => {
    void enrichAll(key, getState(key).failed.map(f => f.symbol));
  }, [key]);

  return {
    enriching: state.enriching,
    message: state.message,
    failed: state.failed,
    enrichAll: start,
    retryFailed
  };
}
