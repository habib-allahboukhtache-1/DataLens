# DataWorkbench — deployment from zero (zero-cost, step by step)

This manual takes you from a GitHub repository to a public HTTPS deployment on
free infrastructure. It assumes you can program but have never deployed this
application. Every stage lists the exact URL, the expected screen, what to
click, what to type, and how to verify it worked.

**Cost model:** Oracle Cloud Always Free VM + DuckDNS free subdomain + Let's
Encrypt (via Caddy) + Gemini API free tier + GitHub Free. No step in this guide
requires enabling billing.

> Provider UIs change. Where this guide describes a web console, it reflects
> the documented flow (verified against the providers' docs where noted) and
> tells you what to do if a label differs. Oracle's Always Free facts below were
> checked against
> <https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm>.
>
> Problems at any stage? See [TROUBLESHOOTING.md](TROUBLESHOOTING.md) (symptoms →
> cause → diagnostic command → fix).

---

## Architecture deployed

```
                    Internet (HTTPS)
                         │
                 ┌───────▼────────┐
                 │  Caddy :443    │  Let's Encrypt TLS, reverse proxy
                 └───┬────────┬───┘
              /api/* │        │ everything else
          ┌──────────▼──┐  ┌──▼─────────────┐
          │ backend:8000│◄─┤ frontend:3000  │ (Next.js proxies /api in dev;
          │   FastAPI   │  │   Next.js      │  Caddy routes /api directly in prod)
          └──────┬──────┘  └────────────────┘
                 │
      ┌──────────▼───────────┐
      │ volume: /data       │
      │ SQLite DB, datasets,│
      │ ML artifacts, AI    │
      │ secrets, cache      │
      └─────────────────────┘
```

Only ports 22 (SSH), 80 and 443 are public. The backend and frontend are not
reachable from the internet directly.

## What you need before starting

| Item | Where | Cost |
|---|---|---|
| Computer | Your Windows PC | owned |
| GitHub account | <https://github.com> | Free |
| Google account (for Gemini) | <https://accounts.google.com> | Free |
| Oracle Cloud account | <https://signup.cloud.oracle.com> | Always Free tier |
| SSH client | Built into Windows (PowerShell) | Free |
| Repository | <https://github.com/habib-allahboukhtache-1/DataLens> | Free |

## Zero-cost summary (details in `docs/ZERO_COST_AND_SECURITY.md`)

| Service | Free allowance used here | Can it bill you? |
|---|---|---|
| Oracle Cloud Always Free | 2 OCPU / 12 GB A1 ARM VM + 200 GB block storage total | Only if you create resources beyond Always Free (this guide avoids that) |
| DuckDNS | Free subdomain, unlimited updates | No |
| Let's Encrypt | Free TLS certificates via Caddy | No |
| Gemini API | Free tier with per-model RPM/TPM/RPD limits | No card on file = cannot charge; do not enable billing |
| GitHub / GitHub Actions | Free public repository + CI minutes | No |

## Manual vs automated responsibilities

**Already done in the repository (by the developer):** ARM64 Docker support,
production compose with Caddy, backup/restore scripts, DuckDNS update script,
server bootstrap script, CI workflow, tests and this documentation.

**You must do (cannot be automated here):** create the Oracle account and VM,
create the DuckDNS subdomain, create the Gemini key, enter all secrets, run the
commands on the server, and open the public site. Each is described below.

---

# STAGE 1 — GitHub preparation

**Machine:** your Windows PC.
**Terminal:** Windows Terminal or PowerShell.

1. Open <https://github.com/habib-allahboukhtache-1/DataLens> in a browser.
2. The default branch should be **main**. If you see a different branch name in
   the branch selector (top-left of the file list), click it and choose `main`.
3. Check the latest commit: click the commit count or the **Commits** link. Write
   down the commit hash you will deploy (7 characters are enough, e.g. `ba3b895`).
   In this repository Phase 8 ended at `ba3b895`; this master task adds further
   commits on top that are **not pushed yet** unless you approved pushing them.
   Deploy whichever commit contains everything you want live.
4. Check CI: open the **Actions** tab. A green check means the last CI run on
   that commit passed. If the workflow has never run on GitHub, it shows
   nothing — that is a known limitation, not an error.
5. Check for committed secrets/artifacts. In the file list, search for `.db`,
   `.csv` (other than `examples/demo-churn.csv`), `.env`, `.joblib`. You should
   only find `.env.example` files and the demo dataset. The local database,
   datasets and model artifacts are git-ignored.
6. Repository secrets: open **Settings → Secrets and variables → Actions**.
   Nothing is required for the CI workflow. Never add your Gemini key there.
7. Clone the repository on your PC (you will push/pull later):

```powershell
cd C:\Users\YourName\Projects
git clone https://github.com/habib-allahboukhtache-1/DataLens.git
cd DataLens
git log --oneline -3
```

**Expected result:** the last line shows the commit you plan to deploy.
**Verify:** `git status` prints `nothing to commit, working tree clean`.

> **Important - push first:** the deployment files in this guide
> (`docker-compose.prod.yml`, `deploy/Caddyfile`, `deploy/*.sh`) were added locally
> and are only on GitHub after you push them. From the development checkout:
> `git push origin main` (or push the branch/commit you want to deploy), then
> continue. Never force-push and never push a `.env` file.

8. **Optional - verify the ARM64 images on your PC first** (needs Docker Desktop):

```powershell
powershell -File scripts/verify-arm64.ps1
```

This cross-builds both images for `linux/arm64` with QEMU. If this succeeds, the
VM's native ARM build will almost certainly succeed (it is faster without
emulation).

