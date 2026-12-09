BEGIN;

SELECT current_user, current_database();

SELECT current_user = 'team03'
    AND current_database() = 'idp'
    AND EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'team03') AS connection_ok
\gset

\if :connection_ok
\else
    DO $$ BEGIN RAISE EXCEPTION 'Wrong user, database or missing team03 schema'; END $$;
\endif

DROP EXTERNAL TABLE IF EXISTS team03.team03_ext;
DROP TABLE IF EXISTS team03.team03_taxi;

CREATE EXTERNAL TABLE team03.team03_ext (
    pickup_day DATE,
    pickup_zone_id INTEGER,
    passenger_count NUMERIC,
    trip_distance NUMERIC,
    amount_cents BIGINT,
    vendor_id INTEGER,
    pickup_at TIMESTAMP,
    dropoff_at TIMESTAMP
)
LOCATION (:'source_url')
FORMAT 'CSV' (HEADER);

SELECT count(*) AS external_rows FROM team03.team03_ext
\gset
\echo External rows: :external_rows

SELECT :external_rows = :source_rows AND :source_rows > 0 AS external_ok
\gset
\if :external_ok
\else
    DO $$ BEGIN RAISE EXCEPTION 'External table row count differs from the CSV'; END $$;
\endif

CREATE TABLE team03.team03_taxi (
    LIKE team03.team03_ext
)
DISTRIBUTED BY (pickup_at);

INSERT INTO team03.team03_taxi
SELECT * FROM team03.team03_ext;

SELECT count(*) AS internal_rows FROM team03.team03_taxi
\gset
\echo Internal rows: :internal_rows

SELECT :internal_rows = :source_rows AS internal_ok
\gset
\if :internal_ok
\else
    DO $$ BEGIN RAISE EXCEPTION 'Internal table row count differs from the CSV'; END $$;
\endif

\echo Segment distribution
SELECT gp_segment_id, count(*) AS row_count
FROM team03.team03_taxi
GROUP BY gp_segment_id
ORDER BY gp_segment_id;

WITH segments AS (
    SELECT gp_segment_id, count(*) AS row_count
    FROM team03.team03_taxi
    GROUP BY gp_segment_id
)
SELECT count(*) = 2 AND min(gp_segment_id) = 0 AND max(gp_segment_id) = 1
    AND max(row_count) <= 2 * min(row_count) AS distribution_ok,
    round(max(row_count)::numeric / min(row_count), 3) AS skew
FROM segments
\gset
\echo Segment skew: :skew

\if :distribution_ok
\else
    DO $$ BEGIN RAISE EXCEPTION 'Expected segments 0 and 1 with skew no greater than 2'; END $$;
\endif

ANALYZE team03.team03_taxi;
COMMIT;
