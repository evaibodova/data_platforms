BEGIN;

\echo Trips and revenue by vendor
SELECT vendor_id,
       count(*) AS trip_count,
       round(sum(amount_cents)::numeric / 100, 2) AS revenue,
       round(avg(trip_distance), 3) AS avg_distance
FROM team03.team03_taxi
GROUP BY vendor_id
ORDER BY vendor_id;

\echo Top 10 pickup zones by trip count
SELECT coalesce(z.borough, 'Unknown') AS borough,
       coalesce(z.zone, 'Unknown') AS zone,
       count(*) AS trip_count,
       round(sum(t.amount_cents)::numeric / 100, 2) AS revenue
FROM team03.team03_taxi t
LEFT JOIN public.taxi_zones z ON t.pickup_zone_id = z.location_id
GROUP BY coalesce(z.borough, 'Unknown'), coalesce(z.zone, 'Unknown')
ORDER BY trip_count DESC, borough, zone
LIMIT 10;

DROP TABLE IF EXISTS team03.team03_daily;

CREATE TABLE team03.team03_daily AS
SELECT pickup_day,
       count(*) AS trip_count,
       round(sum(amount_cents)::numeric / 100, 2) AS revenue,
       round(avg(trip_distance), 3) AS avg_distance
FROM team03.team03_taxi
GROUP BY pickup_day
DISTRIBUTED BY (pickup_day);

ANALYZE team03.team03_daily;

\echo Daily summary
SELECT * FROM team03.team03_daily ORDER BY pickup_day;

SELECT sum(trip_count) = :source_rows
    AND sum(revenue) = (SELECT sum(amount_cents)::numeric / 100 FROM team03.team03_taxi)
    AS daily_ok
FROM team03.team03_daily
\gset
\if :daily_ok
\else
    DO $$ BEGIN RAISE EXCEPTION 'Daily summary differs from the source table'; END $$;
\endif

\echo Table sizes across primary segments
SELECT sotaidtablename AS table_name,
       sotaidtablesize + sotaididxsize AS size_bytes,
       pg_size_pretty(sotaidtablesize + sotaididxsize) AS size
FROM gp_toolkit.gp_size_of_table_and_indexes_disk
WHERE sotaidschemaname = 'team03'
  AND sotaidtablename IN ('team03_taxi', 'team03_daily')
ORDER BY table_name;

SELECT sum(sotaidtablesize + sotaididxsize) AS database_bytes,
       count(*) = 2 AND sum(sotaidtablesize + sotaididxsize) <= 1073741824 AS size_ok
FROM gp_toolkit.gp_size_of_table_and_indexes_disk
WHERE sotaidschemaname = 'team03'
  AND sotaidtablename IN ('team03_taxi', 'team03_daily')
\gset
\echo Database bytes: :database_bytes

\if :size_ok
\else
    DO $$ BEGIN RAISE EXCEPTION 'Missing table size or data exceeds 1 GiB'; END $$;
\endif

DROP EXTERNAL TABLE team03.team03_ext;

SELECT to_regclass('team03.team03_ext') IS NULL AS external_removed;
COMMIT;