---

# STAGE 2 — Oracle Cloud account and Always Free VM

**Machine:** your Windows PC (browser).

## 2.1 Create the account

1. Open <https://signup.cloud.oracle.com> (or start from
   <https://www.oracle.com/cloud/free/> and click **Start for free**).
2. Fill in country, first/last name, e-mail address and click **Verify my email**
   (Oracle sends a code to your e-mail; enter it).
3. Choose a password (keep it in your password manager).
4. **Home region:** this is permanent for the tenancy. Pick the region closest
   to you that offers ARM (Ampere A1) capacity; capacity varies by region, and
   the Always Free compute must be created in the home region. If a region is
   full you cannot easily change it later, so prefer a region you know has A1
   capacity or accept retrying.
5. Enter your address and mobile phone, verify the phone.
6. Oracle asks for a payment card for **identity verification**. This is normal
   and Always Free resources are not charged, but a card on file is a risk if
   you ever create non-free resources. This guide only creates Always Free
   resources. If you are not willing to provide a card, Oracle cannot host you
   and you must use a different free provider (there is no always-on free
   alternative documented here).
7. Accept the terms and click **Start my free trial** / **Create account**.

**Expected result:** your account is created with $300/30-day trial credits
(Free Trial) and Always Free resources. The trial does not have to be used;
Always Free resources stay free after it ends, as long as you never upgrade to
Pay As You Go. Do **not** click any "Upgrade" button.

## 2.2 Open the console

1. Open <https://cloud.oracle.com> and sign in.
2. You should see the Oracle Cloud Console home with **"Always Free"** chips
   next to eligible services.
3. Top-right region selector: make sure it shows your **home region**.

## 2.3 Create the ARM VM

1. Click the hamburger menu (top-left) → **Compute → Instances**.
2. Click **Create instance**.
3. **Name:** `dataworkbench`.
4. **Compartment:** keep the default (`root` or your tenancy).
5. **Image and shape:**
   - Click **Edit** next to "Image and shape" if needed.
   - Image: **Canonical Ubuntu** → choose the latest **Ubuntu 24.04** (aarch64) image.
   - Shape: **Ampere → VM.Standard.A1.Flex**, set **OCPUs = 2** and
     **Memory = 12 GB**. This uses exactly the Always Free A1 allowance
     (2 OCPU / 12 GB total per tenancy).
6. **Networking:** keep "Create new virtual cloud network" (or select an existing
   one). Ensure **Assign a public IPv4 address** is selected.
7. **Add SSH keys:** on your PC generate a key pair:

```powershell
ssh-keygen -t ed25519 -C "dataworkbench" -f $env:USERPROFILE\.ssh\dataworkbench
```

