# Deploy DataLens on Render (zero cost, no card) — public demo

Render's Hobby workspace has free web services ($0/month, 512 MB RAM). This gives
you a **public HTTPS deployment without a card and without keeping your PC on**.
It is a *demo* tier, not durable storage:

| Reality | Consequence |
|---|---|
| Free services **sleep after inactivity** | First visit after idle waits ~30–60 s |
| Free services have an **ephemeral disk** | The SQLite database resets on every restart/redeploy: datasets, experiments, conversations **and the owner account** |
| **512 MB RAM** | Small ML experiments may work; larger ones may be killed |
| Monthly free instance-hour allowances may exist | Check your Render billing page for current limits |

> **Multiple accounts are supported** (admin + members, each isolated), but on
> the ephemeral disk they reset with the database. To make accounts and data
> survive restarts for free, attach a managed Postgres (Render's free Postgres
> or your Supabase project) and set `DATABASE_URL` on the backend - see
> section 12.

Because the owner account resets with the database, re-create it after a restart
(run the setup page) and never put real/private data on the demo.

The verified facts used here come from <https://render.com/pricing> (Hobby
workspace $0 + compute; free compute plan 512 MB RAM; Docker builds supported).

---

## 1. Prerequisites

- GitHub account (no card) with this repository pushed.
- Render account: <https://dashboard.render.com/register> → sign up with GitHub
  (no card required on the Hobby plan; you already used Render before).
- The backend and frontend in the same repository (they are).

## 2. Create the services with the Blueprint

1. Open <https://dashboard.render.com>.
2. Click **New** (top right) → **Blueprint**.
3. Connect your GitHub account if asked, then select
   `habib-allahboukhtache-1/DataLens`.
4. Branch: `main`. Render reads `render.yaml` from the repository and shows two
   services: `datalens-backend` (Docker) and `datalens-frontend`
   (Node).
5. Render asks for the variables marked `sync: false` in `render.yaml`:
   - `CORS_ORIGINS` → put a temporary value `http://localhost:3000` (fixed in step 4).
   - `BACKEND_INTERNAL_URL` → put a temporary value `http://backend:8000` (fixed in step 4).
   - `ASSISTANT_API_KEY` → leave empty (you configure Gemini in the app UI).
6. Click **Apply** / **Create services**.
7. Wait for both builds (backend Docker build ~10 min first time, frontend npm
   build ~5 min). Status must become **Live**.

If the Blueprint is not offered in your dashboard, create the two services
manually:

- **Backend**: New → **Web Service** → repo → Language **Docker** →
  Root Directory `backend` → Dockerfile Path `./Dockerfile` → Instance Type
  **Free** → Health Check Path `/api/v1/health` → add the env vars from the
  table below → **Create Web Service**.
- **Frontend**: New → **Web Service** → repo → Language **Node** →
  Root Directory `frontend` → Build Command `npm ci && npm run build` →
  Start Command `npm run start -- -p $PORT` → Instance Type **Free** → add
  `BACKEND_INTERNAL_URL` (step 4) and `NEXT_PUBLIC_API_BASE_URL=` →
  **Create Web Service**.

## 3. Note your two URLs

After creation, each service has a dashboard URL like:

- `https://datalens-backend.onrender.com`
- `https://datalens-frontend.onrender.com`

(The names come from `render.yaml`; if a name is taken Render appends a suffix
— use the exact URLs shown in your dashboard.)

## 4. Set the real values (this step is critical)

1. Open the **backend** service → **Environment** → edit:
   - `CORS_ORIGINS` = `https://<your-frontend-url>` (exact origin, no trailing slash).
   - `TRUSTED_HOSTS` = `*` (already set; keep for the demo).
   - Save → the backend redeploys.
2. Open the **frontend** service → **Environment** → edit:
   - `BACKEND_INTERNAL_URL` = `https://<your-backend-url>` (note: **https**, no trailing slash).
   - `NEXT_PUBLIC_API_BASE_URL` = empty string.
   - Save → the frontend rebuilds (this value is baked at build time).

Why: the browser only talks to the frontend origin; Next.js proxies `/api/*`
to the backend. That keeps the session cookie same-origin.

## 5. First visit and owner account

1. Open `https://<your-frontend-url>` (wait for the cold start if sleeping).
2. You should see **"Create the owner account"**.
3. Choose a username and a password ≥ 10 characters → **Create owner account**.
4. **Remember:** after the demo sleeps/restarts the database resets and you do
   this again on the next visit. Don't reuse an important password; the demo
   account protects nothing durable.

