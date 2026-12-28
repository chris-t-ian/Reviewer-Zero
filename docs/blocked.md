# Blocked

Nothing at the moment.

## Solved

- **Deployment to Railway (28 December 2026):** works with a new project token. Checked on the live
  link: Gutenberg fails (AUC 0.97, 21 s), a planted leak fails, a random split passes, uploaded texts
  are in neither Railway log, a forged `X-Real-IP` does not get around the limits, and the counts
  survive a redeploy. Railway's request log keeps visitors' IP addresses, paths and times.
- **OpenRouter key on Railway (28 December 2026):** was incomplete, now corrected. Plan (6 s), prior
  work (47 s), chat and routing work on the live link, and the ideas are not in the log.
- **To check:** Railway stops reading `railway.json` on 1 January 2027. It should then still find the
  `Dockerfile` by itself, but the health check may have to be set in the dashboard.
