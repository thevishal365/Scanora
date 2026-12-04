# Release and operations runbook

## Topology and configuration

Use the [Netlify and Render guide](../deployment/netlify-render.md) for the selected release. Run one native Python instance on Render and serve the frontend on Netlify. Apply the dashboard trigger checks in the [GitHub release checklist](../github-release-checklist.md) before pushing or opening a pull request.

### Optional self-hosted topology

- Use one Linux host and one replica with one Uvicorn worker behind a same-host TLS reverse proxy. The API binds to loopback port 8000. Limit other host processes that can connect to the trusted loopback listener. A restart or host failure ends all active sessions. Horizontal scaling requires a separately designed ownership and state layer.
- Use the locked build at the repository root. Record the commit, dependency versions, resulting image digest, configuration revision, and ingress revision alongside the release. The supplied Compose template targets Linux host networking and the container runs unprivileged with a read-only root filesystem, bounded temporary storage, and memory and PID limits.
- Inject production settings through a protected environment file with restricted operator access or through your secret manager. Set `SCANORA_ALLOWED_ORIGINS` to exact HTTPS origins and leave `VITE_API_BASE_URL` unset for the same-origin artifact. Keep `SCANORA_PROVIDER_ENABLED=0` during infrastructure verification. The deployment environment controls the switch. Keep API credentials out of image layers, browser bundles, CLI histories, and logs.
- Install both NGINX templates on the staging host, replace the example hostname and certificate paths, and run `nginx -t`. Validate TLS, HTTPS redirection, host matching, HSTS, CORS, and actual header forwarding. Verify external access is limited to the ingress and the API is unreachable directly. Review any additional intermediary for request buffering, content logging, unintended caching, and header rewriting. [NGINX proxy directives](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)

## Controlled release and rollback

1. Run the offline checks in the [audit report](../final-audit-report.md) and verify CI for the release revision. Validate the Netlify artifact and the Native Python launcher using the deployment guide. For the optional container path, set `SCANORA_ENV_FILE` to the protected deployment configuration path. Validate `docker compose -f deploy/compose.yaml config --quiet` and build with `docker compose -f deploy/compose.yaml build` in an approved environment.
2. At the approved test target, confirm `/api/health` returns 200 and `/api/ready` returns 503 while Gemini is disabled. Readiness reflects local configuration and lifecycle. It performs no paid availability probe. Check index assets, API cache headers, CORS and authentication with synthetic requests. Exercise medical-report workflows using the mocked artifact or a separately authorized synthetic provider evaluation.
3. Deploy only after the [release gates](../production-readiness.md) permit it. Announce that active sessions expire during replacement. Record the previously reviewed frontend and backend deployment revisions plus compatible protected settings. For self-hosting record image digests and ingress configuration.
4. If the new build fails smoke checks or increases error rates, contain new traffic, capture sanitized health and timing signals, and restore the previous compatible builds and configuration. Run the smoke checks again. Users start fresh sessions after rollback. [Render rollbacks](https://render.com/docs/rollbacks)

To reproduce the local smoke test from a checkout, build the frontend, set `SCANORA_STATIC_DIR=../frontend/dist`, `SCANORA_ENV=production`, `SCANORA_ALLOWED_ORIGINS=https://scanora.example`, and `SCANORA_PROVIDER_ENABLED=0`. Run `python -m serve_production` from `backend` and check the index, health, readiness, and authenticated route behavior at `http://127.0.0.1:8000`. Use the production ingress test for certificate and forwarded-address evidence.

## Operational signals

Collect restricted service logs from stdout and service lifecycle status from the host. Aggregate API status and duration, analysis and chat outcomes, provider attempts and retries, and billed token data when present. Watch memory and CPU externally through the container runtime. Keep labels low-cardinality. Count errors using the category fields and time interval. Give operators read access where needed and set a retention period before launch. Verify deployed log collection with synthetic activity before activation.

## Incident actions

| Incident | Diagnose and contain | Recovery check |
| --- | --- | --- |
| Provider unavailable or returns malformed replies | Check upstream status and sanitized provider outcomes, cooldowns, and status code mix. Maintain the request budget and disable dispatch if needed. | Validate a synthetic workflow under separate live-evaluation authorization. Confirm partial results and user recovery messages. |
| Provider quota or budget exhausted | Check the rolling attempt cap, per-session attempts, provider account quota, and token counts. Review costs separately in the provider account. | Confirm admission resumes after the window or recover with a reviewed config. Account or budget changes need authorization. |
| High memory or slow service | Check process and temporary storage utilization, task pressure, overload responses, and file composition using synthetic fixtures. Gate new traffic before restarting a struggling instance. | Confirm healthy startup, no orphaned process and normal capacity responses. Compare with synthetic release benchmark. |
| Suspected exposure or credential compromise | Isolate ingress, disable dispatch, record times and safe category evidence, restrict access, and use the approved incident escalation process. | Rotate affected credentials through the authorized secret owner, investigate environmental copies, validate containment with synthetic data, and follow applicable notification decisions. |
| Deployment failure | Capture readiness status, image digest, ingress revision, and sanitized startup error categories. Check for topology or configuration mismatch. | Roll back and verify the known-good release and TLS path. |
| Concern about an incorrect medical explanation | Route to the approved safety owner. Record the category and release revision. Use approved handling for any report offered by the user. | Reproduce with synthetic content and verify the correction. Escalate potentially harmful behavior to qualified reviewers and suspend the affected workflow if required. |
