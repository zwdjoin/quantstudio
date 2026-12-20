# Current integration triage

- Fixed the watchlist view infinite-render loop discovered by the real browser test. The candidate now memoizes the view data against watchlist selection, group members, and directory; real click, row display, restart restoration, and saved adjusted price view all pass.
- Preserved the original 30-second Chromium click timeout and the early raw-versus-saved-adjusted expectation mismatch above. The former was a product defect and is fixed; the latter was a test expectation corrected to reflect the actual persisted view.
- Local `npm ci` remains blocked by the environment npm cache location; the CI workflow itself runs `npm ci` on a clean runner.
