# PR CI and Auto Merge Gate

## PR #96 incident record

GitHub data for PR #96 shows its only QuantStudio CI run started at 2026-12-26 12:46:12 UTC, the PR merge commit was created at 12:46:22 UTC, and that run completed successfully at 12:51:43 UTC. Therefore Auto Merge did not wait for that workflow.

Read-only inspection of `main` branch protection returned an empty `required_status_checks.checks` and `contexts` list and `required_approving_review_count: 0`. GitHub Auto Merge waits for GitHub's required conditions; a workflow that is not configured as required does not become a gate simply because Auto Merge is enabled. Branch protections were not changed.

## Implemented preflight

`scripts/acceptance/pr_merge_gate.py` is an explicit operator-side gate. By default it is read-only. It refuses to proceed unless:

1. The PR is open, non-draft, targets `main`, and GitHub confirms it is mergeable.
2. The configured QuantStudio PR workflow check exists and reports a `pull_request` event.
3. Every check reported for the PR passes; pending, failed, cancelled, skipped, empty or malformed results block.
4. The PR head SHA is unchanged before and after the check lookup.
5. If `--enable-auto-merge` is supplied, `gh pr merge --auto --merge --match-head-commit <verified-sha>` is requested only after these checks.

This does not edit branch protection. The SHA match protects the final check-to-request boundary against a concurrent head update. A subsequent new commit must run its own successful PR checks before the helper can request merge for that new SHA.

## Limits

The helper is a process gate and must be the merge invocation used by the operator. Because the repository's current branch-protection API reports no required status checks, GitHub itself does not prevent a user with merge rights from bypassing the helper. Enforcing the helper for all actors would require a branch-protection/ruleset change, which this task explicitly forbids. A code review and successful check do not change that platform limitation.

The default check name is bound to `.github/workflows/quantstudio-mvp.yml`. If its workflow or job is renamed, the helper fails closed until its expected names and tests are updated.

## Synthetic test coverage

`backend/tests/acceptance/test_pr_merge_gate.py` covers current-head success, no-action default, exact-SHA merge pinning, empty/missing/unrelated checks, pending/failure/skipped states, `gh` pending exit, PR head race, closed/draft/wrong-base/unconfirmed-mergeable PRs, and merge command failure. These tests use synthetic GitHub CLI responses and do not prove a live PR merge.

## Runbook

```sh
python scripts/acceptance/pr_merge_gate.py <pr-number>
python scripts/acceptance/pr_merge_gate.py <pr-number> --enable-auto-merge --report /private/path/new-pr-merge-gate.json
```

The second command requires all current check records to be successful and writes a new report with mode `0600` outside the repository. Do not use `gh pr merge --auto` directly before CI passes.
