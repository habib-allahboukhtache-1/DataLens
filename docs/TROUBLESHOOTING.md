# Troubleshooting

Format per issue: **symptoms → likely cause → diagnostic → fix → verify**.
Applies to the zero-cost deployment in
[DEPLOYMENT_FROM_ZERO.md](DEPLOYMENT_FROM_ZERO.md).

---

## Oracle VM unavailable ("Out of host capacity")

- **Symptoms:** creating the A1.Flex instance fails with `Out of host capacity`.
- **Likely cause:** no free Ampere capacity in your home region/availability domain.
- **Diagnostic:** none technical; it is provider capacity.
- **Fix:** retry later, try the other availability domain, reduce to 1 OCPU/6 GB
  (still Always Free) or choose a less busy home region (only possible with a
  new account). Oracle's own guidance is to retry - do **not** upgrade to Pay
  As You Go just for capacity.
- **Verify:** the instance list shows the VM in `Running`.

## ARM64 Docker build failure

- **Symptoms:** `docker buildx build --platform linux/arm64` fails during pip/npm.
- **Likely cause:** a dependency without an aarch64 wheel, or a network hiccup
  under emulation.
- **Diagnostic:** scroll to the first `ERROR`; it names the package.
- **Fix:** this repo's dependency set was verified to resolve on aarch64. If a
  future version introduces an x86-only dependency, pin the previous version or
  install it conditionally. Retry the build once (transient downloads fail often).
- **Verify:** `powershell -File scripts/verify-arm64.ps1` completes.

## Python wheel unavailable / build tries to compile from source

- **Symptoms:** pip starts "Building wheel for xgboost" (takes forever under QEMU).
- **Likely cause:** the pinned version has no wheel for your Python/arch combo.
- **Diagnostic:** `pip install --dry-run --no-input <pkg>` in the target platform container.
- **Fix:** use the version range already declared in `pyproject.toml` (do not pin
  an old version); if no wheel exists at all, make the feature optional rather
  than requiring compilation on the server.
- **Verify:** `--dry-run` prints "Would install …" with no source build.

## Out-of-memory errors

- **Symptoms:** containers restart, `OOMKilled` in `docker inspect`, ML training dies.
- **Likely cause:** too many concurrent heavy jobs on 12 GB.
- **Diagnostic:** `free -h`, `docker stats --no-stream`, `docker inspect <c> --format '{{.State.OOMKilled}}'`.
- **Fix:** set `ML_N_JOBS=2` in `.env`, avoid training many large models at once,
  stop other containers, add swap (`sudo fallocate -l 4G /swapfile` …).
- **Verify:** the experiment finishes and `OOMKilled` stays false.

## Disk full

- **Symptoms:** builds fail with "no space left on device", SQLite write errors.
- **Likely cause:** old Docker images/build cache, backups, datasets.
- **Diagnostic:** `df -h`, `docker system df`.
- **Fix:** `docker image prune -f`, `docker builder prune -f`,
  delete old backups under `/opt/dataworkbench/backups` (after copying them
  off-server). Do not delete `/data`.
- **Verify:** `df -h /` shows free space and the app is healthy.

## Docker daemon failure

- **Symptoms:** `Cannot connect to the Docker daemon`.
- **Fix:** `sudo systemctl start docker; sudo systemctl status docker`. After a
  reboot, containers with `restart: unless-stopped` start automatically.
- **Verify:** `docker ps` works.

## Docker Compose errors

- **Symptoms:** "service backend depends on frontend which is unhealthy".
- **Diagnostic:** `docker compose -f docker-compose.prod.yml ps -a` and
  `logs <service>`.
- **Fix:** fix the unhealthy service first (usually a bad env var or missing .env).
  `docker compose -f docker-compose.prod.yml config` validates the YAML.
- **Verify:** both services show `(healthy)`.

## Frontend cannot reach backend

- **Symptoms:** API calls fail with "Could not reach the backend API".
- **Diagnostic:** `docker compose exec frontend wget -q -O - http://backend:8000/api/v1/health`
  and the Caddy route (`handle /api/* → backend:8000`).
- **Fix:** ensure both containers are on the same compose network and the
  backend is healthy; rebuild the frontend if `BACKEND_INTERNAL_URL` changed
  (it is baked at build time).
