# DataWorkbench — deployment from zero (zero-cost, no payment card)

This manual goes from a GitHub repository to a public HTTPS DataWorkbench
without using a payment card anywhere. It assumes you can program but have
never deployed this application. Every stage lists the exact URL, the expected
screen, what to click, what to type and how to verify it.

> **No-card reality check (honest):** every major cloud that gives away an
> always-on virtual machine (Oracle, Google Cloud, AWS, Azure…) requires a card
> for identity verification. Without a card there is no always-on cloud VM, so
> the primary path here runs DataWorkbench **on your own PC** and exposes it
> publicly over HTTPS with a **free Cloudflare quick tunnel** (no account, no
> card). The trade-off: your PC must stay on while the site is up, and the
> public URL changes each time the tunnel restarts. The Oracle VM instructions
> are preserved in Appendix A for the day you change your mind about the card.

Problems at any stage: see [TROUBLESHOOTING.md](TROUBLESHOOTING.md).

> **Alternative that needs no PC:** if you already use Render, see
> [DEPLOY_RENDER.md](DEPLOY_RENDER.md) for a public demo on Render's free tier
> (no card, but the data resets when the service sleeps or redeploys).

---

## Architecture (primary path)

```
 Internet
    │  HTTPS  https://<random>.trycloudflare.com
    ▼
 Cloudflare quick tunnel (cloudflared on your PC, no account)
    │  HTTP → localhost:3000
    ▼
 frontend container (Next.js :3000) ──/api proxy──► backend container (FastAPI :8000)
                                                        │
                                              Docker volume /data
                                   (SQLite DB, datasets, ML artifacts,
                                    assistant settings + API key, cache)
```

Only your PC is involved: no VM, no card, no DNS provider. The tunnel gives you
a public `https://…` URL while it runs.

## Zero-cost summary (details in `docs/ZERO_COST_AND_SECURITY.md`)

| Service | Cost | Card |
|---|---|---|
| Your PC (already owned) | 0 | no |
| Docker Desktop (personal use) | 0 | no |
| Cloudflare quick tunnel | 0, no account | no |
| GitHub (public repo) | 0 | no |
| Gemini API free tier | 0 | **no** (do not enable billing) |
| DuckDNS / Oracle VM | not used in the primary path | Oracle would need a card |

---

# STAGE 0 — Install the software and create the accounts

Everything here is on **your Windows PC**. Download links are exact; buttons
reflect the current installers and may be relabelled by vendors over time.

## 0.1 Open a terminal

Press `Win`, type `PowerShell`, click **Windows PowerShell**. You will paste
commands there. To paste in PowerShell: right-click or `Ctrl+V`.

## 0.2 Git (needed to get the code)

1. Open <https://git-scm.com/download/win>.
2. Click **64-bit Git for Windows Setup** (your PC is 64-bit).
3. Run the downloaded `.exe`. Click **Next** through every screen with the
   defaults (they are fine), then **Install** → **Finish**.
4. Verify in a **new** PowerShell window:

```powershell
git --version
```

Expected: `git version 2.x`.

## 0.3 Docker Desktop (needed to run the app)

1. Open <https://www.docker.com/products/docker-desktop/>.
2. Click **Download Docker Desktop** → **Download for Windows** (AMD64).
3. Run `Docker Desktop Installer.exe`.
4. On the setup screen keep **Use WSL 2 instead of Hyper-V** checked (if WSL 2 is
   not installed the installer offers to install it) and click **OK**.
5. When it finishes, click **Close and restart** (or reboot).
6. Start **Docker Desktop** from the Start menu. Accept the service agreement.
   When asked to sign in, click **Skip** / **Continue without signing in**
   (an account is not needed).
7. Wait until the bottom-left status says **Engine running** (a green dot).
8. Verify:

```powershell
docker --version
docker compose version
```

Expected: `Docker version 2x.x.x` and `Docker Compose version vX.Y.Z`.

Free usage: Docker Desktop is free for personal use, education and small
businesses; no card is requested.

## 0.4 cloudflared (the free tunnel)

In PowerShell:

```powershell
winget install --id Cloudflare.cloudflared --accept-package-agreements --accept-source-agreements
```

Expected: `Successfully installed`. It installs to
`C:\Program Files (x86)\cloudflared\cloudflared.exe`. A **new** terminal is
needed for the `cloudflared` command to be on PATH (the deploy script also finds
the executable directly, so this is not critical).

