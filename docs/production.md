> For isolated accounts, Redis jobs and scheduled PostgreSQL backups see the [team deployment runbook](docs/workspaces.md).

# Running a private Scoutboard workspace

The default Compose setup uses production mode. It supports a single owner, one worker and one replica. Do not expose the development server to the internet. All data in a database belongs to one workspace. Production skips demo seeding, disables the development account API and requires sign-in for the desk and workspace. The health check remains public.

## Before starting

Use a fresh persistent volume. The new Compose volume mounts at /data. Old /app volumes are left untouched and are not automatically migrated. For existing installations, back up the original database, verify a restore in isolation and review any demo content before moving real data. Never mount old application code over the new image.

Set PUBLIC_ORIGIN to the exact external HTTPS origin without a trailing slash. Set OWNER_PASSWORD_HASH using a secret manager. Generate the hash locally with bcrypt installed. Use a unique password of 20–72 UTF-8 bytes.

```sh
python -c 'import bcrypt,getpass; p=getpass.getpass().encode(); assert 20<=len(p)<=72; print(bcrypt.hashpw(p,bcrypt.gensalt(12)).decode())'
```

Pass the literal hash through the environment. If using a Compose .env file, single-quote the value to preserve dollar signs. Keep credentials out of Git. When running outside Docker set APP_ENV=production, DEBUG=false and DATABASE_URL to a durable database. Use a dedicated origin and a private browser profile. Production snapshots are stored in the workspace database. Legacy browser-only snapshots are not imported.

## Release checks

Run docker compose up --build -d behind an HTTPS reverse proxy on the same machine. Preserve Host and Origin. Restrict the upstream port to loopback. Enforce TLS, request limits of 11 MiB, sign-in and traffic limits, and public-internet-only connector egress at the infrastructure layer. Do not store real data on an ephemeral filesystem. The sample Render plan does not provide durable storage by itself.

Check /api/health, unauthenticated access denial, sign-in, one scan, export, logout, and data persistence across a restart. Confirm backup restoration and monitor latency, memory, error rates and rejected scans. Sessions expire after eight hours or a process restart. To revoke all sessions rotate the password hash and restart. Identical overlapping scans share one computation. Different simultaneous scans may return HTTP 429. This is not a multi-tenant service.

The CI workflow runs browser tests, production access checks and a container smoke test. These do not verify a public domain, proxy, backups or provider configuration.
