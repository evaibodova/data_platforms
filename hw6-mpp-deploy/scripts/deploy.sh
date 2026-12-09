#!/bin/bash
set -eo pipefail

PROJECT_DIR=$(cd "$(dirname "$0")/.." && pwd)
source /usr/cloudberry-db/cloudberry-env.sh
set -u

TEAM="team03"
DB_HOST="team-05-nn"
GPFDIST_HOST="${GPFDIST_HOST:-team-05-en}"
SOURCE="/srv/gpfdist/taxi_small.csv"
CSV="/srv/gpfdist/$TEAM/${TEAM}_taxi.csv"

if [ "$(id -un)" != "$TEAM" ]
then
    echo "FAIL: run the script as $TEAM" >&2
    exit 1
fi

for file in "$SOURCE" "$PROJECT_DIR/sql/01_load.sql" "$PROJECT_DIR/sql/02_analytics.sql"
do
    if [ ! -r "$file" ]
    then
        echo "FAIL: missing file: $file" >&2
        exit 1
    fi
done

HEADER="pickup_day,pickup_zone_id,passenger_count,trip_distance,amount_cents,vendor_id,pickup_at,dropoff_at"
if [ "$(head -n 1 "$SOURCE" | tr -d '\r')" != "$HEADER" ]
then
    echo "FAIL: unexpected CSV header" >&2
    exit 1
fi

mkdir -p "/srv/gpfdist/$TEAM" "$PROJECT_DIR/logs"
cp "$SOURCE" "$CSV"
trap 'rm -f -- "$CSV"' EXIT

SOURCE_ROWS=$(awk 'END { print NR - 1 }' "$CSV")
SOURCE_BYTES=$(wc -c < "$CSV")

{
    echo "Source rows: $SOURCE_ROWS"
    echo "Source bytes: $SOURCE_BYTES"

    psql -X -w -h "$DB_HOST" -U "$TEAM" -d idp \
        -v ON_ERROR_STOP=1 \
        -v source_rows="$SOURCE_ROWS" \
        -v source_url="gpfdist://$GPFDIST_HOST:8081/$TEAM/${TEAM}_taxi.csv" \
        -P pager=off \
        -f "$PROJECT_DIR/sql/01_load.sql" \
        -f "$PROJECT_DIR/sql/02_analytics.sql"

    rm -- "$CSV"
    echo "OK: temporary CSV is removed"
    echo "OK: MPP data loading and checks completed successfully"
} 2>&1 | tee "$PROJECT_DIR/logs/result.log"
