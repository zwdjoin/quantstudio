# Run triage

This file keeps the first observed failures and their disposition. Passed runs are recorded separately in `run.json` and the preserved test logs.

- Initial `test_api.py` run failed because the new `/api/v1/pool` handler function used the module-level name `pool`, shadowing the shared `ThreadPoolExecutor`. Renaming the handler to `instrument_pool` restored all pre-existing API cases. Final API suite: 16 passed.
- The first lifecycle oracle fixture changed listing and delisting dates but left bars/factors outside those dates. Center correctly rejected it (`BAR_LISTING_CALENDAR`, then `FACTOR_LISTING_PERIOD`). The fixture was constrained to valid lifecycle rows; product validation stayed unchanged.
- The first EMA oracle expected the input series unchanged. Independent recurrence arithmetic showed the correct values for 10,11,12,13,14 under EMA(3) are 10,10.5,11.25,12.125,13.0625. The test expectation was corrected, not the implementation.
- First research-browser draft expected two screen rows while the UI was still using its default effective date 2024-01-04; the actual one-row result was correct for that date. The browser test now explicitly sets 2024-01-08 before comparing against the hand-calculated fixture.
- A real HTTP server readiness probe initially omitted an allowed Origin, so the service returned its intended origin-denial status rather than the expected auth status. The probe now sends the native local Origin.
- The existing import-browser check initially timed out on the old indicator-panel heading after the panel gained formula-asset controls. The selector was updated. The check then passed and continued to verify adjusted MA values and restart behavior.
- A chart navigation assertion initially matched both “行情” and “应用到行情图表”; exact nav-button matching fixed the test selector. No product behavior changed for this harness-only issue.

No failures above were hidden by changing financial expected values or weakening acceptance gates.
