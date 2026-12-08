-- db/init/01_cost_snapshots.sql
-- Runs automatically on first container start (via docker-entrypoint-initdb.d).

CREATE TABLE IF NOT EXISTS cost_snapshots (
    date        DATE            NOT NULL,
    service     TEXT            NOT NULL,
    account_id  TEXT            NOT NULL,
    amount      NUMERIC(18, 6)  NOT NULL,
    currency    TEXT            NOT NULL,
    PRIMARY KEY (date, service, account_id)
);

-- Helpful index for Grafana time-series queries
CREATE INDEX IF NOT EXISTS idx_cost_snapshots_date
    ON cost_snapshots (date DESC);