Verify in a new terminal:

```powershell
cloudflared --version
```

## 0.5 Accounts

| Account | URL | Card? | Steps |
|---|---|---|---|
| GitHub | <https://github.com/signup> | no | Enter e-mail, password, username, verify the e-mail. Free plan is the default. |
| Google (for Gemini) | <https://accounts.google.com/signup> | no | Create the account and verify the phone/e-mail if asked. |

You do **not** need: a Cloudflare account (quick tunnels are anonymous), a
DuckDNS account, or an Oracle account (no card path).

## 0.6 Optional: development tools

Only needed if you want to run tests or develop on the PC:
Node.js <https://nodejs.org/en/download> (LTS installer), Python
<https://www.python.org/downloads/windows/> (3.13, tick "Add python.exe to
PATH"), VS Code <https://code.visualstudio.com/Download>.

---

# STAGE 1 — Get the code

1. Open <https://github.com/habib-allahboukhtache-1/DataLens>.
2. Confirm the branch selector (top-left of the file list) shows **main**.
3. If you have local commits that are not on GitHub yet, push them first from
   the development copy (the deployment files of this manual must be on
   GitHub):

```powershell
cd C:\Users\Expert Info\Desktop\CS\Projects\DataLens
git push origin main
```

4. Clone on your PC (or use the copy you already have):

```powershell
mkdir C:\Projects -Force
cd C:\Projects
git clone https://github.com/habib-allahboukhtache-1/DataLens.git DataWorkbench
cd DataWorkbench
git log --oneline -3
```

**Expected:** the latest commit lines; `git status` says
`nothing to commit, working tree clean`.

5. Sanity check that no secrets or data are committed:

```powershell
git ls-files | Select-String ".env", ".db", ".joblib"
```

Expected: only `.env.example` files (and no database/artifacts).

---

# STAGE 2 — Prepare the PC

1. **Docker Desktop must be running.** Tray whale icon → if not, start it and
   wait for "Engine running".
2. **Stop the PC from sleeping** (otherwise the public site dies):
   `Win+I` → **System** → **Power & battery** → **Screen and sleep** → set
   **When plugged in, put my device to sleep after** = **Never**.
   On older Windows: Control Panel → Power Options → "Change plan settings" →
   Sleep = Never.
3. **Port 3000 must be free.** If something else uses it, stop it or run
   `deploy/start-public.ps1 -FrontendPort 3100` (and point the tunnel there).
4. **Disk space:** at least 10 GB free for images and your data.

---

# STAGE 3 — Start the app publicly

In PowerShell, from the repository folder:

```powershell
cd C:\Projects\DataWorkbench
powershell -ExecutionPolicy Bypass -File deploy\start-public.ps1
```

What the script does: opens a Cloudflare quick tunnel, reads its public
`https://…trycloudflare.com` URL, passes it to the backend as an allowed origin,
then builds/starts the two containers.

**Expected output (tail):**

```
Public URL: https://something-random.trycloudflare.com
...
 DataWorkbench is starting.
   Public:  https://something-random.trycloudflare.com
   Local:   http://localhost:3000
```

First start downloads dependencies and takes 10–25 minutes; later starts take
seconds (`-NoBuild` skips the rebuild).

Verify:

```powershell
docker compose -f docker-compose.public.yml ps
```

Both `backend` and `frontend` should be `Up (healthy)`.

Open the public URL in your browser. You should see the DataWorkbench sign-in
page with **"Create the owner account"**.

> If the URL does not resolve from your own network right after starting, wait
> a minute (fresh DNS records) and retry, or test from a phone on mobile data.
> Your network's DNS resolver may also filter unknown domains.

---

# STAGE 4 — Create the owner account

1. On the public URL, enter a username (e.g. `owner`) and a password (≥ 10
   characters, not the username).
2. Confirm the password → **Create owner account**.
3. You are signed in to the workspace.
4. Sign out and back in once to verify the credentials.

This account protects every API request; the app is immediately public, so do
this right after the first start.

---

# STAGE 5 — Gemini free tier (optional AI assistant)

Everything except the assistant works without this. Do not enable billing.

