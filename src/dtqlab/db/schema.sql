-- Deney veritabanı. Gözlem kayıtları (attempts, events) ile iş etkisi (effects) ayrı tutulur.

CREATE TABLE IF NOT EXISTS runs (
    run_id      text PRIMARY KEY,
    campaign    text NOT NULL,
    config      jsonb NOT NULL,
    created_utc timestamptz NOT NULL DEFAULT now()
);

-- Gönderim manifesti: her mantıksal iş, mesajı yayımlanmadan önce buraya yazılır.
CREATE TABLE IF NOT EXISTS manifest (
    run_id         text NOT NULL REFERENCES runs,
    logical_job_id text NOT NULL,
    task_id        uuid NOT NULL,
    is_target      boolean NOT NULL,
    params         jsonb NOT NULL DEFAULT '{}',
    PRIMARY KEY (run_id, task_id)
);

-- Her yürütme denemesi. attempt_no aynı mantıksal iş içindeki sıradır.
CREATE TABLE IF NOT EXISTS attempts (
    attempt_id     uuid PRIMARY KEY,
    run_id         text NOT NULL REFERENCES runs,
    logical_job_id text NOT NULL,
    attempt_no     integer NOT NULL,
    task_id        uuid NOT NULL,
    worker         text NOT NULL,
    container      text NOT NULL,
    pid            integer NOT NULL,
    redelivered    boolean NOT NULL,
    retries        integer NOT NULL,
    started_mono   bigint NOT NULL,
    started_utc    timestamptz NOT NULL,
    UNIQUE (run_id, logical_job_id, attempt_no)
);

-- Yalnızca eklemeye açık olay günlüğü.
CREATE TABLE IF NOT EXISTS events (
    event_id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id         text NOT NULL REFERENCES runs,
    logical_job_id text,
    task_id        uuid,
    attempt_id     uuid,
    source         text NOT NULL,
    event          text NOT NULL,
    mono_ns        bigint NOT NULL,
    utc            timestamptz NOT NULL,
    details        jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS events_run_event ON events (run_id, event);

CREATE OR REPLACE FUNCTION forbid_event_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'events tablosu yalnızca eklemeye açıktır';
END $$;
CREATE OR REPLACE TRIGGER events_append_only
    BEFORE UPDATE OR DELETE ON events
    FOR EACH ROW EXECUTE FUNCTION forbid_event_change();

-- İş etkisi. Tekillik yalnızca atomik korumanın açık olduğu satırlarda (K3, K4) uygulanır;
-- K0-K2 satırlarında aynı iş için ikinci bir kayıt bilerek mümkündür.
CREATE TABLE IF NOT EXISTS effects (
    effect_id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id         text NOT NULL REFERENCES runs,
    logical_job_id text NOT NULL,
    attempt_id     uuid NOT NULL REFERENCES attempts,
    worker         text NOT NULL,
    result_hash    text NOT NULL,
    guarded        boolean NOT NULL,
    written_mono   bigint NOT NULL,
    created_utc    timestamptz NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS effects_guarded_once
    ON effects (run_id, logical_job_id) WHERE guarded;
CREATE INDEX IF NOT EXISTS effects_run_job ON effects (run_id, logical_job_id);
