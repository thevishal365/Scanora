# Phase 6 browser and accessibility QA

The release harness serves the compiled build on localhost with the production content security policy and a fake Gemini SDK. All selected documents and conversations are synthetic. The browser blocks navigation and requests to external origins during the checks.

| Engine | Result | Scoped axe audits | Evidence |
| --- | --- | --- | --- |
| Chromium | Passed | 12 with zero violations | [320 px chat](chromium/answer-320.png), [PDF citation](chromium/citation-original.png) |
| Firefox | Passed | 12 with zero violations | [320 px chat](firefox/answer-320.png), [PDF citation](firefox/citation-original.png) |
| WebKit | Passed | 12 with zero violations | [320 px chat](webkit/answer-320.png), [PDF citation](webkit/citation-original.png) |

## Coverage

- Chromium, Firefox, and WebKit run the same Playwright scenarios. Widths are 320, 390, 768, 1024, and 1440 CSS pixels. The Firefox process needed to run outside the Windows shell sandbox to start its tab subprocess. Playwright WebKit provides engine-level evidence. Actual Safari remains unverified.
- The harness checks landing, rejected file selection, synthetic drag-and-drop, analysis progress and stop, findings and search, native PDF citation and original, image verification messaging, partial analysis and report retry, chat cancellation and retry, English, Hindi and Hinglish, replacement confirmation, clear session, and expiry. The clipboard assertion uses a stub.
- Automated accessibility checks use axe WCAG 2/2.1/2.2 A and AA tags on selected views. Keyboard actions separately check the skip link, search input, modal Tab and Shift+Tab, Escape, and focus restoration. WebKit's skip-link check uses programmatic focus followed by Enter because the local runner skipped links in sequential focus navigation. Expanded keyboard QA found that native dialog focus could leave the document during wraparound. The dialog now wraps between enabled visible controls.
- Narrow reflow, long Markdown, reduced motion, and a simulated 200% zoom case were exercised. System browser zoom, forced-colors modes, physical input, and an actual screen reader still need dedicated testing. Accessible names, roles, statuses and dialogs were checked with browser locators, which provide partial semantic evidence.

## Reproduce the engine checks

Build with `npm ci` and `npm run build` in `frontend`. Use Playwright 1.63.0 and axe-core 4.14.1 in a temporary tool directory. Install the requested Playwright browser binaries. Start a fresh server per engine so the deterministic partial-result fixture starts in the same state.

```sh
cd backend
python -m evaluation.qa_server --port 8184 --chat-fixtures --production-policy \
  --dist ../frontend/dist --fixtures /tmp/scanora-fixtures
```

From the repository root, set `SCANORA_QA_FIXTURES` to the fixture directory, `SCANORA_QA_PLAYWRIGHT` to the Playwright package directory, `SCANORA_QA_AXE` to the axe script, and `SCANORA_QA_OUTPUT` to a temporary screenshot directory. Set `SCANORA_QA_ENGINE` to `chromium`, `firefox`, or `webkit` and run `node docs/qa/phase-5/run.cjs`. The default URL is `http://127.0.0.1:8184`.

For the final audit split-origin check, build the Netlify frontend for a loopback HTTPS API origin and serve the compiled files with the generated `_headers`. Run the mock API separately with its own loopback port, `--ssl-certfile` and `--ssl-keyfile` for a local-only certificate, and `SCANORA_ALLOWED_ORIGINS` set to the frontend origin. Set `SCANORA_QA_URL` and `SCANORA_QA_API_URL` to the two loopback origins. `SCANORA_QA_LOCAL_TLS=1` lets the runner accept the fixture certificate.

## Physical device and assistive-technology checklist

- Run the upload and original-source flows on Android Chrome and iOS Safari. Check the native picker, camera selection where available, touch controls, and malformed or unsupported files.
- Open the software keyboard in a long thread. Check composer, send and stop controls, viewport changes, safe areas, scrolling, and portrait to landscape transitions.
- Navigate results and citations at browser zoom and increased OS text size. Check PDF and image navigation, reference-range text, dialogs, clipboard permissions, and expiry.
- Use Narrator or NVDA on desktop, VoiceOver on iOS and TalkBack on Android. Record status and error announcements, heading order, row context, printed ranges, communication of conflicts, citations, focus restoration and chat announcement frequency. Record platform and browser versions.

All checklist scenarios use synthetic reports and provider mocks until separately authorized.
