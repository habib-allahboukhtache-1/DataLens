# Security

DataLens runs as a single backend instance with **multiple accounts**: one
admin (created first) and members registered afterwards. Every account only
sees its own datasets, cleaning pipelines, ML experiments, conversations and
assistant settings; there are no shared workspaces or permission grants
between users. This is a single-instance, small-team model - not a hardened
multi-tenant SaaS - and is documented here rather than implied.

## Authentication

- **Owner account**: created on first visit (`POST /api/v1/auth/setup`) and only
  while no account exists (atomic insert - a second setup returns 409). There is
  no default account or shared default password.
- **Password hashing**: Argon2id via `argon2-cffi` with library defaults
  (memory-hard, salted). Plaintext passwords are never stored or logged.
- **Password policy**: at least 10 characters, not equal to the username, not
  trivially repetitive.
- **Sessions**: random 256-bit cookie tokens. SQLite stores only their SHA-256
  hash, so a database leak does not expose usable sessions. Sliding expiry
  (`AUTH_SESSION_TTL_HOURS`, default 168 h) with the expiry refreshed on use.
- **Cookies**: `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` unless
  `DEBUG=true` (override: `AUTH_COOKIE_SECURE`). JavaScript cannot read them.
- **CSRF**: `SameSite=Lax` plus a backend `Origin` check for state-changing
  requests that carry a session (mismatched origins get 403
  `csrf_origin_mismatch`). All APIs are JSON, which browsers cannot POST
  cross-origin without a CORS preflight.
- **Login rate limiting**: 5 failed attempts per client+username per 15 minutes
  (`AUTH_MAX_LOGIN_ATTEMPTS`, `AUTH_LOGIN_WINDOW_SECONDS`), returning 429 with a
  retry hint. The limiter is in-process: it resets on restart and is not shared
  between instances.
- **Logout / password change**: logout deletes the server-side session; a
  password change hashes the new password and invalidates every session except
  the freshly issued one.
- **Protected surface**: every `/api/v1/*` route except `/health` and the
  `/auth/*` endpoints requires a valid session when `AUTH_REQUIRED=true`
  (default). Dataset, experiment, artifact and conversation endpoints all sit
  behind it.

### Development mode

`AUTH_REQUIRED=false` disables the guard - intended **only** for local
development and automated tests (the test suite sets it explicitly). It is an
explicit opt-out: the default is secure, so production cannot accidentally
start unauthenticated. `GET /api/v1/auth/status` reports which mode is active.

### Known authentication limitations

- No MFA, no e-mail verification, no self-service password reset (delete
  `auth_users`/`auth_sessions` rows to recover a lost account on a local
  install), no persistent account lockout beyond the in-memory limiter.
- No sharing or per-resource permissions: an account either owns a resource or
  cannot see it. The admin has no override over members' data.
- Open registration is the default; set `ALLOW_REGISTRATION=false` on a private
  deployment.

## Secrets

- The assistant provider API key is **never** stored in SQLite, returned by the
  API or logged. Resolution order: `ASSISTANT_API_KEY` environment variable,
  then the git-ignored secrets file (`ASSISTANT_SECRETS_PATH`, default
  `backend/data/assistant_secrets.json`) written atomically with best-effort
  `0600` permissions.
- On Windows, POSIX permission bits are advisory: file protection relies on the
  user-profile ACLs. On Linux/Docker the `0600` mode applies.
- API responses only ever expose `api_key_configured` / `api_key_source`.
- `.env` files, databases, datasets, artifacts and secret files are all
  git-ignored (`.gitignore`); no secrets are committed.

## File uploads and dataset storage

- Uploads are restricted to `.csv`, streamed to disk and rejected while
  streaming once `MAX_UPLOAD_BYTES` (default 50 MiB) is exceeded, so a huge body
  is never fully buffered.
- The client filename is never used as a path: files are stored as
  `<uuid4>.csv` and every resolved path is verified to stay inside the datasets
  directory (path-traversal safe). The display name is sanitized separately.
- Empty or unparsable files are rejected and the partial file is deleted.
- Cleaning writes its generated CSV to a temporary file (fsync + atomic
  rename) before registering it; failures remove leftovers.
- API responses never contain server filesystem paths beyond dataset/artifact
  identifiers.
- The Parquet read cache lives under its own directory, is keyed by validated
  stems and validated with size+mtime fingerprints.

## API security

- All request bodies are Pydantic-validated; errors use FastAPI's 422 issue
  list or the app shape `{"detail", "code"}`.
- Unhandled exceptions return a generic 500 (`internal_error`) - tracebacks are
  logged server-side, never sent to clients.
- Request correlation ids (`X-Request-ID`) are generated/accepted and echoed.
- JSON bodies above `MAX_JSON_BODY_BYTES` (2 MiB) are rejected with 413 before
  being read; uploads have their own cap.
- `TRUSTED_HOSTS` configures the Host allow-list (`*` in development).
- CORS is an explicit origin allow-list with credentials enabled; the default
  origins are localhost development values and must be configured in
  production.
- No API-wide rate limiting beyond login attempts exists (documented gap).

## AI security

- **LLM output is untrusted.** Tool calls are parsed defensively and then
  validated against each tool's Pydantic schema, regardless of what the model
  claims.
- **Dataset boundaries are backend-enforced**: a conversation bound to a
  dataset can only read that dataset; experiments are restricted to their
  dataset. The model cannot grant itself permissions.
- **No dangerous tools exist**: there is no SQL, Python, shell or filesystem
  tool, and every tool is read-only (cleaning can be validated/previewed, never
  applied). Applying a cleaning pipeline or training a model remains an
  explicit user action in the UI.
- **Prompt-injection resistance**: dataset cells are only exposed through
  bounded previews and tool results, which are re-framed as untrusted data on
  every prompt replay; the system prompt forbids following instructions found
  in data. Model-proposed operations are only ever rendered for review.
- **Provider URLs** are validated (`http`/`https` only, no embedded
  credentials, metadata/link-local/multicast/reserved addresses always
  blocked). Loopback/private addresses are allowed by default because Ollama is
  local; set `ASSISTANT_ALLOW_PRIVATE_PROVIDER_URLS=false` in deployments that
  must not reach internal networks. DNS names resolving to private addresses
  are not detected (no resolution-time check) - a documented limitation.
- Provider calls have timeouts and responses are size-limited by the provider
  and orchestrator caps; conversation history is bounded.
- **Model artifacts**: joblib files are only ever loaded from app-generated
  UUID paths under the artifact store, never from user-supplied bytes. Treat
  the artifact directory as trusted application state.

## Database

SQLite (default) or PostgreSQL through `DATABASE_URL` (see
[deployment.md](deployment.md)). The PostgreSQL adapter in
`app/core/database.py` keeps SQLite-compatible semantics; connection strings
are read from the environment only and never returned by the API.

## Deployment assumptions

- One backend instance. With SQLite this requires a persistent volume;
  PostgreSQL removes the database from the container disk but sessions, rate
  limits and caches still assume a single instance, so horizontal scaling is
  not supported.
- TLS terminates at a reverse proxy (or platform); set `AUTH_COOKIE_SECURE=true`
  in production.
- The application is meant for a trusted operator network. There is no
  per-request audit log.
