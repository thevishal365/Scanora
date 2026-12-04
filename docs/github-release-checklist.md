# GitHub release checklist

**Recommendation** — push only after the dashboard trigger checks below. Use a review branch and keep the public release decision separate.

The checked-out branch is `main`, and the locally recorded `origin/main` points to `10be755`. The configured remote is `https://github.com/thevishal365/Scanora.git`. Confirm server-side branch mappings and current remote state before creating the review branch. Proposed branch `release/scanora-2.0-rc1`. Proposed commit message `chore: finalize Scanora 2.0 stabilization and release readiness audit`.

## Before pushing or opening a pull request

- Confirm **Render**’s linked branch and Auto-Deploy mode, including “After CI Checks Pass”. Check service previews, any linked Blueprint preview or sync settings, and deploy hooks. Confirm the proposed branch and pull request cannot trigger a deployment. [Render auto deploys](https://render.com/docs/deploys) · [Render previews](https://render.com/docs/preview-environments)
- Confirm **Netlify**’s production branch, permitted branch deploys, Deploy Previews, build status, auto-publish and build hooks. A review branch may deploy, and a pull request may create a preview even when the production branch stays untouched. Confirm the proposed actions are deployment-free. [Netlify deploy contexts](https://docs.netlify.com/deploy/deploy-overview/) · [Stopping builds](https://docs.netlify.com/build/configure-builds/stop-or-activate-builds/)
- Check **GitHub** for deployment integrations, webhooks, externally managed workflows and protected environments. The checked-in workflow performs offline quality checks on pull requests and pushes to `main`. It contains no deployment or release job.
- Review the local history and staged content for private information and confirm that new data artifacts are synthetic. Stage the approved Phase 1–6 and final audit work only. The audit found no candidate credentials in its scoped scans. Keep the server's actual environment and all local or real-report artifacts out of the commit.

## Proposed Git commands for the operator

Run the staging commands after reviewing the listed paths. The workspace holds the earlier phase work alongside the audit. Drop or narrow paths that include changes outside the approved release.

```sh
git status --short
git remote get-url origin
git switch -c release/scanora-2.0-rc1
git add -- .env.example .gitignore .dockerignore Dockerfile DESIGN.md README.md netlify.toml
git add -- backend/ frontend/ deploy/ .github/workflows/ tools/check_secrets.py
git add -- docs/
git diff --cached --name-status
git diff --cached --check
git diff --cached
python tools/check_secrets.py
git commit -m "chore: finalize Scanora 2.0 stabilization and release readiness audit"
git push --dry-run origin HEAD:refs/heads/release/scanora-2.0-rc1
git push --set-upstream origin HEAD:refs/heads/release/scanora-2.0-rc1
```

Review the staged list for development overrides, ignored environment values, `node_modules`, virtual environments, caches, generated `dist`, raw evaluation logs, and report files outside the approved synthetic fixtures. Keep npm and Python locks and reviewed QA screenshots. Inspect the current staged diff after any branch action or rebase. A Git dry-run helps validate the destination and permissions. Dashboard checks establish deployment behavior.

After an approved push, confirm GitHub shows the reviewed SHA. If the pull request is also cleared against preview triggers, open it and inspect the **Offline quality gates** run. Confirm the backend and frontend suites, extraction and chat fixtures, dependency audits, Netlify build, Chromium suite, and Render native smoke finish. Verify the Netlify and Render deployment dashboards show the expected absence of new production or preview deployments. Public launch requires the separate [readiness gates](production-readiness.md).
