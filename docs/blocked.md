# Blocked

- **Language model features on the live app (28 December 2026):** OpenRouter answers 401. The
  `OPENROUTER_API_KEY` in Railway lacks its first part (`sk-or-v1-`). Plan, prior work, chat and the
  start page's routing fail until it is corrected. The same calls work locally.

## Solved

- **Deployment to Railway (28 December 2026):** works with a new project token. Checked on the live
  link: Gutenberg fails (AUC 0.97, 21 s), a planted leak fails, a random split passes, uploaded texts
  are in neither Railway log, a forged `X-Real-IP` does not get around the limits, and the counts
  survive a redeploy. Railway's request log keeps visitors' IP addresses, paths and times.
- **To check:** Railway stops reading `railway.json` on 1 January 2027. It should then still find the
  `Dockerfile` by itself, but the health check may have to be set in the dashboard.