Then click **Upload public key files** (or **Paste public keys**) and paste the
contents of `C:\Users\<you>\.ssh\dataworkbench.pub`
(`Get-Content $env:USERPROFILE\.ssh\dataworkbench.pub`). Never paste the private file.

8. **Boot volume:** default 50 GB is fine (Always Free includes 200 GB total).
9. Click **Create**.

**Expected result:** the instance page shows state **Running** and a **Public IP
address** (e.g. `140.238.x.x`). Copy it.

**If you see "Out of host capacity":** the region has no free A1 space right now.
Official guidance is to retry later or try another availability domain (do not
upgrade to Pay As You Go just for this). You can retry the same form after a few
hours/days. Some regions are chronically full.

## 2.4 Verify it is truly Always Free

1. On the instance details page the shape reads `VM.Standard.A1.Flex`, 2 OCPU,
   12 GB. The console labels Always Free-eligible resources.
2. Open hamburger menu → **Governance & Administration → Tenancy Management →
   Limits, Quotas and Usage** and search `A1`. You should see limits matching
   the free allowance and your usage within them.
3. **Billing & Cost Management → Billing** should show no charges (the trial
   balance may be displayed separately).

**Important:** Oracle documents that idle Always Free instances can be
reclaimed: if CPU, network and memory are all below 20 % for 7 days, the
instance may be reclaimed. A deployed DataWorkbench with normal usage is
generally above this, but there is no guaranteed permanence.

## 2.5 Open ports 80 and 443 (security list)

1. Console → **Networking → Virtual Cloud Networks** → your VCN → the subnet →
   **Security Lists** → the default security list.
2. Click **Add Ingress Rules** and add two rules:
   - Source CIDR `0.0.0.0/0`, IP protocol `TCP`, destination port range `80`.
   - Source CIDR `0.0.0.0/0`, IP protocol `TCP`, destination port range `443`.
3. Keep the existing SSH rule (port 22). Do **not** add 3000, 8000 or 5432.

**Verify:** the rules appear in the ingress list.

---

# STAGE 3 — Secure and prepare the server

**Machine:** your Windows PC.
**Terminal:** PowerShell (SSH is built into Windows 10+).

## 3.1 Connect

```powershell
ssh -i $env:USERPROFILE\.ssh\dataworkbench ubuntu@<PUBLIC_IP>
```

For Ubuntu images the default user is `ubuntu` (Oracle Linux uses `opc`). Type
`yes` when asked to trust the host fingerprint.

**Expected result:** a shell prompt `ubuntu@dataworkbench:~$`.
**If it fails:** check the public IP, that the key file exists, and that the SSH
ingress rule exists. Error `Permission denied (publickey)` → you uploaded the
wrong file (the `.pub` content must be in the console, and you must use the
private key with `ssh -i`).

## 3.2 Verify the ARM64 machine

```bash
uname -m          # expected: aarch64
nproc             # expected: 2
free -h           # expected: ~12 GB total memory
df -h /           # expected: ~47-50 GB available
cat /etc/os-release | head -2
```

If `uname -m` is not `aarch64`, you created an x86 shape (the AMD micro shape is
also free but much smaller) — the steps still work, but the guide assumes ARM.

## 3.3 Update and bootstrap Docker

```bash
sudo apt update && sudo apt upgrade -y
sudo reboot
```

Wait ~1 minute, reconnect with the same `ssh` command, then clone the repo and
run the bootstrap script (it installs Docker from the official repository,
enables unattended security upgrades, opens only SSH/80/443 in ufw and creates
`/opt/dataworkbench`):

```bash
cd /tmp
git clone https://github.com/habib-allahboukhtache-1/DataLens.git
cd DataLens
sudo bash deploy/bootstrap-ubuntu.sh
```

**Expected result (end of output):** `Docker version 2x.x.x` and
`Docker Compose version vX.Y.Z`, and `ufw status` shows 22/80/443 allowed.

**Verify after reconnecting (the docker group applies to new sessions):**

```bash
docker run --rm hello-world
```

If you get `permission denied while trying to connect to the Docker daemon`,
run `sudo usermod -aG docker $USER`, log out (`exit`) and reconnect.

## 3.4 Optional: hardened SSH access

