# Local Mac Codex handoff — M2.3 cloud closeout

**Snapshot date:** 2026-12-22  
**Repository:** `zwdjoin/quantstudio`  
**Purpose:** continue the M2.3 evidence work only on the authorized local Mac; this document contains no real market records, instrument lists, database information, credentials, or local data statistics.

## Git and PR state

Last cloud fetch found `origin/main` at `ef337b4c31cb93d49521e26eb866e5a96c331fe0`. Cloud worktree was clean before the handoff/test-diagnostic changes, on `feature/18-m2.3-evidence-closure` at `302413405f347ccda4ba9207a8a8756a7482cc1d`. The latest pushed M2.3 code/test head is `bf6acf3a9ea3b5b2e7064f5dd8d85e0014dce6da`; this handoff status update follows it.

| PR | Head branch / SHA at check | Base | GitHub state |
|---|---|---|---|
| #58 (M2.1) | `feature/18-m2.1-financial-semantics` / `4460e09e448895e38a9cba50c9d9ca9a75ff341d` | `main` | Open; do not infer merge from a populated merge SHA field |
| #59 (M2.2) | `feature/18-m2.2-provider-evidence` / `a9ac11668b2842ad4b853fb03f877d308d40b162` | `main` | Open |
| #60 (M2.3) | `feature/18-m2.3-evidence-closure` / `bf6acf3a9ea3b5b2e7064f5dd8d85e0014dce6da` | `feature/18-m2.2-provider-evidence` | Open; stacked on #59 |

At the same snapshot, #58–#60 had no formal approval recorded. Recheck current PR metadata, reviews, threads and Actions before acting. Do not merge or retarget without respecting #59 dependency and repository protections.

The local repo contains older Level 2 prototype branches/worktrees. Preserve them. Do not reset, delete, prune worktrees, or clean user files during takeover. Run `git status`, `git worktree list`, fetch, and inspect refs before any branch changes.

## Completed cloud scope

- M2.3 authorization matrix, field evidence report, calendar/PIT evidence, local audit tool enhancements, Evidence Registry and Provider Capability Matrix are under `docs/architecture/data-sources/M2.3/` and `docs/architecture/data-sources/M2.2/`.
- Real TDX fields remain UNKNOWN. The real-data local scan was not performed in cloud. No candidate Adapter is admitted.
- PR #60 is stacked on PR #59; do not expose or upload any local report.
- A synthetic Center calendar-version regression verifies separate historical/new snapshots. Existing MAEF review found no code blocker on the preceding M2.3 code/test commit; documentation typo was corrected afterward.

## Browser CI failure and current evidence

Actions run `51084488661` failed in `apps/web/tests/research_workbench_http_test.mjs` after API restart, while waiting for the saved backtest equity text. Earlier in that same test the authenticated HTTP detail endpoint returned `result.equity == "1019"`. The failing test did not print the actual panel DOM, post-restart detail response or UI status, so that run alone does not prove whether the cause was a transient request/render issue or a browser-only problem.

Cloud reproduction of the original real-HTTP/browser test passed four times (one initial run plus three repeats). A post-restart API detail check and failure diagnostics were added to the test. The assertion remains anchored to the synthetic API result and the 1019 CNY acceptance value; no mock conversion, relaxed assertion or timeout increase was made. GitHub Actions run `51099560870` on head `bf6acf3a9ea3b5b2e7064f5dd8d85e0014dce6da` completed successfully, including the real HTTP Research Workbench browser step. If a later run fails, the thrown message includes API detail, status text and actual `.indicator-panel` DOM.

## Cloud regression results

Executed using synthetic fixtures only. The full CI-equivalent sequence completed successfully after using a temporary Python environment to supply DuckDB/FastAPI/PyArrow and the pinned pytest/pytz. The relevant stages observed:

- M1.2, Research, Backtest, financial/data regression and Level 2 suites passed; the financial driver ran 131 tests.
- Level 2B pytest: 31 passed.
- Web review build succeeded (existing Vite large-chunk warning only).
- Preview browser, real HTTP import/restart, and real HTTP Research Workbench tests passed.
- Research HTTP test passed four times before adding the failure diagnostics and once afterward.

The authoritative GitHub Actions run `51099560870` on the listed head completed successfully. The first local pytest attempt failed only because a subprocess could not see temporary dependencies; it was rerun in a temporary venv with all 31 tests passing. Recheck Actions after any later commit.

## Local Mac read-only audit entry

On the authorized Mac only, and only against the user-selected original read-only directory, invoke the existing tool documented in `docs/architecture/data-sources/M2.3/LOCAL_AUDIT.md`:

```sh
python -m pfrt.datasets.day_audit "<authorized local source directory>" \
  --output "<new private report path outside source and repository>"
```

The command refuses output overwrite, creates a new mode-0600 report, and does not modify source files. First read the current `LOCAL_AUDIT.md`, `TDX_FIELD_SEMANTICS.md`, `SOURCE_AUTHORIZATION.md`, `CALENDAR_AND_PIT.md`, and Evidence Registry. Check `git status` and `.gitignore` before running. Keep the report on the Mac; do not attach it, upload it, commit it, or paste it into cloud chat. Even aggregate counts may be a sensitive fingerprint.

The tool verifies file structure and basic record relations only. It does **not** verify financial units, byte-order meaning, all historical formats, complete calendar coverage, provider rights, or strict PIT. Do not infer units from numeric distributions. Keep every unsupported field UNKNOWN. A structural scan is not an Adapter admission.

## Next local tasks

1. Recheck all PR heads/bases, review approvals, unresolved threads, CI, `main`, worktree and git status.
2. Run the audit only in the authorized Mac environment. Keep its output local and private.
3. Compare only permitted field-level structural evidence with cited public/vendor specifications; record which claims have true provider support separately from parser observations. Do not modify originals.
4. Update the Evidence Registry only for evidence that satisfies its scope and source requirements. Leave unavailable rights, calendar intervals, units and historical availability UNKNOWN/PENDING.
5. Reassess PR #60 CI and the first Adapter gate. Do not start production Adapter work while licensing, units, calendar and PIT requirements remain unmet.
6. Ask the user only for a supplier agreement/entitlement or other external permission if a remaining blocker requires it. Never purchase or sign an agreement independently.