1. Open <https://aistudio.google.com/apikey> and sign in with your Google account.
2. Accept the terms if prompted.
3. Click **Create API key**.
4. If asked, select the automatically created project (or create one).
5. Copy the key (`AIza…`). New keys can take up to a minute to activate.
6. In DataWorkbench: **Settings** → **AI Assistant provider**.
7. Provider: **Google Gemini**.
8. Model: type a model id available to your account (browse the model list in
   AI Studio, e.g. a `gemini-…-flash` model). Do not guess.
9. Base URL: leave empty.
10. API key: paste the key.
11. Click **Test connection** → expected green "Connection OK".
12. Click **Save provider settings**.
13. Open **AI Assistant**, ask *"How many rows does this dataset have?"* after
    uploading a CSV → a streamed answer with tool activity.

Check your free-tier usage at <https://aistudio.google.com/rate-limit>. Limits
are per project and per model (RPM/TPM/RPD, reset at midnight Pacific). When you
hit them, wait or use a lighter model - never enable billing.

---

# STAGE 6 — Acceptance tests

Run these in the browser on the public URL. First upload the demo dataset:
**Datasets → Upload CSV → `examples/demo-churn.csv`** (301 rows × 10 columns).

| # | Test | Expected |
|---|---|---|
| 1 | Sign out, sign in again; try a wrong password | Works; wrong password shows an error |
| 2 | Upload `examples/demo-churn.csv` | Dataset page with 301 rows × 10 columns |
| 3 | Preview pagination | Rows render per page |
| 4 | Analysis → Overview | Real counts, missing cells, memory estimate |
| 5 | Analysis → Quality | Duplicates/missing/constants listed |
| 6 | Analysis → Distributions (`monthly_charge`) | Histogram |
| 7 | Analysis → Correlations | Pearson/Spearman heatmap |
| 8 | Cleaning: fill missing `usage_gb` with mean → Preview | Before/after aggregates, nothing saved |
| 9 | Apply pipeline → confirm | New `_cleaned` dataset; the original unchanged |
| 10 | ML: target `churned`, 2 algorithms → train | Experiment completes with metrics |
| 11 | Experiment → Predictions | Paginated rows |
| 12 | Model Details → fill a row → Predict | Predicted class + probabilities |
| 13 | Assistant: ask "Which columns have missing values?" | Streamed answer + tool chip |
| 14 | Restart containers, reload | Session and all data still present |
| 15 | Public API without cookies (private window) | 401 |

Restart test:

```powershell
docker compose -f docker-compose.public.yml restart
```

---

# STAGE 7 — Keeping it running

- The public site is up while: the PC is on, Docker Desktop runs and the
  tunnel process runs.
- The tunnel URL changes after every restart. The latest URL is printed by
  `start-public.ps1`.
- After a Windows reboot: start Docker Desktop, then run
  `powershell -File deploy\start-public.ps1 -NoBuild`.
- Optional autostart: Task Scheduler → **Create Task** → Trigger *At log on* →
  Action *Start a program* → `powershell.exe`,
  arguments `-ExecutionPolicy Bypass -File C:\Projects\DataWorkbench\deploy\start-public.ps1 -NoBuild`,
  start in `C:\Projects\DataWorkbench`, run whether user is logged on or not → OK.
- Stop everything: `powershell -File deploy\stop-public.ps1`.

---

# STAGE 8 — Backup and recovery

```powershell
# Create a verified backup (database + datasets + artifacts + optional key)
docker compose -f docker-compose.public.yml exec backend python scripts/backup.py --output /tmp/dw-backup
docker compose -f docker-compose.public.yml cp backend:/tmp/dw-backup/. .\backups\
dir .\backups
```

Copy the ZIP somewhere else (OneDrive, external disk). Restore (application
stopped, destructive):

```powershell
powershell -File deploy\stop-public.ps1
docker volume ls   # find dataworkbench-public_dataworkbench-data
docker run --rm -v dataworkbench-public_dataworkbench-data:/data -v "${PWD}\backups:/backups" --entrypoint python dataworkbench-backend:prod scripts/restore.py /backups/your-backup.zip --target /data --force
powershell -File deploy\start-public.ps1 -NoBuild
```

---

# STAGE 9 — Updating

```powershell
cd C:\Projects\DataWorkbench
powershell -File deploy\stop-public.ps1
docker compose -f docker-compose.public.yml exec backend python scripts/backup.py --output /tmp/pre-update
docker compose -f docker-compose.public.yml cp backend:/tmp/pre-update/. .\backups\
git pull
powershell -File deploy\start-public.ps1
```

