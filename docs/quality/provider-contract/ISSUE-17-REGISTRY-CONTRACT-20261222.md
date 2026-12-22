# Issue #17 ProviderRegistry contract subset

- Source: user-approved next-phase direction and existing Issue #17.
- Scope: test and document existing `ProviderRegistry`, `DataRequest`, and `DataBatch` behavior using synthetic mocks only. This is not a real provider adapter or real-data acceptance.
- Implementation: no production interface was added or duplicated. Existing registry rechecks authorization before and after each provider call and before requesting a later page.

## Added coverage

- Authorization revoked between pages prevents the next provider request.
- Authorization changed during a provider call prevents the batch from being yielded.
- Authorization expiry between yielded pages prevents the next provider request.
- Consumer cancellation closes the generator without requesting the next page; durable cursor checkpointing remains the consuming transaction's responsibility.
- `DataBatch` preserves source, license, request provenance, next cursor, and UTC fetch time.
- Existing tests continue to cover initial unauthorized/expired scopes, retry on the same cursor, cursor replay rejection, bounded page size, legacy provider behavior, and error redaction.

## Validation

Command:

```text
TMPDIR=/dev/shm PYTHONPATH=backend/src /tmp/qs-l2b-venv/bin/python -m unittest backend.tests.center.test_registry -v
```

Result: 10 tests passed. All provider implementations in this run are local mocks returning synthetic structures. No supplier credentials, network calls, or real financial records were used.

## Remaining scope

This partial task does not establish any provider's licensing terms, coverage, reliability, or real-data quality. Concrete provider adapters, authorization evidence, standardized field mapping, cross-source arbitration, and local real TDX verification remain separate work under existing Issues #17, #20, and #30 and must preserve their authorization gates.
