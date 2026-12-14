-- Self-improvement layer: scheduler activity, a retry queue for failed database work,
-- harness history, and analysis / code-change records written by the AI helpers.

CREATE TABLE IF NOT EXISTS job_runs (
    id          bigserial PRIMARY KEY,
    job         text        NOT NULL,
    started_at  timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    status      text        NOT NULL DEFAULT 'running'
                CHECK (status IN ('running', 'ok', 'failed', 'retry_queued')),
    attempt     integer     NOT NULL DEFAULT 1,
    message     text
);
CREATE INDEX IF NOT EXISTS job_runs_job_started_idx ON job_runs (job, started_at DESC);

CREATE TABLE IF NOT EXISTS task_queue (
    id           bigserial PRIMARY KEY,
    task         text        NOT NULL,
    payload      jsonb       NOT NULL DEFAULT '{}'::jsonb,
    status       text        NOT NULL DEFAULT 'queued'
                 CHECK (status IN ('queued', 'done', 'failed')),
    attempts     integer     NOT NULL DEFAULT 0,
    max_attempts integer     NOT NULL DEFAULT 3,
    next_try_at  timestamptz NOT NULL DEFAULT now(),
    last_error   text,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS task_queue_due_idx ON task_queue (status, next_try_at);

CREATE TABLE IF NOT EXISTS harness_runs (
    id        bigserial PRIMARY KEY,
    run_at    timestamptz NOT NULL DEFAULT now(),
    pass_count integer    NOT NULL,
    warn_count integer    NOT NULL,
    fail_count integer    NOT NULL,
    checks    jsonb       NOT NULL
);

CREATE TABLE IF NOT EXISTS analysis_notes (
    id         bigserial PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    source     text        NOT NULL,
    kind       text        NOT NULL CHECK (kind IN ('analysis', 'code_proposal')),
    title      text        NOT NULL,
    body       text        NOT NULL,
    target     text,
    status     text        NOT NULL DEFAULT 'recorded'
               CHECK (status IN ('recorded', 'pending', 'applied', 'rejected', 'failed'))
);

CREATE TABLE IF NOT EXISTS code_changes (
    id          bigserial PRIMARY KEY,
    applied_at  timestamptz NOT NULL DEFAULT now(),
    note_id     bigint REFERENCES analysis_notes(id),
    path        text        NOT NULL,
    before_text text,
    after_text  text        NOT NULL,
    checks      text,
    rolled_back boolean     NOT NULL DEFAULT false
);