Only do this if you are comfortable; a mistake can lock you out. Keep your current
session open while testing a second one.

```bash
sudo tee /etc/ssh/sshd_config.d/99-hardening.conf >/dev/null <<'EOF'
PasswordAuthentication no
PermitRootLogin no
EOF
sudo sshd -t && sudo systemctl reload ssh
```

Then open a **second** terminal and confirm `ssh -i ... ubuntu@IP` still works
before closing the first one. Oracle's Ubuntu image already disables password
login by default.

## 3.5 Create the deployment directory

```bash
sudo mkdir -p /opt/dataworkbench
sudo chown $USER:$USER /opt/dataworkbench
```

You can clone the repo there later (STAGE 6).

---

# STAGE 4 — Free domain with DuckDNS

**Machine:** your Windows PC (browser + PowerShell).

1. Open <https://www.duckdns.org>.
2. Sign in with one of the offered providers (GitHub, Google, Reddit, Twitter…)
   by clicking its button at the top of the page.
3. In the **add domain** box type a unique subdomain, e.g. `habib-dataworkbench`,
   and click **add domain**. If it already exists, pick another name.
4. The page now shows `habib-dataworkbench.duckdns.org` and your **token** at
   the top. Copy the token into your password manager.
5. In the row for your domain, the **current ip** field shows what DuckDNS
   thinks your IP is. Enter the **VM public IP** and click **update ip**
   (the small button next to the field).
6. Verify from PowerShell:

```powershell
nslookup habib-dataworkbench.duckdns.org 8.8.8.8
```

**Expected result:** `Address:` matches the VM public IP.
**If it does not propagate:** DNS TTL for DuckDNS is short; wait 2–5 minutes and
retry. If it still fails, you clicked "update ip" without a value, or used the
wrong domain.

7. Keep the record updated automatically (the VM's public IP is stable on OCI,
   but this makes recreation safe). On the VM:

```bash
sudo install -m 700 /opt/dataworkbench/DataLens/deploy/duckdns-update.sh /usr/local/bin/duckdns-update.sh
sudo tee /etc/duckdns.conf >/dev/null <<'EOF'
DUCKDNS_DOMAIN=habib-dataworkbench
DUCKDNS_TOKEN=your-token-here
EOF
sudo chmod 600 /etc/duckdns.conf
sudo /usr/local/bin/duckdns-update.sh
( sudo crontab -l 2>/dev/null; echo "*/5 * * * * /usr/local/bin/duckdns-update.sh >> /var/log/duckdns.log 2>&1" ) | sudo crontab -
```

**Expected result:** `DuckDNS updated for habib-dataworkbench.duckdns.org`.
The update API is documented at <https://www.duckdns.org/spec.jsp>.

---

# STAGE 5 — HTTPS with Caddy

Caddy runs as a container in `docker-compose.prod.yml`; you do not install
anything on the host. It obtains and renews the Let's Encrypt certificate
automatically once DNS points at the VM and ports 80/443 are reachable.

**Prerequisites:** DNS resolves to the VM (STAGE 4) and both ufw and the OCI
security list allow 80/443 (STAGE 2.5 / 3.3).

