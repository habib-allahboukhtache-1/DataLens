# Zero-cost deployment and security guardrails

**Honesty first:** "free" here means the current free tiers of the providers
below, not a guarantee. Providers change limits and can reclaim resources.
Always Free resources are not unlimited, and Oracle explicitly documents that
idle Always Free compute instances may be reclaimed. Re-check the providers'
pages before relying on them.

## The zero-cost stack

| Service | What is free (verified source) | Limits that matter here |
|---|---|---|
| **Oracle Cloud Always Free** | Up to 2 OCPU / 12 GB total Ampere A1 ARM compute, 200 GB block storage, 10 TB/month outbound transfer, one VCN, Always Free networking. Source: <https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm> | Always Free compute must be in the tenancy's home region. Idle instances (CPU/network/memory < 20 % for 7 days) may be reclaimed. Block storage is shared across boot + block volumes. |
| **DuckDNS** | Free dynamic DNS subdomain; update API returns `OK`/`KO`. Source: <https://www.duckdns.org/spec.jsp> | Single subdomain per name, no SLA. |
| **Let's Encrypt (via Caddy)** | Free TLS certificates, auto-renewed. | Rate limits on repeated issuance failures. |
| **Gemini API Free tier** | Free usage tier with per-project RPM / TPM / RPD limits. Source: <https://ai.google.dev/gemini-api/docs/rate-limits> | Limits are per model and per project, not per key. Daily quota resets at midnight Pacific. Exact numbers are shown at <https://aistudio.google.com/rate-limit>. No card on file = no way to be charged. |
| **GitHub Free** | Public repository, Actions minutes for public repos. | Do not put secrets in workflows. |

> A payment card is typically required by Oracle for identity verification at
> sign-up. That is not a charge, but it means an accidental paid resource
> *could* be billed. The guardrails below exist for that reason.

## Actions that can cause charges (avoid all of them)

- Clicking **Upgrade** / converting the account to Pay As You Go.
- Creating compute shapes other than `VM.Standard.A1.Flex` (≤ 2 OCPU / 12 GB
  total) or `VM.Standard.E2.1.Micro`.
- Creating Always Free resources **outside the home region** (block volumes
  there are billed).
- Exceeding 200 GB of block storage or keeping more than 5 volume backups.
- Extra public IPs, paid load balancers, paid databases, Object Storage above
  the free allowance.
- Leaving a Free Trial with paid resources running after credits expire.
- Google: enabling billing on the Gemini project (never needed here).

## Resources you must never provision for this project

GPU instances, OCI Autonomous Database instances you don't need, extra compute
instances beyond the free allowance, Kubernetes clusters, paid load balancers,
paid object storage beyond the allowance, Oracle paid support.

## Monitoring usage

- **Oracle:** Console → Billing & Cost Management (monthly), plus
  Governance & Administration → Limits, Quotas and Usage for the A1 allowance.
- **Gemini:** <https://aistudio.google.com/rate-limit> and the usage page in AI
  Studio.
- **Disk on the VM:** `df -h` and `docker system df` weekly.
- A monthly 10-minute check of all consoles is the practical safeguard.

## Protecting API keys

- The Gemini key lives only in the backend (SQLite settings + server-side
  secrets file) or in the environment. It is never sent to the browser,
  never put in `NEXT_PUBLIC_*` variables and never committed.
- On the VM: `chmod 600 /opt/dataworkbench/DataLens/.env`.
- Rotate a key by creating a new one in AI Studio, saving it in Settings, then
  deleting the old one.
- If a key leaks: delete it in AI Studio immediately (the account's quota is
  the worst damage in the free tier, since no billing is enabled).

## Protecting SSH

- Use an ed25519 key, never a password.
- `PasswordAuthentication no`, `PermitRootLogin no`.
- Keep the private key on your PC only; back it up securely.
- OCI security list: allow port 22 only from your IP if possible
  (source `your-ip/32` instead of `0.0.0.0/0`).
- ufw + fail2ban are enabled by the bootstrap script.

## Restricting network access

- Public ports: 22, 80, 443 only (OCI security list + ufw).
- 3000/8000 are published only for local development, not in
  `docker-compose.prod.yml`.
- `TRUSTED_HOSTS` and `CORS_ORIGINS` are set to your real domain.
- Provider URLs: with `ASSISTANT_ALLOW_PRIVATE_PROVIDER_URLS=false` in the
  production compose, the assistant cannot be pointed at private networks;
  metadata endpoints are always blocked.

## Backing up data

- The single Docker volume holds everything (`/data`).
- Daily automatic backup via cron (manual STAGE 6.4) + copy off-server weekly
  with `scp`.
- Test a restore once before you have real data you care about.
- Backups contain the assistant API key unless `--exclude-secrets` is used:
  store them as sensitive files.

## What "free" does not mean

- It does not mean guaranteed forever. Oracle can reclaim idle instances;
  Gemini limits change; DuckDNS has no SLA.
- It does not mean unlimited: 12 GB RAM, 2 ARM cores, 200 GB disk and Gemini's
  daily request quotas are real limits of this deployment.
