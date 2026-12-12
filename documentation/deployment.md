# Deploy the CityCare preview

The deployment entry point serves the compiled resident and officer site alongside FastAPI under the same origin. This release accepts sample sanitation reports. A saved report enters a local review queue and can be looked up with its private receipt.

## Verify a production build locally

From the project root, use Node.js 22 and Python 3.12.

```sh
(cd frontend && npm ci && npm run build)
.venv/bin/python -m uvicorn backend.serve:app --host 127.0.0.1 --port 8000
```

Open the local homepage at `http://127.0.0.1:8000/` and check `/api/health`. The resident site, officer workspace and Telegram bot use `data/citycare.sqlite3` by default. Both FastAPI entry points honor the same absolute `CITYCARE_DATABASE_PATH` environment variable. Run one live backend. The evaluation replay has a separate database and leaves Telegram intake disabled. To keep a smoke test isolated, set `CITYCARE_DATABASE_PATH` to an absolute path in a temporary directory before booting the app. For the historical demonstration and evaluation records, use the separate replay instructions in the README.

## Build and configure a hosted preview

```sh
docker build -t citycare-preview .
docker volume create citycare-data
docker run --rm --name citycare-preview \
  --env-file /path/to/private/citycare.env \
  --mount type=volume,source=citycare-data,target=/var/lib/citycare \
  -p 127.0.0.1:8000:8000 citycare-preview
```

- Set `CITYCARE_ALLOWED_HOSTS` to the intended hostname and `127.0.0.1` in the runtime environment. Include loopback for the container health check. Supply only hostnames, with no schemes or paths.
- Set `CITYCARE_OFFICER_TOKENS` using the format in the root `.env.example`, with separate strong tokens for each officer. Model provider credentials are optional for resident submission and tracking. They are needed when officers want to process reports with a live model.
- Put an HTTPS reverse proxy or managed ingress in front of the service. Enforce request size limits and rate limits at ingress, especially on submission, tracking and authentication routes. Use `/api/health` to monitor SQLite readiness.
- Start with one running application instance and one worker on persistent storage. The worker owns its processing and provider quota state. Back up SQLite within the hosting environment and rehearse restoring it before accepting reports on the hosted preview.
- Confirm that the homepage, sample intake, receipt download, private tracking, officer sign-in and expected failure responses work on the deployed hostname. The container starts with a fresh database unless an existing volume is attached.

The app limits accepted hosts, disables interactive API documentation in the hosted entry point, and prevents API responses from being cached. Hash-named build assets use long-lived caching. Runtime credentials and SQLite working files are outside the container build inputs.

## Gate for real resident use

Real resident intake requires city authorization and a defined officer queue, approved data handling and retention, individual officer access management, an operational response procedure, and traffic and recovery testing. Keep the sample intake and preview notice for the first hosted release. Actual dispatch and the handling of personal reports require a separate operational integration and approval.
