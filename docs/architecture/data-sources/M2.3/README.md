# QuantStudio M2.3 evidence closure

**Base:** M2.2 PR #59 head `a9ac11668b2842ad4b853fb03f877d308d40b162`.
**Scope:** public first-party evidence, existing read-only local audit code, and synthetic fixtures.
**Local real-data execution:** not run; this Linux cloud environment does not expose the authorized Mac source directory.

## Decision

The M2.2 source matrix remains fail closed. M2.3 adds official TDX portal evidence (portal/download page presence only), a safer local aggregate report contract, and explicit duplicate-date detection. These additions do not verify real TDX binary semantics, units, precision, a complete exchange calendar, per-record historical availability, or reuse rights.

No field in a real `.day` file is confirmed as a financially correct standard value by this evidence. Structural compatibility with the repository's synthetic `<5IfII` contract is not proof of real-source correctness. The candidate A-share daily Adapter remains `NOT_ADMITTED`.

## Documents and tools

- [`SOURCE_AUTHORIZATION.md`](SOURCE_AUTHORIZATION.md): use-case authorization matrix.
- [`TDX_FIELD_SEMANTICS.md`](TDX_FIELD_SEMANTICS.md): vendor evidence versus internal format contract.
- [`CALENDAR_AND_PIT.md`](CALENDAR_AND_PIT.md): trading-calendar and historical availability evidence.
- [`LOCAL_AUDIT.md`](LOCAL_AUDIT.md): local read-only audit/report behavior and invocation.
- [`ADAPTER_ADMISSION.md`](ADAPTER_ADMISSION.md): field-level and whole-adapter decision.
- [`REVIEW_REPORT.md`](REVIEW_REPORT.md): MAEF research and independent review record.
- The shared Evidence Registry and Capability Matrix are extended in [`../M2.2/`](../M2.2/).

## Validations

The local tool tests use generated temporary files with synthetic records only. They do not open the user-authorized Mac directory or any real data. Focused M2/M2.1/Center/registry/calendar/audit tests passed (52); the admission CLI reports 14 candidates, all `NOT_ADMITTED`. See [`REVIEW_REPORT.md`](REVIEW_REPORT.md).
