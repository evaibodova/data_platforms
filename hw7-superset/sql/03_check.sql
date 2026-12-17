SELECT current_user, current_database();

SELECT count(*) AS source_table_rows
FROM team03.team03_taxi;

SELECT gp_segment_id, count(*) AS row_count
FROM team03.team03_taxi
GROUP BY gp_segment_id
ORDER BY gp_segment_id;

SELECT count(*) AS daily_rows,
       sum(trip_count) AS total_trips,
       sum(revenue) AS total_revenue
FROM team03.team03_daily;

SELECT sotaidtablename AS table_name,
       sotaidtablesize + sotaididxsize AS size_bytes
FROM gp_toolkit.gp_size_of_table_and_indexes_disk
WHERE sotaidschemaname = 'team03'
  AND sotaidtablename IN ('team03_taxi', 'team03_daily')
ORDER BY table_name;
