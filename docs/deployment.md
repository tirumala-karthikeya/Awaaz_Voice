# Deploying Awaaz

This covers going from the local Docker demo to a hosted environment. Phase 1 has not been deployed yet.

## Shape

```
Internet ──HTTPS──> reverse proxy (TLS, gzip, real client IP)
                      └──> web  (Next.js, port 3000)  ──>  api (FastAPI, port 8000, private)  ──>  Postgres (private)
```

With the live call:

```
browser ──wss + WebRTC──> LiveKit (Cloud, or your own server)  <──  agent worker (api image, target "agent")
                                                                        └──> Postgres (reads templates), AI providers
```

The browser connects to LiveKit directly with a token from `POST /api/v1/calls`; the agent connects out to LiveKit, so it needs no public port. Only the reverse proxy is public. The API and database must not be reachable from the internet; the browser only talks to the web container, which proxies `/api/v1/*` to the API.

Use HTTPS everywhere. Phones also need it for the microphone (voice notes and calls in Phase 2).

## Environment

API (`api/`):

| Variable | Notes |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg://user:pass@host:5432/awaaz` |
| `AUTH_SECRET` | 32+ random bytes (`openssl rand -hex 32`). With the development default the API logs a warning, and refuses to start once `DEMO_LOGIN` is off. Set it for every hosted environment, demo included |
| `DEMO_LOGIN` | `true` only for demo environments |
| `SESSION_DAYS`, `INVITE_DAYS` | How long a phone + PIN session lasts (30) and how long an invite or PIN-reset link works (7) |
| `AWAAZ_PUBLIC_URL` | The site's address, for the link `python -m app.scripts.invite_admin` prints (the first admin's invite) |
| `SAMPLE_REPORTS` | `true` only for a demo copy: loads about 3 months of made-up reports. Default `false`; turning it off removes sample reports at the next start and keeps real ones |
| `CORS_ORIGINS` | The site's public origin |
| `OPENROUTER_API_KEY`, `DEEPGRAM_API_KEY`, `SARVAM_API_KEY`, `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `ELEVENLABS_VOICES` | Optional; features that need a missing key are switched off with a reason (`GET /api/v1/system/features`) |
| `LIVEKIT_URL`, `LIVEKIT_PUBLIC_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | Live call. Leave empty to use the tap-to-answer call. `LIVEKIT_PUBLIC_URL` is what browsers connect to (`wss://…`); `LIVEKIT_URL` is what the agent uses. Never use the dev keys (`devkey` / `secret`) outside a laptop |
| `TURN_DETECTION` | `rules` (default): silence timed per question, in every language. `model`: adds LiveKit's end-of-turn model, which knows English and Hindi only, uses ~450 MB per agent and needs spare CPU |
| `CALL_MAX_MINUTES`, `AGENT_LOAD_THRESHOLD` | Live call length (default 10) and the CPU load (0 to 1, default 0.7) above which a worker stops taking new calls |
| `MODEL_VISION` | Vision model for photo reports (default `openai/gpt-4o-mini`) |

Web (`web/`):

| Variable | When | Notes |
|---|---|---|
| `NEXT_PUBLIC_SITE_URL` | **Build time** (Docker build arg) | Public origin, used for canonical links, robots.txt, sitemap and share images |
| `AWAAZ_API_URL` | Run time | Internal API address, e.g. `http://api:8000` |
| `AWAAZ_HTTPS` | Run time | `true` behind TLS: sends the HSTS header |
| `AWAAZ_LIVEKIT_URL` | Run time | The same value as the API's `LIVEKIT_PUBLIC_URL`, so the Content-Security-Policy lets the browser reach LiveKit. A `*.livekit.cloud` URL allows all LiveKit Cloud regions |
| `AWAAZ_INSECURE_COOKIE` | Run time | Leave unset in production, so the session cookie is `Secure` |
| `AWAAZ_LOGIN_PER_MINUTE`, `AWAAZ_API_PER_MINUTE` | Run time | Per-IP limits (defaults 10 and 240). Raise only for test runs |

Keep secrets in the host's secret store, never in the image or the repository. `.env` files are git-ignored.

## Reverse proxy duties

- Terminate TLS and redirect http to https.
- **Overwrite** `X-Forwarded-For` with the real client IP. The web app's rate limit trusts that header.
- Set `X-Forwarded-Host` to the public host. The web app's same-origin check compares it with the browser's `Origin`.
- Compress responses (gzip or brotli). The BFF passes API responses through uncompressed.

A Caddy example:

```
awaaz.example.org {
  encode zstd gzip
  reverse_proxy web:3000 {
    header_up X-Forwarded-For {remote_host}
    header_up X-Forwarded-Host {host}
  }
}
```

## Release

1. CI must be green (API tests, type check, lint, unit tests, build, dependency audits, Playwright and axe).
2. Build and tag images with the git commit: `docker build -t awaaz-web:<sha> --build-arg NEXT_PUBLIC_SITE_URL=https://… web/` and `docker build -t awaaz-api:<sha> api/`.
3. Take a database backup (below).
4. Deploy the new tags. Both images have health checks (`/health` on the API, `/robots.txt` on the web).
5. Smoke test: home page, sign in, one dashboard, save one form report.

**Rollback:** deploy the previous image tags. Phase 1 creates tables with `create_all` and never drops columns, so older images work against a newer database. Alembic migrations come before the first schema change that is not additive.

## Backups

```bash
pg_dump --format=custom --file=awaaz-$(date +%F).dump "$DATABASE_URL_PLAIN"   # nightly, keep 30 days
pg_restore --clean --dbname="$DATABASE_URL_PLAIN" awaaz-2026-12-08.dump        # restore
```

(`DATABASE_URL_PLAIN` is the URL without `+psycopg`.) Store dumps encrypted, outside the database host. Test a restore once a month.

## Monitoring

- Uptime checks on `/` and the API's `/health` (through the internal network).
- Logs: the API logs unexpected errors with details and returns a generic message to the user. Ship container logs to one place.
- Errors: Sentry (or similar) is optional. If added, scrub request bodies, because reports may contain names of adults.
- Watch AI provider spend. The API allows 20 AI turns per user per minute, and each user turn is capped at 4,000 characters.

## Not needed for the demo, needed before real data

- Real sign-in instead of demo users.
- Data processing agreements and India hosting with the AI providers.
- The privacy page reviewed and a contact address added.
- Rate-limit counters in Redis if more than one web container runs.

## Running the live call agent

- Build: `docker build --target agent -t awaaz-agent ./api`. Run it with the API's environment (database, provider keys, `LIVEKIT_*`). It registers with LiveKit as `awaaz-call` and takes calls; run two or more for spare capacity.
- Each call uses about one CPU core at peak (voice activity detection plus audio). LiveKit Cloud's free tier is enough for a demo.
- Give the agent CPU of its own. On a shared laptop its logs show "event loop blocked" and "process is unresponsive", which delay turns and break up audio.
- Set up a second speech provider for each language you can, so a call survives one provider failing (README, "Backups and timing").
- Watch where the time goes: `docker logs awaaz-agent-1 2>&1 | python -m app.tools.call_timings`.
- Check a deployment without a microphone: `python -m app.tools.call_smoke "I observed three classrooms"`, with sample answers only.
- The agent sets `record=False`: LiveKit keeps no audio or transcript. The room is deleted when the call ends.
