-- Scaleseal schema, version 1.
-- Requires PostGIS and pg_trgm.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE jurisdictions (
    code                  text PRIMARY KEY,
    name                  text NOT NULL,
    level                 text NOT NULL CHECK (level IN ('state', 'county', 'city')),
    state                 char(2) NOT NULL,
    county                text,
    agency                text NOT NULL,
    division              text,
    website               text,
    complaint_url         text,
    complaint_email       text,
    complaint_phone       text,
    records_url           text,
    records_email         text,
    records_law_name      text,
    records_law_citation  text,
    price_check_threshold numeric(5, 4),
    last_verified         date,
    notes                 text,
    updated_at            timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX jurisdictions_state_idx ON jurisdictions (state, level);

CREATE TABLE sources (
    id                bigserial PRIMARY KEY,
    source_key        text NOT NULL,
    adapter           text NOT NULL,
    kind              text NOT NULL CHECK (kind IN ('published', 'records_request', 'demo')),
    jurisdiction_code text REFERENCES jurisdictions (code),
    title             text NOT NULL,
    url               text,
    content_sha256    text NOT NULL,
    retrieved_at      timestamptz NOT NULL,
    record_count      integer NOT NULL DEFAULT 0,
    warning_count     integer NOT NULL DEFAULT 0,
    notes             text,
    loaded_at         timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source_key, content_sha256)
);

