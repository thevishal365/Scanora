# GitHub release checklist

Check deployment triggers for the specific branch and pull request before publishing a reviewed change. Treat a GitHub code release and a public product launch as separate approvals. The original release candidate is recorded in the [stabilization audit](final-audit-report.md).

## Before pushing or opening a pull request

- Confirm **Render**’s linked branch and Auto-Deploy mode, including “After CI Checks Pass”. Check service previews, any linked Blueprint preview or sync settings, and deploy hooks. Confirm the proposed branch and pull request cannot trigger a deployment. [Render auto deploys](https://render.com/docs/deploys) · [Render previews](https://render.com/docs/preview-environments)
- Confirm **Netlify**’s production branch, permitted branch deploys, Deploy Previews, build status, auto-publish and build hooks. A review branch may deploy, and a pull request may create a preview even when the production branch stays untouched. Confirm the proposed actions are deployment-free. [Netlify deploy contexts](https://docs.netlify.com/deploy/deploy-overview/) · [Stopping builds](https://docs.netlify.com/build/configure-builds/stop-or-activate-builds/)
- Check **GitHub** for deployment integrations, webhooks, externally managed workflows and protected environments. The checked-in workflow performs offline quality checks on pull requests and pushes to `main`. It contains no deployment or release job.
- Review history and staged content for private information. Stage the approved change set and confirm that all report fixtures are synthetic. Keep actual environment files, local evaluations, and real-report artifacts out of the commit.

## Verify the release candidate

After staging the reviewed paths, check the active branch, destination, and exact proposed changes.

```sh
git status --short --branch
git remote get-url origin
git diff --cached --name-status
git diff --cached --check
git diff --cached
python tools/check_secrets.py
```

Review for development overrides, environment values, installed dependencies, caches, generated builds, raw evaluation output, and report files outside the approved synthetic fixtures. Keep the dependency locks and reviewed QA evidence. Recheck the staged diff after any branch update or rebase. A Git dry-run helps validate the destination and permissions. Dashboard checks establish deployment behavior.

After an approved push, confirm the reviewed SHA on GitHub. Inspect **Offline quality gates** for that commit, including tests, fixture evaluations, dependency checks, the Netlify artifact, the Chromium suite, and the Render native smoke test. Check the hosting dashboards for the expected preview or production deployment status. Public launch requires the separate [readiness gates](production-readiness.md).
