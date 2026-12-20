# Run triage

- GitHub Actions Run 16 passed on the initial PR #12 head. Follow-up pagination and stale-result protections require a fresh remote run.
- Independent review found that an old screen result could remain actionable after criteria changed. The UI now binds visible results to a serialized criteria key, marks changed results stale, and disables result-to-watchlist until rerun. The real HTTP/Chromium test changes a threshold and verifies this guard.
- The first local Web build after an imprecise one-line replacement failed because `PoolScreenPanel` was temporarily absent. The function was restored from the branch baseline and modified with targeted replacements. The final review build passed.
- Research run snapshots only record completed, server-executed synthetic screen results. Failed runs are not written as completed snapshots. Replay creates a second immutable record and does not overwrite the original.
