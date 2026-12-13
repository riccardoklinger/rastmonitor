-- Enable PostGIS
CREATE EXTENSION IF NOT EXISTS postgis;

-- Static parking facilities (from ParkingTablePublication, refreshed once daily)
CREATE TABLE IF NOT EXISTS parking_sites (
    datex_id        TEXT PRIMARY KEY,
    version         TEXT,
    name            TEXT,
    official_spaces INTEGER,
    total_spaces    INTEGER,
    address         TEXT,
    address_id      TEXT,
    street          TEXT,
    house_number    TEXT,
    postcode        TEXT,
    city            TEXT,
    country         TEXT,
    state_code      TEXT,
    state_name      TEXT,
    location        geometry(Point, 4326) NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS parking_sites_location_idx ON parking_sites USING GIST (location);

-- Raw occupancy snapshots (from ParkingStatusPublication, every 15 min)
-- Pruned automatically after 72 hours by prune_raw.py
CREATE TABLE IF NOT EXISTS parking_status (
    id                  BIGSERIAL PRIMARY KEY,
    datex_id            TEXT NOT NULL REFERENCES parking_sites(datex_id) ON DELETE CASCADE,
    occupancy_pct       NUMERIC(5, 2),   -- 0–100+; values >100 indicate overcrowded
    vacant_spaces       INTEGER,
    occupied_spaces     INTEGER,
    vehicle_count       INTEGER,
    occupancy_trend     TEXT,            -- ParkingOccupancyTrendEnum
    site_status         TEXT,            -- ParkingSiteStatusEnum
    opening_status      TEXT,            -- OpeningStatusEnum
    status_origin_time  TIMESTAMPTZ,     -- parkingStatusOriginTime from source
    fetched_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT parking_status_dataset_start CHECK (fetched_at >= TIMESTAMPTZ '2026-07-01 00:00:00+00')
);

CREATE INDEX IF NOT EXISTS parking_status_datex_id_fetched_idx
    ON parking_status (datex_id, fetched_at DESC);
CREATE INDEX IF NOT EXISTS parking_status_fetched_at_idx
    ON parking_status (fetched_at DESC);

-- Live view: the single most recent scrape per parking site
CREATE OR REPLACE VIEW parking_status_live AS
SELECT DISTINCT ON (datex_id)
    datex_id,
    occupancy_pct,
    vacant_spaces,
    occupied_spaces,
    occupancy_trend,
    site_status,
    opening_status,
    status_origin_time,
    fetched_at
FROM parking_status
ORDER BY datex_id, fetched_at DESC;

-- Daily aggregates per parking site (kept for 6 months)
-- Populated by aggregate_daily.py at 02:00; pruned by prune_raw.py at 02:30
CREATE TABLE IF NOT EXISTS parking_status_daily (
    id           BIGSERIAL PRIMARY KEY,
    datex_id     TEXT NOT NULL REFERENCES parking_sites(datex_id) ON DELETE CASCADE,
    day          DATE NOT NULL,
    mean_occ     NUMERIC(5, 2),
    max_occ      NUMERIC(5, 2),
    min_occ      NUMERIC(5, 2),
    median_occ   NUMERIC(5, 2),
    sample_count INTEGER,
    CONSTRAINT parking_status_daily_dataset_start CHECK (day >= DATE '2026-07-01'),
    UNIQUE (datex_id, day)
);

CREATE INDEX IF NOT EXISTS parking_status_daily_datex_day_idx
    ON parking_status_daily (datex_id, day DESC);

CREATE TABLE IF NOT EXISTS filter_link_views (
    day             DATE NOT NULL DEFAULT CURRENT_DATE,
    parameter_name  TEXT NOT NULL CHECK (parameter_name IN ('operator', 'road', 'state')),
    parameter_value TEXT NOT NULL CHECK (length(parameter_value) BETWEEN 1 AND 200),
    count           BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (day, parameter_name, parameter_value)
);

CREATE SCHEMA IF NOT EXISTS routing;

CREATE TABLE IF NOT EXISTS routing.isochrone_usage_daily (
    day date PRIMARY KEY,
    requests bigint NOT NULL DEFAULT 0 CHECK (requests >= 0),
    successes bigint NOT NULL DEFAULT 0 CHECK (successes >= 0 AND successes <= requests)
);
