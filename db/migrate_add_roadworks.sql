CREATE TABLE IF NOT EXISTS roadwork_snapshots (
    id BIGSERIAL PRIMARY KEY,
    source_name TEXT NOT NULL,
    source_published_at TIMESTAMPTZ NOT NULL,
    imported_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    source_sha256 TEXT NOT NULL,
    source_xml_gzip BYTEA NOT NULL,
    UNIQUE (source_sha256)
);

CREATE TABLE IF NOT EXISTS roadwork_records (
    snapshot_id BIGINT NOT NULL REFERENCES roadwork_snapshots(id) ON DELETE CASCADE,
    situation_id TEXT NOT NULL,
    record_id TEXT NOT NULL,
    validity JSONB NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (snapshot_id, situation_id, record_id)
);

ALTER TABLE roadwork_records ADD COLUMN IF NOT EXISTS details JSONB NOT NULL DEFAULT '{}'::jsonb;

CREATE TABLE IF NOT EXISTS roadwork_features (
    id BIGSERIAL PRIMARY KEY,
    snapshot_id BIGINT NOT NULL,
    situation_id TEXT NOT NULL,
    record_id TEXT NOT NULL,
    properties JSONB NOT NULL,
    geom geometry(LineString, 4326) NOT NULL,
    FOREIGN KEY (snapshot_id, situation_id, record_id)
        REFERENCES roadwork_records(snapshot_id, situation_id, record_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS roadwork_features_record_idx
    ON roadwork_features (snapshot_id, situation_id, record_id);
CREATE INDEX IF NOT EXISTS roadwork_features_geom_idx ON roadwork_features USING GIST (geom);
CREATE INDEX IF NOT EXISTS roadwork_snapshots_imported_idx ON roadwork_snapshots (imported_at DESC, id DESC);

CREATE OR REPLACE FUNCTION roadwork_period_active(period JSONB, instant TIMESTAMPTZ)
RETURNS BOOLEAN LANGUAGE plpgsql STABLE AS $$
DECLARE
    local_time TIMESTAMP := instant AT TIME ZONE 'Europe/Berlin';
    clock TIME := local_time::time;
    anchors DATE[] := ARRAY[]::DATE[];
    anchor DATE;
    time_range JSONB;
    calendar JSONB;
    first_time TIME;
    last_time TIME;
    day_names TEXT[] := ARRAY['monday','tuesday','wednesday','thursday','friday','saturday','sunday'];
    month_names TEXT[] := ARRAY['january','february','march','april','may','june',
                                'july','august','september','october','november','december'];
BEGIN
    IF period->>'start' IS NOT NULL AND instant < (period->>'start')::timestamptz THEN
        RETURN FALSE;
    END IF;
    IF period->>'end' IS NOT NULL AND instant >= (period->>'end')::timestamptz THEN
        RETURN FALSE;
    END IF;
    IF jsonb_array_length(period->'times') = 0 THEN
        anchors := array_append(anchors, local_time::date);
    END IF;
    FOR time_range IN SELECT value FROM jsonb_array_elements(period->'times') LOOP
        first_time := (time_range->>0)::time;
        last_time := (time_range->>1)::time;
        IF first_time < last_time AND clock >= first_time AND clock < last_time THEN
            anchors := array_append(anchors, local_time::date);
        ELSIF first_time > last_time AND clock >= first_time THEN
            anchors := array_append(anchors, local_time::date);
        ELSIF first_time > last_time AND clock < last_time THEN
            anchors := array_append(anchors, local_time::date - 1);
        END IF;
    END LOOP;
    IF jsonb_array_length(period->'calendars') = 0 THEN
        RETURN cardinality(anchors) > 0;
    END IF;
    FOR calendar IN SELECT value FROM jsonb_array_elements(period->'calendars') LOOP
        FOREACH anchor IN ARRAY anchors LOOP
            IF (jsonb_array_length(calendar->'days') = 0 OR
                (calendar->'days') ? day_names[EXTRACT(ISODOW FROM anchor)::integer])
               AND (jsonb_array_length(calendar->'months') = 0 OR
                (calendar->'months') ? month_names[EXTRACT(MONTH FROM anchor)::integer]) THEN
                RETURN TRUE;
            END IF;
        END LOOP;
    END LOOP;
    RETURN FALSE;
END;
$$;

CREATE OR REPLACE FUNCTION roadwork_is_active(validity JSONB, instant TIMESTAMPTZ)
RETURNS BOOLEAN LANGUAGE plpgsql STABLE AS $$
DECLARE
    period JSONB;
    matches BOOLEAN := FALSE;
BEGIN
    IF validity->>'status' = 'active' THEN
        RETURN TRUE;
    ELSIF validity->>'status' = 'suspended' THEN
        RETURN FALSE;
    ELSIF validity->>'status' IS DISTINCT FROM 'definedByValidityTimeSpec' THEN
        RAISE EXCEPTION 'Unsupported roadwork validity status: %', validity->>'status';
    END IF;
    IF instant < (validity->>'start')::timestamptz
       OR (validity->>'end' IS NOT NULL AND instant >= (validity->>'end')::timestamptz) THEN
        RETURN FALSE;
    END IF;
    matches := jsonb_array_length(validity->'valid') = 0;
    FOR period IN SELECT value FROM jsonb_array_elements(validity->'valid') LOOP
        IF roadwork_period_active(period, instant) THEN
            matches := TRUE;
            EXIT;
        END IF;
    END LOOP;
    IF NOT matches THEN
        RETURN FALSE;
    END IF;
    FOR period IN SELECT value FROM jsonb_array_elements(validity->'exceptions') LOOP
        IF roadwork_period_active(period, instant) THEN
            RETURN FALSE;
        END IF;
    END LOOP;
    RETURN TRUE;
END;
$$;

CREATE OR REPLACE VIEW v_roadworks_current AS
SELECT f.id, f.situation_id, f.record_id,
       f.properties->>'road' AS road,
       f.properties->>'road_name' AS road_name,
       f.properties->>'axis' AS axis,
       f.properties->>'carriageway_status' AS carriageway_status,
       f.properties->>'record_type' AS record_type,
       f.properties->>'start_time' AS start_time,
       f.properties->>'end_time' AS end_time,
       s.source_published_at,
       s.imported_at,
       (now() - s.source_published_at > INTERVAL '24 hours') AS source_stale,
       f.geom,
       r.details->>'public_name' AS public_name,
       r.details->>'public_name_language' AS public_name_language,
       r.details->>'public_type' AS public_type,
       r.details->>'public_type_language' AS public_type_language,
       (r.details->>'restricted_lanes')::integer AS restricted_lanes,
       (r.details->>'original_lanes')::integer AS original_lanes,
       (r.details->>'main_speed_limit')::double precision AS main_speed_limit,
       COALESCE(jsonb_array_length(r.validity->'valid') > 0 OR
                jsonb_array_length(r.validity->'exceptions') > 0, FALSE) AS intermittent
FROM roadwork_features f
JOIN roadwork_records r USING (snapshot_id, situation_id, record_id)
JOIN roadwork_snapshots s ON s.id = f.snapshot_id
WHERE s.id = (SELECT id FROM roadwork_snapshots ORDER BY imported_at DESC, id DESC LIMIT 1)
  AND roadwork_is_active(r.validity, now());
