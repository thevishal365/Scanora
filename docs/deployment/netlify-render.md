# Netlify frontend and Render backend

The selected release path is a Netlify static frontend with direct HTTPS API calls to a Render web service using Native Python. The repository records the existing Netlify site as `https://scanora-ai.netlify.app`. Confirm the actual frontend domain, backend URL, Render runtime, and build settings in the dashboards before release. The API hostname and dashboard configuration were unavailable for this audit.

## Render Native Python

| Dashboard setting | Value for the reviewed artifact |
| --- | --- |
| Runtime | Python 3 |
| Root directory | `backend` |
| Build command | `python -m pip install -r requirements.txt` |
| Start command | `python -m serve_production --render` |
| Python version | `PYTHON_VERSION=3.14.10` |
| HTTP health check | `/api/health` |
| Production and TLS origins | `SCANORA_ENV=production` and `SCANORA_ALLOWED_ORIGINS` set to the exact approved Netlify HTTPS origins |
| Controlled validation | `SCANORA_PROVIDER_ENABLED=0`, with no Gemini credentials needed |
| Topology | One instance, no autoscaling. `WEB_CONCURRENCY=1` and `SCANORA_REPLICAS=1`. |

The launcher reads Render’s `PORT`, binds to `0.0.0.0`, runs one worker, and serves the API independently of a frontend build. The health endpoint returns 200 when the process is running. `/api/ready` returns 503 while provider dispatch is disabled. Use health for Render’s deployment and restart probes. The readiness check performs no provider calls. [Render web services](https://render.com/docs/web-services) · [Python version](https://render.com/docs/python-version) · [Health checks](https://render.com/docs/health-checks)

Leave `SCANORA_TRUSTED_PROXIES` empty until the exact trusted peer addresses and how the edge sanitizes forwarding headers have been verified. A shared proxy address can group multiple visitors into the same IP rate bucket. Verify legitimate multi-client use and ingress rate protection before launch. The backend also enforces per-session and process-wide limits. A restart, redeploy, or routing cutover ends process-local sessions. Confirm the instance plan’s memory, cold-start behavior, ingress upload and response handling, and shutdown timing against the application’s budgets. [Render edge architecture](https://render.com/articles/how-render-handles-ddos-attacks) · [Deploy lifecycle](https://render.com/docs/deploys)

## Netlify

Root `netlify.toml` selects `frontend` as the base directory, `npm run build` as the build command, `dist` as the publish directory relative to the base, and Node 22.23.5. Builds use the committed npm lockfile. For local reproduction run `npm ci` in `frontend`. Set the public `VITE_API_BASE_URL` build variable to the exact HTTPS Render origin, with no path, query or user information. Netlify builds fail if it is missing. These builds emit `dist/_headers`, with the API origin in `connect-src`, and allow the same-origin PDF worker and browser-local previews. Confirm Netlify serves that policy on the published HTML. Keep provider credentials in Render’s protected server environment. [Netlify build settings](https://docs.netlify.com/build/configure-builds/overview/) · [Custom headers](https://docs.netlify.com/manage/routing/headers/)

The SPA has one document entry point and no client-side path router. The build has no catch-all rewrite. A request sent to Netlify’s `/api/*` should return a static-site error. The actual API goes to Render. Scanora sends a bearer via `Authorization`, omits cookies and credentials mode, and rejects redirects. Render’s application allows only expressly configured origins and the required authorization, content and task headers. API responses use `Cache-Control: no-store`.

Netlify proxy rewrites are supported by the platform. They would add proxy timeout, upload forwarding, caching, authorization header, and error propagation checks to this application's upload and chat paths. Direct requests avoid that extra hop. The Phase 6 container, Compose and NGINX files remain an optional same-host deployment path with a distinct start mode. Docker is unnecessary for the selected Native Python path. [Netlify rewrite and proxy behavior](https://docs.netlify.com/manage/routing/redirects/rewrites-proxies/)

## Dashboard validation before hosted tests

1. Confirm runtime, root, commands, Python and Node versions, published origin, provider disablement, and one instance. If Render currently uses Docker, record the actual settings and reconcile the change during a separately approved release.
2. Check both sites’ linked repository, production branch, auto-deploy, branch deploys, previews, build hooks, and any inherited provider environment variables. [GitHub release checklist](../github-release-checklist.md)
3. On an approved staging target, verify HTTPS, the HTML CSP, allowed and denied CORS preflights, no-store API responses, anonymous sessions, and safe errors against the disabled backend. Verify TLS redirects at the browser boundary while keeping the configured API origin on final HTTPS.
4. Use only synthetic files until provider use is approved. On an authorized mock or controlled evaluation target, verify upload boundaries, status polling, cancellation, analysis and chat timeouts, and rollback. Review memory, process replacement, and logging. Choose separately authorized live evaluation before considering public use.
