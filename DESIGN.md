---
version: 2.0.0
name: Scanora Design System
direction: Calm Clinical Editorial
---

# Scanora Design System

Scanora helps people read and ask questions about their medical reports. The interface combines serif headings, a sage canvas, slate text and restrained teal controls. Use spacing, type and dividers to clarify the next action. Keep supporting information close to the operation it explains.

## Color

`frontend/src/index.css` owns the tokens. Tailwind aliases such as `text-scanora-text` and `text-scanora-primary` resolve to the shared ink and brand colors.

| Role | Token suffix | Value |
| --- | --- | --- |
| Canvas | `canvas` | `#f5f8f7` |
| Panel / quiet surface / recessed surface | `surface` / `surface-subtle` / `surface-muted` | `#ffffff` / `#f9fbfa` / `#eaf2ef` |
| Text / supporting text / captions | `ink` / `muted` / `faint` | `#17324d` / `#4c6674` / `#586f7d` |
| Hairline / inner divider / control boundary | `border` / `border-subtle` / `control-border` | `#d6e3e0` / `#e4ede9` / `#718782` |
| Primary action / hover / tint | `brand` / `brand-hover` / `brand-soft` | `#086d78` / `#075763` / `#e6f3f5` |
| Application success | `success` / `success-soft` / `success-border` | `#2f725b` / `#ecf7f1` / `#c4e6d6` |
| Application error | `error` / `error-soft` / `error-border` | `#a63d3d` / `#fff0ef` / `#fad1ce` |
| Medical attention | `attention` / `attention-soft` / `attention-border` | `#a96324` / `#fff4e7` / `#f3d5b5` |

Pending and informational notices use slate on recessed sage. Disabled actions use muted text and a light border or a dimmed inactive state. Use status language as well as color. Application errors use muted red. Medical findings use explicit language such as “Above the provided reference range” or “Flagged in the report.” A value outside its printed range alone does not establish a diagnosis.

## Brand mark

