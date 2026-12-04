# Scanora Phase 5 implementation

The existing chat sends a broad analysis payload on each turn, accepts browser history as model turns and falls back to provider text when JSON is malformed. It has no validated citation contract. Retry targets messages by text, so identical questions are hard to distinguish. Phase 4's owned analysis snapshot and browser-local source viewer supply the foundation for the new conversation path.

1. Preserve the Phase 4 offline gate and capture the previous chat in Chromium. Keep conversations in browser memory and bind each generation to the owned analysis version and a stable request ID.
2. Select a bounded set of authorized measurement rows and pass them separately from history and the current question. Use a strict buffered response contract. Resolve citations against the selected evidence and render numerical fields from stored rows.
3. Keep the results workspace and source dialog. Add contextual suggestions, a finding scope, validated citation controls, safe readable Markdown and message actions. Retain previous answers on failed regeneration and retain the current report during retry.
4. Verify protected sessions, cancellation races, uncertainty, citations, formatting and multilingual rendering. Record deterministic offline scenario results and browser evidence. Live provider behavior remains outside the authorized test scope.
