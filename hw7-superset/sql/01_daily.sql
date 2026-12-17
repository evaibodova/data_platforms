SELECT pickup_day, count(*) AS trip_count
FROM team03.team03_taxi
GROUP BY pickup_day
ORDER BY pickup_day;
