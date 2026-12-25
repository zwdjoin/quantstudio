# M2.2 domestic source evidence and A-share adapter admission

> M2.3 extends the shared Evidence Registry/Capability Matrix and the existing local read-only audit contract. See [`../M2.3/README.md`](../M2.3/README.md) for the current evidence-closure result. M2.2 claims below remain scoped to their original evidence and are not promoted by M2.3.

**Scope:** public technical/licensing material, existing project contracts, and deterministic synthetic tests. No live data API, account, token, real `.day` record, database, backup, real-data-derived sample or local user data was used.

## Current verified result

- Existing ProviderRegistry, M2 standard model, synthetic TDX decoder and local read-only `.day` audit are reused. No parallel provider or Center storage implementation was added.
- A 2026-12-22 snapshot of official/public pages is recorded in [`EVIDENCE_REGISTRY.json`](EVIDENCE_REGISTRY.json). Status is tied to the page and exact claim; a portal page does not prove product coverage or license rights.
- Tushare's daily endpoint documentation is provider-specific evidence for listed fields, `vol` labelled in lots, amount labelled in thousands, and an advertised weekday database insertion window. Its ordinary service agreement is a personal, non-commercial, personal-viewing license. Local retention, normalization/derivative, backup and redistribution permissions remain unverified.
- AKShare's project documentation says its interfaces/data are for academic research and warns about commercial risk. Its MIT code license does not grant rights to upstream financial data.
- The SZSI official catalog lists quote licensing categories. It is not a grant to QuantStudio. SSE's cited daily page is an aggregate overview, not per-security OHLCV history.
- The project TDX binary layout is only an internally tested synthetic contract. No official source in this pass verifies real `.day` offsets, scaling, amount/volume unit, reserved field, precision or availability time.
- The executable admission checker currently reports all candidate sources `NOT_ADMITTED` for the first XSHG/XSHE daily-bars dataset. This is expected: no selected source has evidence for every required use and field gate.

## Deliverables

- [`SOURCE_AND_AUTHORIZATION_RESEARCH.md`](SOURCE_AND_AUTHORIZATION_RESEARCH.md): candidate providers and usage-right findings.
- [`provider-capability-matrix.json`](provider-capability-matrix.json): machine-readable source/dataset/field status matrix.
- [`A_SHARE_DAILY_FIELD_DICTIONARY.md`](A_SHARE_DAILY_FIELD_DICTIONARY.md): field and unit status by target dataset.
- [`TDX_FIELD_MAPPING.md`](TDX_FIELD_MAPPING.md): raw TDX structure and fail-closed mapping rules.
- [`tdx-mapping-schema.json`](tdx-mapping-schema.json): machine-readable synthetic-only mapping schema; real OHLC/volume/amount units remain unknown.
- [`CALENDAR_AND_PIT_EVIDENCE.md`](CALENDAR_AND_PIT_EVIDENCE.md): official calendar and information-time evidence gaps.
- [`ADAPTER_ADMISSION.md`](ADAPTER_ADMISSION.md): first Adapter gate definition and current conclusion.

Run the structural admission check:

```bash
PYTHONPATH=backend/src python -m pfrt.datasets.admission docs/architecture/data-sources/M2.2/provider-capability-matrix.json --evidence-registry docs/architecture/data-sources/M2.2/EVIDENCE_REGISTRY.json
```

The checker requires Evidence Registry schema v2 with structured evidence applicability and matches claims to exact Provider/Dataset/Field/Capability/Gate/Usage, evidence level and effective date. Provider usage is an upper bound; each Dataset must explicitly declare a narrower or equal authorization. Synthetic E2E assertions include test records, test version, result and scope. Matrix and single-Dataset evaluation use the same calculation path. The checker does not validate a contract, contact a provider, inspect local files or prove a real-data Adapter works.

## Historical local TDX work

The user-provided historic file/row counts are treated only as a research lead. No such files or records were scanned in this M2.2 work, and those counts do not establish units, semantics, permission, PIT availability or data quality. Local real-data acceptance remains a separate user-authorized action on the user's device.
