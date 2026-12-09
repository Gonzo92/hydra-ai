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
-- Local (own-hardware) traffic stays marked after local.yaml is disabled or removed.
ALTER TABLE request_log ADD COLUMN IF NOT EXISTS is_local boolean NOT NULL DEFAULT false;
CREATE INDEX IF NOT EXISTS request_log_local_idx ON request_log (is_local, ts DESC);
-- Explicitly paid traffic and its estimated charge (USD, from provider usage).
ALTER TABLE request_log ADD COLUMN IF NOT EXISTS is_paid boolean NOT NULL DEFAULT false;
ALTER TABLE request_log ADD COLUMN IF NOT EXISTS cost_usd double precision;
CREATE INDEX IF NOT EXISTS request_log_paid_idx ON request_log (is_paid, ts DESC);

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
-- Phase 5: assistant
CREATE TABLE IF NOT EXISTS conversations (
    id uuid PRIMARY KEY,
    title text NOT NULL DEFAULT 'New conversation',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    archived boolean NOT NULL DEFAULT false,
    pinned boolean NOT NULL DEFAULT false,
    model text NOT NULL DEFAULT 'hydra-auto',
    summary text,
    message_count integer NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS conversations_updated_idx ON conversations (updated_at DESC);

CREATE TABLE IF NOT EXISTS messages (
    id bigserial PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role text NOT NULL,
    content text NOT NULL DEFAULT '',
    model text,
    provider text,
    tokens integer,
    kind text NOT NULL DEFAULT 'message',
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS messages_conv_idx ON messages (conversation_id, id);
CREATE INDEX IF NOT EXISTS messages_fts_idx ON messages USING gin (to_tsvector('simple', content));

CREATE TABLE IF NOT EXISTS memories (
    id bigserial PRIMARY KEY,
    label text NOT NULL DEFAULT '',
    value text NOT NULL,
    kind text NOT NULL DEFAULT 'explicit',
    enabled boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS memories_fts_idx ON memories USING gin (to_tsvector('simple', value));

CREATE TABLE IF NOT EXISTS preferences (
    key text PRIMARY KEY,
    value jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS task_events (
    id bigserial PRIMARY KEY,
    task_id uuid NOT NULL,
    ts timestamptz NOT NULL DEFAULT now(),
    kind text NOT NULL,
    detail jsonb
);
CREATE INDEX IF NOT EXISTS task_events_task_idx ON task_events (task_id, id);

ALTER TABLE task_queue ADD COLUMN IF NOT EXISTS title text;
ALTER TABLE task_queue ADD COLUMN IF NOT EXISTS priority text NOT NULL DEFAULT 'normal';
ALTER TABLE task_queue ADD COLUMN IF NOT EXISTS paused boolean NOT NULL DEFAULT false;
ALTER TABLE task_queue ADD COLUMN IF NOT EXISTS cancelled boolean NOT NULL DEFAULT false;
ALTER TABLE task_queue ADD COLUMN IF NOT EXISTS schedule_at timestamptz;
ALTER TABLE task_queue ADD COLUMN IF NOT EXISTS tokens_used bigint NOT NULL DEFAULT 0;
ALTER TABLE task_queue ADD COLUMN IF NOT EXISTS max_attempts integer NOT NULL DEFAULT 8;
-- Phase 5.1: multi-user + local memory
CREATE TABLE IF NOT EXISTS users (
    id uuid PRIMARY KEY,
    username text NOT NULL UNIQUE,
    display_name text,
    password_hash text NOT NULL,
    role text NOT NULL DEFAULT 'user',
    enabled boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE conversations ADD COLUMN IF NOT EXISTS owner_id uuid;
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS temporary boolean NOT NULL DEFAULT false;
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS project text;
ALTER TABLE memories ADD COLUMN IF NOT EXISTS owner_id uuid;
ALTER TABLE memories ADD COLUMN IF NOT EXISTS category text NOT NULL DEFAULT 'semantic';
ALTER TABLE memories ADD COLUMN IF NOT EXISTS project text;
ALTER TABLE memories ADD COLUMN IF NOT EXISTS source_conversation uuid;
ALTER TABLE memories ADD COLUMN IF NOT EXISTS source_message bigint;
ALTER TABLE memories ADD COLUMN IF NOT EXISTS confidence numeric NOT NULL DEFAULT 0.8;
ALTER TABLE memories ADD COLUMN IF NOT EXISTS origin text NOT NULL DEFAULT 'explicit';
ALTER TABLE memories ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT 'active';
ALTER TABLE memories ADD COLUMN IF NOT EXISTS superseded_by bigint;
ALTER TABLE memories ADD COLUMN IF NOT EXISTS relevance integer NOT NULL DEFAULT 50;
ALTER TABLE memories ADD COLUMN IF NOT EXISTS embedding jsonb;
ALTER TABLE memories ADD COLUMN IF NOT EXISTS embedding_model text;
ALTER TABLE task_queue ADD COLUMN IF NOT EXISTS owner_id uuid;
ALTER TABLE request_log ADD COLUMN IF NOT EXISTS user_id uuid;

CREATE TABLE IF NOT EXISTS user_preferences (
    owner_id uuid NOT NULL,
    key text NOT NULL,
    value jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, key)
);

CREATE TABLE IF NOT EXISTS memory_runs (
    id bigserial PRIMARY KEY,
    kind text NOT NULL,
    owner_id uuid,
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    detail jsonb
);

CREATE INDEX IF NOT EXISTS conversations_owner_idx ON conversations (owner_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS memories_owner_idx ON memories (owner_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS memories_category_idx ON memories (owner_id, category, status);
-- Phase 5.4: sessions + push
ALTER TABLE users ADD COLUMN IF NOT EXISTS session_version integer NOT NULL DEFAULT 0;
CREATE TABLE IF NOT EXISTS push_subscriptions (
    id bigserial PRIMARY KEY,
    owner_id uuid NOT NULL,
    endpoint text NOT NULL UNIQUE,
    p256dh text NOT NULL,
    auth text NOT NULL,
    user_agent text,
    created_at timestamptz NOT NULL DEFAULT now(),
    last_ok timestamptz,
    failures integer NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS push_sub_owner_idx ON push_subscriptions (owner_id);
CREATE TABLE IF NOT EXISTS notifications (
    id bigserial PRIMARY KEY,
    owner_id uuid NOT NULL,
    kind text NOT NULL,
    title text NOT NULL,
    body text NOT NULL,
    url text,
    ref text,
    created_at timestamptz NOT NULL DEFAULT now(),
    read_at timestamptz,
    delivered integer NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS notifications_owner_idx ON notifications (owner_id, created_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS notifications_dedupe_idx ON notifications (owner_id, kind, ref)
    WHERE ref IS NOT NULL;
-- Phase 5.5: passwordless device identity
CREATE TABLE IF NOT EXISTS devices (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL,
    token_hash text NOT NULL UNIQUE,
    label text,
    created_at timestamptz NOT NULL DEFAULT now(),
    last_seen timestamptz,
    revoked boolean NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS devices_owner_idx ON devices (owner_id);

CREATE TABLE IF NOT EXISTS pairing_codes (
    code text PRIMARY KEY,
    owner_id uuid,
    role text NOT NULL DEFAULT 'user',
    created_by uuid,
    expires_at timestamptz NOT NULL,
    used_at timestamptz
);

-- Phase 8.2: mobile-first onboarding
-- Invitation codes are deliberately a separate namespace from pairing codes:
-- a pairing code attaches a device to an existing profile, an invitation code
-- creates a brand-new standard-user profile and can never carry admin rights.
CREATE TABLE IF NOT EXISTS invite_codes (
    code text PRIMARY KEY,
    created_by uuid,
    label text,
    role text NOT NULL DEFAULT 'user',
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    used_by uuid,
    used_at timestamptz,
    CONSTRAINT invite_codes_never_admin CHECK (role = 'user')
);
CREATE INDEX IF NOT EXISTS invite_codes_created_idx ON invite_codes (created_at DESC);

-- Small key/value store for instance-level switches (registration on/off).
CREATE TABLE IF NOT EXISTS instance_settings (
    key text PRIMARY KEY,
    value jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
-- Phase 7: personal skills
CREATE TABLE IF NOT EXISTS skill_configs (
    owner_id uuid NOT NULL,
    skill text NOT NULL,
    config jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, skill)
);
CREATE TABLE IF NOT EXISTS skill_cache (
    skill text NOT NULL,
    key text NOT NULL,
    payload jsonb NOT NULL,
    fetched_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (skill, key)
);
CREATE TABLE IF NOT EXISTS skill_secrets (
    name text PRIMARY KEY,
    ciphertext text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- Phase 9: deterministic personal automations
CREATE TABLE IF NOT EXISTS automations (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL,
    name text NOT NULL,
    objective text NOT NULL,
    spec jsonb NOT NULL,
    skill text NOT NULL,
    status text NOT NULL DEFAULT 'active',   -- active | paused | proposed
    enabled boolean NOT NULL DEFAULT true,
    state jsonb NOT NULL DEFAULT '{}'::jsonb,
    source text NOT NULL DEFAULT 'chat',     -- chat | app
    next_run_at timestamptz,
    last_run_at timestamptz,
    last_status text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS automations_due_idx ON automations (next_run_at) WHERE enabled;
CREATE INDEX IF NOT EXISTS automations_owner_idx ON automations (owner_id, created_at DESC);

CREATE TABLE IF NOT EXISTS automation_runs (
    id bigserial PRIMARY KEY,
    automation_id uuid NOT NULL,
    owner_id uuid NOT NULL,
    status text NOT NULL,                    -- success | failed | skipped
    summary text,
    detail jsonb,
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz
);
CREATE INDEX IF NOT EXISTS automation_runs_idx ON automation_runs (automation_id, id DESC);


-- Phase 10: per-user media for multimodal messages
CREATE TABLE IF NOT EXISTS media (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL,
    mime text NOT NULL,
    size_bytes integer NOT NULL,
    width integer,
    height integer,
    sha256 text NOT NULL,
    path text NOT NULL,
    original_name text,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS media_owner_idx ON media (owner_id, created_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS media_owner_digest_idx ON media (owner_id, sha256);
ALTER TABLE messages ADD COLUMN IF NOT EXISTS meta jsonb;

-- Phase 11: delivery tracking for native notifications
ALTER TABLE notifications ADD COLUMN IF NOT EXISTS delivered_at timestamptz;
ALTER TABLE notifications ADD COLUMN IF NOT EXISTS acknowledged_at timestamptz;
CREATE INDEX IF NOT EXISTS notifications_pending_idx
    ON notifications (owner_id, created_at DESC) WHERE delivered_at IS NULL;