- **Verify:** `https://your-domain/api/v1/health` returns `status: ok`.

## Health check fails

- **Symptoms:** `curl /api/v1/health` returns 503 or the container is unhealthy.
- **Diagnostic:** the JSON `checks` object says which component failed
  (`database`, `storage`).
- **Fix:** database: volume/permission problem; storage: `/data` not writable by
  uid 10001. `docker compose exec backend ls -la /data`.
- **Verify:** 200 with `"status":"ok"`.

## Database permission errors

- **Symptoms:** `attempt to write a readonly database` / `database is locked`.
- **Likely cause:** the volume was created by another user, or a second backend instance is running.
- **Fix:** stop the stack, `docker compose run --rm --user root backend chown -R 10001:10001 /data`,
  start again. Never run two backend containers on the same SQLite file.
- **Verify:** the health check and a dataset upload work.

## Authentication problems

- **Symptoms:** login loops back to the sign-in screen.
- **Likely cause:** cookies are cross-site (frontend and API on different hostnames without the proxy), or `AUTH_COOKIE_SECURE=true` over plain HTTP.
- **Fix:** access the app through the single Caddy/Next origin; for HTTP testing set `AUTH_COOKIE_SECURE=false`.
- **Verify:** after login, `/api/v1/datasets` returns 200 from the browser dev tools.
- **Forgotten password:** stop the app, delete the rows
  `DELETE FROM auth_users; DELETE FROM auth_sessions;` in `/data/workbench.db`
  and reload to recreate the owner.

## HTTPS certificate errors

- **Symptoms:** browser warning, Caddy logs `challenge failed`.
- **Diagnostic:** `docker compose logs caddy`, `curl -v http://your-domain`,
  `nslookup your-domain 8.8.8.8`.
- **Fix:** ensure DNS → VM IP, ports 80+443 open in ufw **and** OCI security list,
  domain spelled exactly. Wait for rate limits after repeated failures.
- **Verify:** `curl -fsS https://your-domain/api/v1/health`.

## DNS not resolving

- **Diagnostic:** `nslookup sub.duckdns.org 8.8.8.8`.
- **Fix:** update the IP in DuckDNS, wait 5 minutes, flush your local DNS
  (`ipconfig /flushdns`).

## Gemini invalid API key

- **Diagnostic:** Settings → Test connection shows `provider_auth`.
- **Fix:** a new auth key can take ~1 minute; confirm the key is restricted to
  the Gemini API only and copied completely. Rotate (create a new key, save it
  in Settings, then delete the old one in AI Studio).

## Gemini quota exhausted

- **Symptoms:** `provider_rate_limit` / HTTP 429 `RESOURCE_EXHAUSTED`.
- **Fix:** wait (daily quota resets at midnight Pacific), use a lighter model,
  shorten conversations. **Do not enable billing.**

## Gemini tool calling fails

- **Symptoms:** the assistant answers without tool activity, or the tool JSON is malformed.
- **Diagnostic:** read the answer; check backend logs for `malformed tool call` repair.
- **Fix:** use a capable model id, keep the question specific ("use
  get_dataset_info"), retry. The protocol is text-based JSON, so very small
  models can fail.

## Upload fails

- **Diagnostic:** the error body (`{detail, code}`), `backend` logs.
- **Fix:** only `.csv`, ≤ 50 MiB (`MAX_UPLOAD_BYTES`), valid UTF-8-ish CSV; 401
  means you are signed out; 413 means the file is too large.

## ML model training crashes

- **Diagnostic:** the experiment's model error column, backend logs.
- **Fix:** reduce models/rows, `ML_N_JOBS=2`, check available memory; a failed
  model never stops the others (retry from the experiment page).

## Container restart loses data

- **Symptoms:** after `docker compose down` (with `-v`) everything is gone.
- **Cause:** `down -v` deletes the volume.
- **Fix:** use `docker compose down` (no `-v`); restore from the last backup
  (DEPLOYMENT_FROM_ZERO.md STAGE 10).

## Backup restore fails

- **Symptoms:** `Checksum mismatch` / `already exists`.
- **Fix:** use an uncorrupted archive (they are SHA-256 verified), and pass
  `--force` only when you intend to overwrite the database. The application
  must be stopped while restoring.
