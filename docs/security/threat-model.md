# Scanora threat model

## Assets and boundaries

The browser holds selected documents, results, chat messages and anonymous session credentials. The TLS edge passes authorized requests to one local backend process. The backend validates uploads, may spool multipart data temporarily, and sends document content or selected report evidence and chat inputs to Gemini. Gemini output, PDF contents and document metadata are untrusted. Native PDF text checks and deterministic medical classification run inside the backend. Only the authorized browser opens its retained original document.

| Risk | Control and residual exposure |
| --- | --- |
| Disclosure across sessions | Opaque bearer tokens, owner checks on tasks, contexts and cancellation, no-store responses and expiry. A stolen bearer credential can be replayed before expiry. |
| Spoofed client address | Trusted proxy IP allowlist and ingress replacement of forwarded headers. A direct origin bypass or shared trust subnet can defeat IP accounting in a misconfigured deployment. |
| Browser execution and framing | Production CSP, browsing permissions restrictions, structured citations and inert Markdown links. Inline styles are needed for report markers and composer resizing. |
| Excessive uploads and parser work | Byte, file, image, PDF and concurrent work caps. Temporary file I/O and image expansion still consume finite host resources. |
| Anonymous provider cost abuse | Per-session and process attempt ceilings, rate and concurrency limits, cooldown, explicit provider-disable switch. Restart resets local budgets and multiple instances would each have independent limits. |
| Prompt injection or incorrect medical output | Strict schemas, bounded context, deterministic citations and independent verification status. Model behavior, clinical accuracy and multilingual safety require live review. |
| Secrets or medical data in logs | Synthetic credentials in tests, disposable deployment secrets, opaque request IDs, low-cardinality counters and ingress access logs disabled. Provider retention is governed separately. |
| Session loss during deploy | Single process owns all temporary state. Restart or rollback discards sessions. Keep deployment single replica and communicate interruption. |

See the [retention and privacy review](data-flow-and-retention.md) and [release gates](../production-readiness.md).
