#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv app_password SCOUT_PASSWORD
CREATE ROLE scout LOGIN PASSWORD :'app_password' NOSUPERUSER NOCREATEDB NOCREATEROLE;
ALTER DATABASE scoutboard OWNER TO scout;
GRANT USAGE, CREATE ON SCHEMA public TO scout;
SQL