CREATE TABLE stores (
    id              text PRIMARY KEY,
    match_key       text NOT NULL UNIQUE,
    name            text NOT NULL,
    chain           text,
    store_number    text,
    address         text,
    city            text,
    state           char(2) NOT NULL,
    zip             text,
    county          text,
    geom            geometry(Point, 4326),
    geocode_source  text CHECK (geocode_source IN ('source', 'census', 'manual')),
    search_text     text GENERATED ALWAYS AS (
                        lower(name || ' ' || coalesce(chain, '') || ' ' || coalesce(address, '') || ' '
                              || coalesce(city, '') || ' ' || state || ' ' || coalesce(zip, ''))
                    ) STORED,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX stores_geom_idx ON stores USING gist (geom);
CREATE INDEX stores_search_trgm_idx ON stores USING gin (search_text gin_trgm_ops);
CREATE INDEX stores_state_idx ON stores (state, city);
CREATE INDEX stores_chain_idx ON stores (chain);

CREATE TABLE inspections (
    id                bigserial PRIMARY KEY,
    record_uid        text NOT NULL UNIQUE,
    store_id          text NOT NULL REFERENCES stores (id) ON DELETE CASCADE,
    source_id         bigint NOT NULL REFERENCES sources (id),
    source_record_id  text NOT NULL,
    jurisdiction_code text NOT NULL REFERENCES jurisdictions (code),
    record_type       text NOT NULL CHECK (record_type IN ('inspection', 'penalty')),
    inspection_date   date NOT NULL,
    date_precision    text NOT NULL DEFAULT 'day' CHECK (date_precision IN ('day', 'month')),
    inspection_type   text NOT NULL CHECK (inspection_type IN
                          ('price_verification', 'fuel_dispenser', 'scale', 'package', 'other')),
    inspection_stage  text,
    result            text NOT NULL DEFAULT 'unknown' CHECK (result IN ('pass', 'fail', 'unknown')),
    items_checked     integer CHECK (items_checked >= 0),
    overcharges       integer CHECK (overcharges >= 0),
    undercharges      integer CHECK (undercharges >= 0),
    devices_tested    integer CHECK (devices_tested >= 0),
    devices_rejected  integer CHECK (devices_rejected >= 0),
    seal_status       text,
    penalty_amount    numeric(12, 2) CHECK (penalty_amount >= 0),
    notes             text,
    source_url        text,
    raw               jsonb NOT NULL DEFAULT '{}'::jsonb,
    loaded_at         timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    CHECK (record_type <> 'penalty' OR penalty_amount IS NOT NULL)
);
CREATE INDEX inspections_store_idx ON inspections (store_id, inspection_date DESC, id DESC);
CREATE INDEX inspections_jurisdiction_idx ON inspections (jurisdiction_code, inspection_type, inspection_date);
CREATE INDEX inspections_date_idx ON inspections (inspection_date DESC);
CREATE INDEX inspections_source_idx ON inspections (source_id);

CREATE TABLE geocode_cache (
    query        text PRIMARY KEY,
    latitude     double precision,
    longitude    double precision,
    matched      text,
    geocoder     text NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now()
);

-- One row per store with the facts the map and the store page lead with.
CREATE MATERIALIZED VIEW store_status AS
SELECT
    s.id AS store_id,
    agg.last_activity,
    coalesce(agg.record_count, 0) AS record_count,
    coalesce(agg.price_checks, 0) AS price_checks,
    coalesce(agg.price_fails, 0) AS price_fails,
    coalesce(agg.device_tests, 0) AS device_tests,
    coalesce(agg.device_fails, 0) AS device_fails,
    coalesce(agg.fines_count, 0) AS fines_count,
    coalesce(agg.fines_total, 0) AS fines_total,
    coalesce(recent.checks, 0) AS recent_price_checks,
    coalesce(recent.fails, 0) AS recent_price_fails,
    latest_price.result AS last_price_result,
    latest_price.inspection_date AS last_price_date,
    latest_any.result AS last_result,
    latest_any.inspection_date AS last_inspection_date,
    CASE
        WHEN latest_price.result IS NOT NULL THEN
            CASE
                WHEN latest_price.result = 'fail' THEN 'failing'
                WHEN coalesce(recent.fails, 0) > 0 THEN 'mixed'
                ELSE 'passing'
            END
        WHEN latest_any.result = 'fail' THEN 'failing'
        WHEN latest_any.result = 'pass' THEN 'passing'
        WHEN coalesce(agg.fines_count, 0) > 0 THEN 'failing'
        ELSE 'unknown'
    END AS status
FROM stores s
LEFT JOIN LATERAL (
    SELECT
        max(i.inspection_date) AS last_activity,
        count(*) AS record_count,
        count(*) FILTER (WHERE i.record_type = 'inspection' AND i.inspection_type = 'price_verification'
                           AND i.result IN ('pass', 'fail')) AS price_checks,
        count(*) FILTER (WHERE i.record_type = 'inspection' AND i.inspection_type = 'price_verification'
                           AND i.result = 'fail') AS price_fails,
        count(*) FILTER (WHERE i.record_type = 'inspection' AND i.inspection_type IN ('fuel_dispenser', 'scale')
                           AND i.result IN ('pass', 'fail')) AS device_tests,
        count(*) FILTER (WHERE i.record_type = 'inspection' AND i.inspection_type IN ('fuel_dispenser', 'scale')
                           AND i.result = 'fail') AS device_fails,
        count(*) FILTER (WHERE i.record_type = 'penalty') AS fines_count,
        sum(i.penalty_amount) FILTER (WHERE i.record_type = 'penalty') AS fines_total
    FROM inspections i
    WHERE i.store_id = s.id
) agg ON true
LEFT JOIN LATERAL (
    SELECT count(*) AS checks, count(*) FILTER (WHERE r.result = 'fail') AS fails
    FROM (
        SELECT i.result FROM inspections i
        WHERE i.store_id = s.id AND i.record_type = 'inspection'
          AND i.inspection_type = 'price_verification' AND i.result IN ('pass', 'fail')
        ORDER BY i.inspection_date DESC, i.id DESC
        LIMIT 4
    ) r
) recent ON true
LEFT JOIN LATERAL (
    SELECT i.result, i.inspection_date FROM inspections i
    WHERE i.store_id = s.id AND i.record_type = 'inspection'
      AND i.inspection_type = 'price_verification' AND i.result IN ('pass', 'fail')
    ORDER BY i.inspection_date DESC, i.id DESC
    LIMIT 1
) latest_price ON true
LEFT JOIN LATERAL (
    SELECT i.result, i.inspection_date FROM inspections i
    WHERE i.store_id = s.id AND i.record_type = 'inspection' AND i.result IN ('pass', 'fail')
    ORDER BY i.inspection_date DESC, (i.result = 'fail') DESC, i.id DESC
    LIMIT 1
) latest_any ON true;

CREATE UNIQUE INDEX store_status_store_idx ON store_status (store_id);
CREATE INDEX store_status_status_idx ON store_status (status);
