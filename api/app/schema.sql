CREATE TABLE IF NOT EXISTS app_config (
    k text PRIMARY KEY,
    v text NOT NULL
);

CREATE TABLE IF NOT EXISTS provider_state (
    provider_id text PRIMARY KEY,
    enabled boolean NOT NULL DEFAULT true,
    cooldown_until timestamptz,
    consecutive_errors integer NOT NULL DEFAULT 0,
    last_error text,
    last_ok timestamptz,
    last_latency_ms integer,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS provider_keys (
    provider_id text PRIMARY KEY,
    ciphertext text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS request_log (
    id bigserial PRIMARY KEY,
    ts timestamptz NOT NULL DEFAULT now(),
    request_id text,
    alias text,
    provider text,
    model text,
    status integer,
    ok boolean NOT NULL DEFAULT false,
    latency_ms integer,
    prompt_tokens integer,
    completion_tokens integer,
    total_tokens integer,
    tokens_source text,
    stream boolean NOT NULL DEFAULT false,
    client text,
    error text
);
CREATE INDEX IF NOT EXISTS request_log_ts_idx ON request_log (ts DESC);
CREATE INDEX IF NOT EXISTS request_log_provider_idx ON request_log (provider, ts DESC);

CREATE TABLE IF NOT EXISTS task_queue (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    status text NOT NULL DEFAULT 'queued',
    alias text,
    payload jsonb NOT NULL,
    result jsonb,
    error text,
    attempts integer NOT NULL DEFAULT 0,
    next_attempt_at timestamptz DEFAULT now(),
    dedupe_key text,
    client text
);
CREATE INDEX IF NOT EXISTS task_queue_status_idx ON task_queue (status, next_attempt_at);
CREATE INDEX IF NOT EXISTS task_queue_dedupe_idx ON task_queue (dedupe_key, created_at DESC);

CREATE TABLE IF NOT EXISTS quota_window (
    provider_id text NOT NULL,
    window_kind text NOT NULL,
    used_requests bigint NOT NULL DEFAULT 0,
    used_tokens bigint NOT NULL DEFAULT 0,
    limit_requests bigint,
    limit_tokens bigint,
    source text NOT NULL DEFAULT 'estimated',
    reset_at timestamptz,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (provider_id, window_kind)
);
ALTER TABLE request_log ADD COLUMN IF NOT EXISTS synthetic boolean NOT NULL DEFAULT false;
ALTER TABLE request_log ADD COLUMN IF NOT EXISTS priority text;
UPDATE request_log SET synthetic = true WHERE provider = 'mock' AND synthetic = false;

CREATE TABLE IF NOT EXISTS quota_snapshot (
    provider_id text PRIMARY KEY,
    captured_at timestamptz NOT NULL DEFAULT now(),
    source text NOT NULL DEFAULT 'provider',
    requests_limit bigint,
    requests_remaining bigint,
    requests_reset_at timestamptz,
    tokens_limit bigint,
    tokens_remaining bigint,
    tokens_reset_at timestamptz,
    retry_after_seconds double precision,
    raw jsonb
);

CREATE TABLE IF NOT EXISTS provider_cooldown_log (
    id bigserial PRIMARY KEY,
    provider_id text NOT NULL,
    ts timestamptz NOT NULL DEFAULT now(),
    status integer,
    reason text,
    cooldown_seconds integer
);
CREATE TABLE IF NOT EXISTS model_state (
    provider_id text NOT NULL,
    model_id text NOT NULL,
    cooldown_until timestamptz,
    consecutive_errors integer NOT NULL DEFAULT 0,
    last_error text,
    last_ok timestamptz,
    last_latency_ms integer,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (provider_id, model_id)
);

CREATE TABLE IF NOT EXISTS usage_counter (
    scope text NOT NULL,
    key text NOT NULL,
    window_kind text NOT NULL,
    window_start timestamptz NOT NULL,
    requests bigint NOT NULL DEFAULT 0,
    tokens bigint NOT NULL DEFAULT 0,
    audio_seconds bigint NOT NULL DEFAULT 0,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (scope, key, window_kind, window_start)
);
CREATE INDEX IF NOT EXISTS usage_counter_key_idx ON usage_counter (key, window_start DESC);