## 6. Configure Gemini (optional, free tier, no card)

1. <https://aistudio.google.com/apikey> → **Create API key** → copy.
2. In DataLens: **Settings → AI Assistant provider** → Provider
   **Google Gemini** → paste the model id available to you (from AI Studio) →
   paste the key → **Test connection** → **Save provider settings**.
3. Open **AI Assistant** and ask a question.

Do not enable billing; the free tier simply stops at its quota
(<https://aistudio.google.com/rate-limit>).

## 7. Environment variables (complete list)

| Service | Variable | Value |
|---|---|---|
| backend | `AUTH_REQUIRED` | `true` |
| backend | `AUTH_COOKIE_SECURE` | `true` (HTTPS on Render) |
| backend | `CORS_ORIGINS` | `https://<frontend-url>` |
| backend | `TRUSTED_HOSTS` | `*` (or `<backend-host>,localhost`) |
| backend | `COMPUTE_BACKEND` | `auto` |
| backend | `COMPUTE_FALLBACK_TO_CPU` | `true` |
| backend | `ASSISTANT_ALLOW_PRIVATE_PROVIDER_URLS` | `false` |
| backend | `ASSISTANT_TIMEOUT_SECONDS` | `60` |
| backend | `ASSISTANT_API_KEY` | optional (or configure in the UI) |
| frontend | `BACKEND_INTERNAL_URL` | `https://<backend-url>` (build time) |
| frontend | `NEXT_PUBLIC_API_BASE_URL` | empty |
| frontend | `NODE_VERSION` | `22` |

No key ever goes into the frontend.

## 8. Optional keep-alive

Render URLs are stable (unlike a quick tunnel), so a periodic ping can reduce
cold starts: create a scheduled GitHub Actions workflow that runs
`curl -fsS https://<frontend-url>/api/v1/health` every 15 minutes. Caveats:
GitHub delays schedules, disables them after ~60 days of repository
inactivity, and this may conflict with Render's fair-use expectations. The
sleep itself is harmless.

## 9. Updating

Push to `main` on GitHub → Render auto-deploys both services. Data is lost on
every deploy (ephemeral disk), which is expected for the demo.

## 10. Stopping / deleting

Render dashboard → each service → **Settings** → **Suspend** (keeps config) or
**Delete Service**. There is nothing billable to clean up on the free plan.

## 11. Making the demo persistent with free Postgres (optional)

The web service's disk is ephemeral, but a managed Postgres is not:

1. Create the database:
   - Render: **New → Postgres**, plan **Free**, same region. Copy the **Internal
     Database URL** (or External if the backend is elsewhere).
   - Or use your existing Supabase project: **Project settings → Database →
     Connection string** (URI).
2. Backend → **Environment** → add `DATABASE_URL = <the postgres URL>` → save.
3. Redeploy the backend. Tables are created automatically on startup.
4. Visit the frontend: the admin account you create now survives web-service
   restarts and deploys (the database is a separate service).
5. Optional data migration from an existing SQLite deployment (the file lives
   on the ephemeral disk, so do it before it is wiped):

   ```
   python scripts/migrate_to_postgres.py --target-url "<postgres URL>"
   ```

Check the free Postgres plan's current storage and expiry limits in the
dashboard; for durable portfolio data, Supabase is a good choice. Backups:
provider snapshots or `pg_dump`.

## 12. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Frontend build fails | Node version or lockfile | Check build logs; `NODE_VERSION=22`; `npm ci` needs `package-lock.json` (committed) |
| Backend health check fails | App not listening on `$PORT` | The Dockerfile honours `$PORT`; check logs for a Python error |
| Login loop / 401 after login | `CORS_ORIGINS` does not match the exact frontend origin | Set the exact `https://…onrender.com` origin, redeploy backend |
| "Cross-origin request rejected" | CSRF origin mismatch | Same as above |
| Assistant: provider_auth | Key invalid/not yet active | Wait 1 min, re-check the key in AI Studio |
| Assistant: provider_rate_limit | Free quota exhausted | Wait for reset, use a lighter model |
| Service killed (OOM) | 512 MB RAM | Use smaller datasets/models |
| Data vanished | Ephemeral disk | Expected; re-create the owner account |
| Blueprint option missing | Dashboard changed | Create the two services manually (section 2) |
