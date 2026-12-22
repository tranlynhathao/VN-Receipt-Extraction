# Brief: receipt reader demo page, second pass

Date: 2026-12-22 · Owner: the repository owner · Profiles: ui-design, web-design (`dh route`)

## What and where
- Deliverable: the static demo page in `web/` (index.html, app.css, app.js), served on GitHub Pages, API on Modal.
- Medium: responsive web, 320 to 1440 px, Vietnamese interface.

## Audience and purpose
- Who: recruiters and engineers arriving from the portfolio (often on a phone, often for under a minute), and people who want to try their own receipt.
- After using it they should understand in seconds that the system reads five fields from a photo and shows where each was printed, believe it because they can compare each value with the printed pixels, and try a receipt of their own.

## Content (fixed)
- Five fields: shop, address, date, time, total; values as printed plus normalised date and amount.
- Real API output only. Recorded examples come from real calls on the two drawn sample receipts (2026-12-22) and are labelled as recorded.
- Evaluation: the 40-receipt audited comparison of seven systems with 95% intervals (README, `eval/`).
- Privacy note, MC-OCR licence note, fonts and icon licences.

## Constraints
- No incumbent DESIGN.md. The first pass ("reviewer's desk in daylight": paper ground, ink, one highlighter colour per field) is evidence, not a contract; the field colours are kept because they work on receipt paper.
- WCAG 2.2 AA; targets at least 24 px; keyboard reachable; reduced motion honoured.
- Plain HTML, CSS and JS, no build step; fonts self-hosted (Be Vietnam Pro, Inter figures, OFL); Lucide icons (ISC).
- The MC-OCR images may not be shown.

## Expression
- Register: quiet to medium. It is a tool; the proof is the product. One decisive move, not decoration.
- References and principle taken:
  - Document-AI review tools (e.g. the side-by-side document and extracted-field views of invoice processing products): the value and its source region are shown together, so checking is one glance.
  - Proofreading marks on galley proofs: the correction lives next to the line it refers to.
  - Edward Tufte, interval displays: show the uncertainty, not only the point estimate.

## Failure conditions (acceptance checks)
1. A first-time visitor sees an empty drop zone and five dashes, and must act and wait (cold start) before seeing what the page does.
2. Checking a value needs hovering a large image and hunting for a box; on a phone, where the image scrolls away, checking is impossible.
3. The evaluation hides the uncertainty: bars of point estimates imply a ranking the intervals do not support.
4. Anything shown that is not real output, or not labelled as recorded.

## Assumptions
- ASSUMPTION: a recorded result shown on load, clearly labelled, is acceptable to the owner (it removes failure 1 without a server call).
