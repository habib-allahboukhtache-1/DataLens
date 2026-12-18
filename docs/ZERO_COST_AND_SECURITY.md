# Zero-cost deployment and security guardrails

**Honesty first:** "free" means the current free tiers of the services below,
not a guarantee. Providers change limits and can reclaim resources. This
deployment path uses no payment card at all.

## The zero-cost stack (no card)

| Service | What is free | Limits that matter here |
|---|---|---|
| **Your own PC** | Already owned | Must stay on while the site is public; electricity is the only cost |
| **Docker Desktop** | Free for personal use | No card |
| **Cloudflare quick tunnel** (`cloudflared`) | Anonymous HTTPS tunnel, no account | Random URL that changes on every restart; no SLA |
| **GitHub Free** | Public repository, Actions minutes for public repos | Do not put secrets in workflows |
| **Gemini API Free tier** | Per-project RPM / TPM / RPD limits, no billing account needed. Source: <https://ai.google.dev/gemini-api/docs/rate-limits> | Limits are per model and project, daily quota resets at midnight Pacific; exact numbers at <https://aistudio.google.com/rate-limit> |

There is **no card anywhere** in this path. The only service that could
require one is a cloud VM provider, and the manual does not use one.

### Why not a free cloud VM?

Every major always-on free VM (Oracle Always Free, Google Cloud e2-micro,
AWS free tier, Azure) requires a payment card for identity verification.
Oracle's Always Free allowance (2 OCPU / 12 GB ARM, 200 GB storage) is real
and documented, but it conflicts with "no card". Without a card the honest
options are: run on your own PC (this manual), or accept sleeping/limited
platforms that cannot persist this application's SQLite data.

## Actions that could cause charges (avoid them)

- Entering a payment card anywhere or clicking **Upgrade** on any account.
- Enabling billing on the Google Cloud project used for Gemini.
- Creating cloud resources "just to try" (out of scope of this manual).
- Buying a domain name (not required here).

## Protecting API keys

- The Gemini key lives only on the backend: SQLite settings plus a git-ignored
  server-side secrets file (best-effort `0600`; Windows relies on profile
  ACLs) or the `ASSISTANT_API_KEY` environment variable.
- It is never sent to the browser, never in `NEXT_PUBLIC_*`, never committed.
- Rotate: create a new key in AI Studio, save it in Settings, delete the old one.
- If leaked: delete the key in AI Studio; with no billing enabled the worst
  case is quota consumption.

## Protecting SSH / accounts

- GitHub and Google accounts: strong unique passwords + 2FA where offered.
- No SSH is used in the primary path; if you add a VM later, use key-only
  authentication (Appendix A of the manual).

## Restricting network access

- The tunnel is the only public entry point; it forwards to the local frontend
  on port 3000, which proxies `/api` to the backend.
- Owner authentication is mandatory; the API rejects anonymous requests.
- `ASSISTANT_ALLOW_PRIVATE_PROVIDER_URLS=true` is required to talk to a local
  Ollama, and metadata endpoints are always blocked by URL validation.

## Backing up data

- All state is in the `dataworkbench-public_dataworkbench-data` Docker volume.
- Weekly: create a backup (see the manual, STAGE 8) and copy the ZIP off the PC.
- Test one restore before you depend on it.
- Backups can contain the assistant API key - treat them as sensitive.

## What "free" does not mean

- It does not mean always reachable: your PC must be on and the tunnel running.
- It does not mean a stable URL: the quick-tunnel URL changes on restart.
- It does not mean unlimited: 12 GB-class PC resources and Gemini daily quotas
  are real limits.
