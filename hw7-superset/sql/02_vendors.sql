SELECT vendor_id, count(*) AS trip_count
FROM team03.team03_taxi
GROUP BY vendor_id
ORDER BY trip_count DESC, vendor_id;