1. Edit the Caddyfile on the server after deploying the code (STAGE 6):
   `deploy/Caddyfile` → replace `your-subdomain.duckdns.org` with your domain and
   `you@example.com` with your e-mail (used by Let's Encrypt for expiry notices).
2. After `docker compose -f docker-compose.prod.yml up -d` (STAGE 7), watch the
   certificate issuance:

```bash
docker compose -f docker-compose.prod.yml logs -f caddy
```

**Expected result:** lines mentioning `certificate obtained successfully` for
your domain, then `serving initial configuration`.

3. Verify:

```bash
curl -fsS https://habib-dataworkbench.duckdns.org/api/v1/health
```

Expected JSON: `{"status":"ok",...}`.

**Troubleshooting certificates:** if Caddy logs `challenge failed`, the usual
causes are DNS not pointing at the VM, port 80 blocked by ufw **or** by the OCI
security list, or a `.duckdns.org` record still cached. Test with
`curl -v http://your-subdomain.duckdns.org` from your PC. Let's Encrypt also
rate-limits repeated failures for the same domain (wait before retrying).

---

# STAGE 6 — Prepare DataWorkbench on the server

**Machine:** the cloud VM, SSH session.

## 6.1 Clone and check out the commit

```bash
sudo mkdir -p /opt/dataworkbench && sudo chown $USER:$USER /opt/dataworkbench
cd /opt/dataworkbench
git clone https://github.com/habib-allahboukhtache-1/DataLens.git
cd DataLens
git log --oneline -3
```

If your deployment commit is not `main`'s tip: `git checkout <commit>`.

## 6.2 Create the production environment file

```bash
cp .env.production.example .env
nano .env
```

Fill in:

| Variable | Value for you | Where it comes from |
|---|---|---|
| `CORS_ORIGINS` | `https://habib-dataworkbench.duckdns.org` | Your DuckDNS name |
| `TRUSTED_HOSTS` | `habib-dataworkbench.duckdns.org` | Same host |
| `AUTH_SESSION_TTL_HOURS` | `168` (7 days) | keep |
| `COMPUTE_BACKEND` | `auto` | keep (CPU on this VM, no GPU) |
| `GPU_MIN_ROWS` | `20000` | keep |
| `ASSISTANT_TIMEOUT_MS`-equivalent `ASSISTANT_TIMEOUT_SECONDS` | `60` | keep |
| `ASSISTANT_API_KEY` | leave empty | add later via UI or env |

Save with `Ctrl+O`, Enter, `Ctrl+X`.

Edit `deploy/Caddyfile` the same way (domain + e-mail).

**Secrets handling:** `.env` is git-ignored. `chmod 600 .env`. Do not paste keys
into chat, GitHub, or the frontend.

## 6.3 Persistent storage

The compose file uses the named Docker volume `dataworkbench-data`, mounted at
`/data` in the backend. It holds the SQLite database, datasets, ML artifacts,
assistant settings and the assistant API key. Rebuilding images or recreating
containers does not delete it.

Optional: move it to a host directory you can back up easily. For that, replace in
`docker-compose.prod.yml`:

```yaml
    volumes:
      - /opt/dataworkbench/data:/data
```

…and `mkdir -p /opt/dataworkbench/data`. (The named volume is the default and is
backed up with the commands in STAGE 10.)

## 6.4 Backups

Create the first backup directory and a cron entry after the app is running:

```bash
mkdir -p /opt/dataworkbench/backups
( crontab -l 2>/dev/null; echo "30 3 * * * cd /opt/dataworkbench/DataLens && docker compose -f docker-compose.prod.yml exec -T backend python scripts/backup.py --output /tmp/dw-backups >/dev/null 2>&1 && docker compose -f docker-compose.prod.yml cp backend:/tmp/dw-backups/. /opt/dataworkbench/backups/ && find /opt/dataworkbench/backups -name '*.zip' -mtime +14 -delete" ) | crontab -
```

Daily at 03:30, keeps 14 days of archives. Nothing leaves the machine; copy
them off-server regularly (STAGE 10).

---

# STAGE 7 — Deploy

**Machine:** the cloud VM, in `/opt/dataworkbench/DataLens`.

```bash
# Builds ARM64 images natively on the VM and starts the stack.
docker compose -f docker-compose.prod.yml up -d --build
```

First build takes 10–25 minutes (pip/npm downloads). Then:

```bash
docker compose -f docker-compose.prod.yml ps
```

**Expected result:** `backend` and `frontend` show `(healthy)`, `caddy` is
`Up`.

```bash
docker compose -f docker-compose.prod.yml logs --tail 50 backend
docker compose -f docker-compose.prod.yml logs --tail 20 caddy
```

Look for `Application startup complete` and the Caddy certificate message.

## 7.1 Create the owner account

1. Open `https://habib-dataworkbench.duckdns.org` in your browser.
2. You should see **"Create the owner account"**.
3. Choose a username and a password of at least 10 characters.
4. Click **Create owner account**.

**Expected result:** the DataWorkbench workspace opens. This account now protects every API.

**If the page fails:** check `docker compose -f docker-compose.prod.yml logs frontend` and `caddy`; make sure DNS and ports are right (STAGE 5).

## 7.2 Memory tuning (2 OCPU / 12 GB)

Defaults are fine. If you see out-of-memory kills (`docker inspect <container> | grep OOMKilled`),
reduce concurrency: ML training already runs one model at a time, and
`ML_N_JOBS=2` in `.env` limits scikit-learn to the 2 available cores.

---

# STAGE 8 — Gemini free tier

The Gemini key is **optional**: everything except the AI Assistant works
without it, and you can also use a local model instead. Never enable billing.

## 8.1 Get an API key

1. Open <https://aistudio.google.com/apikey> and sign in with your Google account.
2. Accept the terms if prompted.
3. Click **Create API key**.
4. If asked for a project, choose the automatically created project (or create
   one). Note: the Free tier may require the project to be verified for some
   accounts.
5. Copy the key (it starts with `AIza…`). Newly created auth keys can take **up
   to a minute** to activate; an immediate `401 UNAUTHENTICATED` is expected.
6. Avoid making the key unrestricted: in AI Studio click **Add restrictions →
   Restrict to Gemini API only** if the option is offered (unrestricted standard
   keys are being rejected by Google).

## 8.2 Configure DataWorkbench

1. Open your site → **Settings** → **AI Assistant provider**.
2. Provider: **Google Gemini**.
3. Model: enter a model id from AI Studio's model list, e.g.
   `gemini-2.5-flash` (the id must be one your account can use; pick a
   flash-lite/flash model to stay within free quotas).
4. Base URL: leave empty (default `https://generativelanguage.googleapis.com/v1beta`).
5. Paste the key into **API key**.
6. Click **Test connection**. Expected: green "Connection OK" with a short reply.
7. Click **Save provider settings**.

## 8.3 Verify the assistant and quotas

1. Open **AI Assistant**, choose the demo dataset, and ask
   *"How many rows does this dataset have?"*
2. Expected: a streamed answer plus a real tool chip (`get_dataset_info`).
3. Check remaining quota at <https://aistudio.google.com/rate-limit>
   (Free tier limits are per project: RPM / TPM / RPD; the daily counter resets
   at midnight Pacific time).

## 8.4 Common Gemini errors

| Error | Meaning | Fix |
|---|---|---|
| `provider_auth` (401/403) | Key invalid, restricted, or not yet active | Wait a minute, re-check the key, ensure it is restricted to the Gemini API only |
| `provider_rate_limit` (429) | Free-tier RPM/RPD/TPM exhausted | Wait for the reset; use a smaller model; do not enable billing |
| `provider_timeout` | No response within 60 s | Retry; try a flash model |
| Model-not-found (400) | Model id wrong or not available to your project | Copy an id from AI Studio |
| Empty answer | A "thinking" model consumed the output budget | Increase Max tokens in Settings or pick another model |

## 8.5 Alternative without any cloud AI: local Ollama

Not usable on the 12 GB ARM VM for big models, but on your own PC: install
Ollama, `ollama pull qwen3:8b`, and set provider **Ollama** with model
`qwen3:8b`. This is the only fully offline option.

---

# STAGE 9 — Production acceptance tests

Perform these in the browser on `https://your-subdomain.duckdns.org`. Each test
lists the steps and the expected result. If one fails, see the troubleshooting
section.

| # | Test | Steps | Expected |
|---|---|---|---|
| 1 | Login | Sign out (top-right), then sign in again | Workspace opens; wrong password shows an error |
| 2 | Upload | Datasets → Upload CSV → choose `examples/demo-churn.csv` | Redirected to the dataset page with 301 rows × 10 columns |
| 3 | Preview | On the dataset page, use the pagination | Rows render, page 1/13 at 25 rows per page |
| 4 | Profiling | Open the dataset → Analysis → Overview | Row/column counts, missing cells, memory estimate |
| 5 | Quality | Analysis → Quality tab | Missing-value issues, constant columns, duplicates listed |
| 6 | Distributions | Analysis → Distributions → pick `monthly_charge` | Histogram renders with real bins |
| 7 | Correlations | Analysis → Correlations | Pearson/Spearman heatmap with numeric columns |
| 8 | Cleaning preview | Clean dataset → add *Fill missing values* on `usage_gb` (mean) → Preview | Before/after aggregates, no dataset changed |
| 9 | Cleaning apply | Apply pipeline → confirm | A new `_cleaned` dataset appears; the original still exists |
| 10 | ML | Train ML model → dataset `demo-churn.csv`, target `churned`, features numeric+plan → 2 algorithms → Create & start | Experiment completes; comparison and metrics render |
| 11 | ML predictions | Experiment → Predictions tab | Paginated rows with probabilities |
| 12 | Saved model | Model Details → enter a row → Predict | A predicted class and probabilities |
| 13 | Assistant | AI Assistant → ask "Which columns have missing values?" | Streamed answer + real tool activity |
| 14 | Assistant cleaning card | Ask "Recommend cleaning for missing values" | A recommendation card; Review in Cleaning Studio preloads operations; nothing applied |
| 15 | Persistence | `docker compose -f docker-compose.prod.yml restart`, reload the page | Login persists; datasets/experiments/conversation still there |
| 16 | Health | `curl -fsS https://your-domain/api/v1/health` | `"status":"ok"` |
| 17 | Security | Open `http://your-domain/api/v1/datasets` in a private window | 401 `not_authenticated` |

---

# STAGE 10 — Backup and recovery

Everything lives in the `dataworkbench-data` Docker volume.

## 10.1 Create a backup

```bash
cd /opt/dataworkbench/DataLens
docker compose -f docker-compose.prod.yml exec backend python scripts/backup.py --output /tmp/dw-backup
docker compose -f docker-compose.prod.yml cp backend:/tmp/dw-backup/. ./backups/
ls -lh backups/
```

Expected: a `dataworkbench-backup-YYYYmmdd-HHMMSS.zip` (manifest with SHA-256,
consistent SQLite snapshot, datasets, ML artifacts, optional assistant secrets).

## 10.2 Copy it off the server

From your Windows PC:

```powershell
scp -i $env:USERPROFILE\.ssh\dataworkbench ubuntu@<PUBLIC_IP>:/opt/dataworkbench/DataLens/backups/*.zip C:\Backups\
```

## 10.3 Restore

Only when the app is stopped and you want to roll back. Never restore into a
running database.

```bash
cd /opt/dataworkbench/DataLens
docker compose -f docker-compose.prod.yml down          # keeps the volume

# Find the real volume name (compose prefixes it with the project name):
docker volume ls | grep dataworkbench
# expected: dataworkbench_dataworkbench-data

# Restore inside a throwaway container using the same backend image:
docker run --rm \
  -v dataworkbench_dataworkbench-data:/data \
  -v "$PWD/backups":/backups \
  --entrypoint python \
  dataworkbench-backend:prod scripts/restore.py /backups/your-backup.zip --target /data --force

docker compose -f docker-compose.prod.yml up -d
```

**Verify:** sign in, datasets/experiments/conversations are back.

## 10.4 Recovery after a broken deployment

1. `docker compose -f docker-compose.prod.yml down` (never `down -v` unless you intend to delete data).
2. `git checkout <last-good-commit>`.
3. Restore the last backup if the database is damaged (10.3).
4. `docker compose -f docker-compose.prod.yml up -d --build`.
5. Re-run the acceptance tests.

---

# STAGE 11 — Updating the application

```bash
cd /opt/dataworkbench/DataLens
docker compose -f docker-compose.prod.yml exec backend python scripts/backup.py --output /tmp/pre-update
docker compose -f docker-compose.prod.yml cp backend:/tmp/pre-update/. ./backups/
git pull
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml logs --tail 30 backend    # migrations run at startup
```

Verify health + acceptance tests. Rollback: `git checkout <previous commit>` and
`up -d --build` again; restore the backup only if a migration damaged data.

---

# STAGE 12 — Publishing to your portfolio

1. **Screenshots:** run the app locally and capture (Windows: `Win+Shift+S`):
   dataset analysis overview, Cleaning Studio preview, ML comparison dashboard,
   compute/benchmarks, AI Assistant conversation. Save as PNG under
   `docs/screenshots/` in the repo if you like (they are not generated
   automatically).
2. **Demo dataset:** `examples/demo-churn.csv` is included and deliberately
   contains missing values, duplicates and inconsistent categories so every
   feature can be demonstrated.
3. **Safe demo experience:** never expose an instance without authentication.
   Options: (a) keep the instance private and share screenshots/video;
   (b) create a read-only demo user is *not* supported yet (single owner);
   (c) deploy a second instance with a known demo password on the owner account
   and reset it periodically, accepting that anyone can modify data. Option (a)
   is recommended.
4. **README:** add near the top:
   `Live demo: https://your-subdomain.duckdns.org` and
   `Source: https://github.com/habib-allahboukhtache-1/DataLens`.
5. **Short description:** "DataWorkbench - a self-hosted data science workspace:
   upload CSVs, profile and clean them, train ML models, and chat with a
   dataset-aware AI assistant."
6. **Stack summary:** Next.js 15 · TypeScript · Tailwind · TanStack Query ·
   ECharts · FastAPI · Polars · DuckDB · scikit-learn/XGBoost · SQLite ·
   Ollama/OpenAI-compatible/Gemini · Docker.
7. **Demo video checklist:** 60–90 s: landing → upload demo CSV → profile →
   quality → cleaning preview → apply → ML train → comparison → assistant
   question with tool chips → finish on the live URL.

---

# STAGE 13 — Final cost verification

1. Oracle console → **Billing & Cost Management** → confirm no charges.
2. **Compute → Instances:** only the Always Free A1 instance (2 OCPU/12 GB).
3. **Block storage:** total boot + block volumes ≤ 200 GB.
4. Confirm you never clicked **Upgrade** (the account remains Always Free).
5. No load balancer, no additional public IPs, no paid database instances were
   created.
6. Set a calendar reminder to check the Oracle console monthly (free offerings
   change).

**Do not delete the instance or boot volume unless you intend to lose all
data.** Deleting the VM and its volume removes the database, datasets and
artifacts. To stop temporarily without losing data, you may *stop* the instance
(Always Free tenancies: stopped instances keep the boot volume; you may still
hit the 7-day idle reclamation policy if it is not actually used).

---

# Appendix A — ARM64 compatibility verification

Verified in this repository with Docker buildx/QEMU emulation on an x86_64
Windows host (the VM itself is native ARM64 and builds natively, which is
faster than emulation).

| Check | Result |
|---|---|
| aarch64 wheel resolution (polars, duckdb, numpy, scipy, scikit-learn, xgboost, argon2-cffi, pydantic-core, nvidia-nccl-cu13) | All resolve |
| Backend image build (`linux/arm64`) | Verified (484 MB) |
| Frontend image build (`linux/arm64`) | Verified |
| Backend startup under ARM64 | Verified: `/api/v1/health` reported `status: ok` (database + storage ok) |
| Frontend startup under ARM64 | Verified: HTTP 200 with the DataWorkbench markup |
| ARM64 integration | Verified: CSV upload, profiling, quality report and correlations all succeeded |
| Full pytest suite under ARM64 | **Not run**: QEMU emulation is far too slow; the suite runs natively on x86_64 |
| GPU code on the VM | Not applicable (no GPU); CPU paths are used |
| Model artifacts | joblib pipelines are CPU-pinned, architecture-independent Python/NumPy data |

A genuine Linux-only bug was found and fixed during this verification
(`detect_cpu` imported the Windows-only `winreg` module without guarding it),
so profiling now works on Linux and ARM64.

# Manual checklist (tick as you go)

- [ ] GitHub commit to deploy identified
- [ ] Oracle account created (home region chosen)
- [ ] Always Free A1 VM running (2 OCPU / 12 GB / Ubuntu 24.04 ARM64)
- [ ] Ports 80/443 open in OCI security list
- [ ] SSH works from Windows
- [ ] Docker + Compose installed on the VM
- [ ] DuckDNS subdomain created and pointing at the VM
- [ ] `deploy/Caddyfile` domain + e-mail edited
- [ ] `.env` created from `.env.production.example`
- [ ] `docker compose -f docker-compose.prod.yml up -d --build` healthy
- [ ] HTTPS certificate issued
- [ ] Owner account created
- [ ] Gemini key configured and connection tested
- [ ] Acceptance tests passed
- [ ] Backup created and copied off-server
- [ ] No paid resource exists