The Report Insight mark pairs a deep teal (#086D78) document with a turquoise (#14B8A6) magnifying glass. The background and lens are transparent. The uppercase wordmark uses the system sans stack in primary teal. Georgia carries editorial headings.

| Asset | Use |
| --- | --- |
| [SVG master](frontend/public/favicon.svg) | Header and scalable favicon |
| [16 px PNG](frontend/public/favicon-16x16.png) and [32 px PNG](frontend/public/favicon-32x32.png) | Raster browser fallbacks |
| [ICO](frontend/public/favicon.ico) | 16, 32, and 48 px browser fallbacks |
| [180 px Apple touch icon](frontend/public/apple-touch-icon.png) | Transparent Report Insight symbol |

Regenerate the raster variants from the SVG master when the mark changes. Update the icon cache version in both [the header component](frontend/src/components/ScanoraBrand.jsx) and [the HTML icon declaration](frontend/index.html) together.

## Type, spacing and layout

Georgia with a local serif fallback carries display, workspace and results headings. The system sans stack handles body text, forms and controls. Both resolve locally and work without a remote font request. In standard 16 px environments, the display is 32–48 px in the single-column layout and 48–58 px in the desktop layout. Workspace/dialog headings are 22–30 px. Body text is 16 px, labels are 14 px and captions are 13 px. File sizes and counts have tabular numerals. Use balanced headings and natural wrapping for filenames and medical terms.

The spacing scale is 4, 8, 12, 16, 24 and 32 px. Panels use a 12 px radius, controls use 8 px and small file markers use 4 px. Hairlines define groups. A shallow shadow is reserved for the floating chat composer. Use a minimum 44 px target for buttons and icon actions, with 48 px for primary upload actions. Keyboard focus uses a solid teal 3 px outline with a 2 px offset. A focused chat textarea draws the same focus ring around its composer.

| Width | Layout |
| --- | --- |
| 320–767 CSS px | Single column with 16 px page gutters and natural document scrolling. |
| 768–1023 CSS px | Single column with 24 px gutters and a workspace capped at 39 rem. |
| 1024 CSS px and wider | 32 px gutters. The editorial introduction and upload workspace align within the 70 rem frame. Adding rows extends the workspace downward. |
| Results and chat | Results workspace up to 65 rem with a single reading column for measurements and sources. The composer is sticky within the chat and accounts for safe-area insets. |

## Scoped patterns

- **Application shell.** Keep the Report Insight symbol centered above the Scanora wordmark, a keyboard skip link, a real header landmark and one main landmark. Before a session starts, show Overview, How it works, About, and Privacy in that order. Group them under Menu through 40rem. Privacy opens the Data & Privacy dialog and regains focus after dismissal. Show Clear Session when an analysis or session is active.
- **Homepage.** Keep the upload workspace first. Follow it with three illustrated steps under How Scanora works, the About Scanora section, and five expandable frequently asked questions. Respect reduced motion for section links. The footer pairs the current copyright year on the left with "Created by [Vishal](https://x.com/thevishal365) with LLMs." on the right.
- **Upload workspace.** The empty state offers one Choose files button and a drag-and-drop area. Show supported formats and file limits beside the chooser. After files are selected, Add reports and Clear files are secondary controls. The primary action names the selected report count. Keep the processing disclosure visible before analysis starts.
- **File rows.** Show an undistorted, lazy-loaded image thumbnail or a PDF marker, full wrapping filename, format, size and a named Remove action. Fall back to a file marker when the image fails. Create image object URLs for the selected rows and revoke them on removal, preview failure, or unmount.
- **Progress and recovery.** Use the same workspace for starting, uploading, queued and processing states. Change the status when the actual task phase changes, show the number of selected reports and offer a labeled Stop analysis action. Show the pending cancellation message before the server replies. Keep selected files available after cancellation, recoverable errors or expiry. Place file and analysis errors beside the relevant controls.
- **Dialogs.** Use native modal dialogs with a plain title, explanation and action row. Focus Cancel first in replacement and deletion dialogs. Escape dismisses idle dialogs, and focus returns to the opener if it is still mounted. The replacement and Clear Session actions retain the Phase 1 deletion and cancellation guarantees.
- **Results and chat.** Put the overview before Findings, All results and Source documents. Group rows by the validated source report and label repeated measurements by their group. Count each measurement once in the overview, with separate totals for original flags and disagreements. Show the original value, unit and reference text alongside the deterministic status. Show text for every comparison and use the range graphic only for eligible exact values and intervals. All results retains all rows through search, filters and pagination. Staged attachments precede chat. Explain this finding prepares a draft in the existing chat composer and lets the user review it before sending.
- **Sources.** Attribute page numbers and evidence text to extraction. Use a focus-managed dialog for originals, keep filenames wrapping, and provide a local file download when available. Original files live in the current browser result and are released when it is cleared, replaced or expires.
- **Independent evidence.** Keep the native PDF excerpt and field checks beside the model-extracted excerpt in the source dialog. Present full and partial matches, unavailable checks and disagreements in text. A disagreement in a field needed for comparison replaces the range graphic with an explanation.
- **Partial results.** Put the incomplete-analysis notice above the overview and count successful reports in the overview. Show the failed filename, the sanitized reason and the retry action. Show backend-confirmed counts in the progress panel and explain that a successful retry opens a fresh chat context.
- **Ask Scanora.** Keep the analyzed-report count and reply language next to the chat title. Show a finding selection beside the composer and require an explicit send. Separate user questions, answer text, report citations and generation feedback. Keep report values in compact semantic source cards. Use the existing original-document dialog and return focus to the citation. Expose preparation, stop and failed states through a short status announcement so assistive technology does not reread the full conversation.
- **Privacy.** State before upload that reports go to Scanora and Google Gemini and that Scanora keeps results temporarily. The disclosure dialog explains configured retention, follow-up processing, deletion, applicable Google terms and medical limitations.

## Interaction and accessibility checks

Use visible labels, semantic controls, polite file and task announcements, and programmatic focus after major transitions. Avoid relying on hover to expose filenames or actions. Animated feedback is limited to a short control press transform and a four-cycle indeterminate activity indicator. Under `prefers-reduced-motion`, the progress marker stays static and status text remains available. Drag feedback changes border and background without changing geometry.

Use [WCAG 2.2](https://www.w3.org/TR/WCAG22/) as the reference for scoped contrast, target size, keyboard and reflow checks. Verification limits and browser evidence are recorded in the [Phase 2 report](docs/phase-2-report.md) and [Phase 3 report](docs/phase-3-report.md).
