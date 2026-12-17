#!/bin/bash
set -eo pipefail

PROJECT_DIR=$(cd "$(dirname "$0")/.." && pwd)
source /usr/cloudberry-db/cloudberry-env.sh

echo "Source bytes: $(wc -c < /srv/gpfdist/taxi_small.csv)"

psql -X -w -h team-05-nn -U team03 -d idp \
    -v ON_ERROR_STOP=1 -P pager=off \
    -f "$PROJECT_DIR/sql/03_check.sql" \
    -f "$PROJECT_DIR/sql/01_daily.sql" \
    -f "$PROJECT_DIR/sql/02_vendors.sql"