Migrations run automatically at backend startup; re-run the acceptance tests.
Roll back with `git checkout <previous commit>` and the same start command, and
restore the backup only if data was damaged.

---

# STAGE 10 — Portfolio publication

1. Screenshots: upload the demo dataset, then capture (Win+Shift+S) the analysis
   overview, cleaning preview, ML comparison, benchmarks and an assistant chat.
2. Demo dataset: `examples/demo-churn.csv` (it contains missing values,
   duplicates and inconsistent categories on purpose).
3. Safe demo: keep the instance private (owner account) and share
   screenshots/video; there is no multi-user demo mode. Never leave it
   unauthenticated.
4. README:
   `Live demo: https://your-current-tunnel-url` (note it changes) and
   `Source: https://github.com/habib-allahboukhtache-1/DataLens`.
5. Short description: "DataWorkbench - a self-hosted data science workspace:
   upload CSVs, profile and clean them, train ML models and chat with a
   dataset-aware AI assistant."
6. Stack: Next.js 15 · TypeScript · Tailwind · TanStack Query · ECharts ·
   FastAPI · Polars · DuckDB · scikit-learn/XGBoost · SQLite · Ollama/OpenAI/Gemini.
7. Demo video checklist (60–90 s): upload → profile → quality → cleaning
   preview → apply → ML train → comparison → assistant question with tool chips
   → final URL.

---

# STAGE 11 — Cost verification

1. Nothing in this path creates a billable resource: your own PC, Docker
   Desktop (personal), an anonymous tunnel, GitHub Free, Gemini free tier.
2. No payment card was entered anywhere.
3. Gemini has no billing account: check <https://aistudio.google.com/rate-limit>
   shows free-tier usage; do not click any billing/upgrade link.
4. Optional: Docker Desktop settings show no subscription; GitHub account is
   on the Free plan.
5. The only real "cost" is electricity and your PC being on.

---

# Appendix A — Oracle Cloud Always Free VM (REQUIRES A CARD)

Only for reference: Oracle requires a payment card for identity verification
at sign-up, so this path conflicts with the no-card requirement. If you ever
choose to use it, the Always Free facts (checked against
<https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm>)
are:

- 2 OCPU / 12 GB total Ampere A1 ARM compute (`VM.Standard.A1.Flex`), 200 GB block
  storage, 10 TB/month outbound transfer, always-free networking.
- Always Free compute must be created in the tenancy's **home region** (fixed at
  sign-up).
- Idle instances may be reclaimed (CPU/network/memory < 20 % for 7 days).
- "Out of host capacity" can block A1 creation; retry later instead of upgrading.

A condensed outline (not a substitute for the console's own labels):
<https://signup.cloud.oracle.com> → create the account (card verification) →
<https://cloud.oracle.com> → hamburger menu → **Compute → Instances → Create
instance** → Ubuntu 24.04 image, Ampere A1.Flex shape, 2 OCPU/12 GB, upload your
SSH public key, public IPv4 → **Create**. Then open ports 80/443 in the VCN
security list, SSH in with `ssh -i key ubuntu@IP`, install Docker, set up
DuckDNS (<https://www.duckdns.org>) and deploy with
`docker compose -f docker-compose.prod.yml up -d --build` behind Caddy
(`deploy/Caddyfile`). The repository's `deploy/bootstrap-ubuntu.sh` prepares the
VM.

---

# Appendix B — Manual checklist

## Preparation (do these first)
- [ ] PowerShell open
- [ ] Git installed (`git --version`)
- [ ] Docker Desktop installed, running, signed-in skipped (`docker compose version` works)
- [ ] cloudflared installed (`winget install --id Cloudflare.cloudflared`)
- [ ] GitHub account created
- [ ] Google account created
- [ ] Repository pushed to GitHub (if you have local commits)
- [ ] Repository cloned (`C:\Projects\DataWorkbench`)

## Deployment
- [ ] Docker Desktop running
- [ ] PC sleep disabled
- [ ] `deploy\start-public.ps1` run and public URL printed
- [ ] Both containers healthy
- [ ] Public URL opens in the browser
- [ ] Owner account created
- [ ] Gemini key created (no card), provider configured, connection OK
- [ ] Demo dataset uploaded and acceptance tests passed
- [ ] Backup created and copied off the PC

## Later
- [ ] README updated with the live URL and source URL
- [ ] Screenshots/video captured
- [ ] Cost check: no card anywhere, no billing account
