CREATE TABLE cameras (
    id            VARCHAR(100) PRIMARY KEY,
    name          VARCHAR(200),
    location      VARCHAR(200),
    status        VARCHAR(50) NOT NULL DEFAULT 'unknown',
    last_seen_at  TIMESTAMPTZ
);

CREATE TABLE events (
    id            UUID PRIMARY KEY,
    camera_id     VARCHAR(100) NOT NULL REFERENCES cameras(id),
    type          VARCHAR(100) NOT NULL,
    confidence    DOUBLE PRECISION NOT NULL,
    bbox          JSONB NOT NULL,
    snapshot_key  VARCHAR(500) NOT NULL,
    captured_at   TIMESTAMPTZ NOT NULL,
    detected_at   TIMESTAMPTZ NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Supports "filter by camera, newest first" and the keyset pagination that
-- ordering needs; DESC matches the query's ORDER BY exactly so Postgres can
-- walk the index instead of sorting.
CREATE INDEX idx_events_camera_captured_at ON events (camera_id, captured_at DESC);

-- Same reasoning for "filter by detection type, newest first".
CREATE INDEX idx_events_type_captured_at ON events (type, captured_at DESC);
