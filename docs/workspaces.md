# Scoutboard private team deployment

This is a provisioned-account deployment. Run one API process and a separate worker. The original owner uses the public PostgreSQL schema. Each additional login gets its own ws_ schema. A signed-in account selects the SQLAlchemy session, scan grouping key, saved briefs and allowed jobs. Browser-supplied account names cannot switch database sessions. The web server uses a single application role across schemas, so keep the app, database and worker within a trusted network. Separate database roles and independent review are still needed before offering this as a public multi-tenant service.

## Configure

Use a new database for this deployment. Keep your old deployment available for rollback. Never reuse a former account name for a different person. Disabling an account does not erase its schema. Generate a separate bcrypt hash per person with the command in production.md. Configure these environment variables through your secret manager.

- PUBLIC_ORIGIN is the exact external HTTPS origin without a trailing slash.
- OWNER_PASSWORD_HASH identifies the owner. WORKSPACE_ACCOUNTS is a JSON object of account names to bcrypt hashes, for example {"researcher":"REPLACE_WITH_REAL_BCRYPT_HASH"}. Names use 2–31 lower-case letters, numbers or underscores starting with a letter. Use literal strings for bcrypt values in Compose.
- PG_ADMIN_PASSWORD, SCOUT_PASSWORD and QUEUE_PASSWORD must be distinct random alphanumeric secrets, each at least 32 characters. Provision a fresh database volume. PostgreSQL bootstrap credentials apply only to empty volumes.
- Serve loopback port 8000 behind HTTPS. Preserve the Host and Origin headers. Follow the TLS, egress, traffic and storage requirements in production.md. Do not publish PostgreSQL or Redis ports.

Start PostgreSQL and Redis with `docker compose -f compose.team.yml up -d --wait postgres redis`. If migrating, complete the import below **before** starting web. Then run `docker compose -f compose.team.yml up -d --build --wait`. Rotate account settings by recreating the web and worker containers. Cookie sessions expire on restart. No self-registration is supported. Use a separate browser profile per person.

## SQLite migration

Stop writers and make a consistent SQLite backup using the SQLite backup API. Copy the backup to a private path readable by container UID 10001. Build the web image. From the repository root, run the following with an empty PostgreSQL target.

```sh
docker compose -f compose.team.yml build web
docker compose -f compose.team.yml run --rm --no-deps -v /absolute/private/owner.db:/import.db:ro web python -m operations.migrate /import.db
```

This imports the entire legacy workspace into the owner schema, checks column names and row counts, and resets sequences. It never splits historical data between new accounts. The original SQLite file remains unchanged. Review the imported records, counts and permissions before switching traffic. If the migration fails, review its error and retain the original service. Do not overwrite a populated target.

## Operations and recovery

The authenticated owner can read /api/operations for in-process status counts, rolling p95 timing, recent server errors with request IDs and queue depth. These counters reset after a restart. Ship logs to an approved destination and configure alerts for worker outages, queue growth, server errors, disk usage and overdue backups. No external notification service is enabled.

The backup container runs on startup and every 86400 seconds thereafter. It validates the archive directory listing and publishes each dump atomically on the archives volume. This is a local copy. Establish encrypted off-host replication, retention, disk limits and restore drills. The database archive does not contain roles, environment secrets, Redis jobs or browser-only legacy notes. Back up configuration separately. Run the restore command on a separate PostgreSQL host with matching roles, a current client, a trusted archive and permission to create a database.

```sh
RESTORE_DATABASE=scout_restore_drill sh operations/restore.sh /private/scoutboard.dump
```

Supply PGHOST, PGPORT, PGUSER and PGPASSWORD through the recovery environment. Restore only creates a new database. Compare application tables, representative records, tenant access and next inserts. Keep traffic on the original database until approval. The CI test uses disposable data, verifies each modeled row in both schemas and checks that a repeat migration is refused.

## Search

Select the local search provider. Both the local search and the research assistant use the latest 500 titles and descriptions. Default scoring blends TF-IDF, latent semantic analysis for sufficiently large corpora, prefix evidence and title reranking. This can miss older documents and queries with no lexical overlap. For the optional neural stage, install backend/requirements-semantic.txt with CPU PyTorch, mount a trusted single-score CrossEncoder model and set RERANKER_PATH to its local directory. No model is downloaded at runtime. Validate that particular model before deploying. The default Docker build uses the CPU path.

## Release checks

In staging verify sign-in, per-account exports, saved briefs, search, worker completion, denied cross-account access, error monitoring, backup freshness and a point-in-time restore drill from a selected dump. Check /api/health over the public hostname. The automated ephemeral tests cannot establish availability, DNS, TLS or backup retention on a real hosting account.
