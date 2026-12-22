# Domestic financial data source research (public documentation only)

- Date checked: 2026-12-22
- Scope: public documentation and terms discovery for domestic data-source candidates listed by the project. No provider API endpoint was called; no account, token, credential, real response, or user financial data was used.
- Purpose: establish integration and authorization questions for Issues #17, #20, and #30. This is preliminary technical research, not a license opinion or provider selection.

## Findings from current official/public pages

| Candidate | Publicly visible capability / access model | License, cost, and operational findings | Current QuantStudio decision |
| --- | --- | --- | --- |
| Tushare Pro | Official documentation describes HTTP and language SDK access, user token, data API permissions and a points-based access/usage model. The fetched API intro explicitly links account/token, platform points, and service documentation. | Account use and service are governed by separate current platform/user agreements. Exact dataset permissions, quota, price, caching, derivative, display, redistribution, and cloud-use rights must be checked per dataset and account tier. No account or token was created or used. | Candidate only. Do not implement a live adapter or store credentials until a user-selected plan and dataset-specific terms are reviewed and approved. |
| AKShare | Current official docs identify AKShare 1.20.88 and expose a broad Python interface catalog across equities, bonds, funds, indices, macro and other categories. | Its official introduction warns that data comes from public sources and says interfaces/data are for academic research while users should consider commercial risk. The project README states some interfaces may be removed and asks users to observe the library's open-source license. The repository advertises an MIT code license; that does not grant rights to the underlying data. Upstream site/schema and rate-limit changes are a continuing reliability risk. | Candidate for a synthetic contract prototype and further rights review only. Do not treat MIT as a data license or imply commercial redistribution rights. |
| BaoStock | The public homepage URL checked (`https://www.baostock.com/baostock/index.html`) currently returns a client-side web shell with title `www.baostock.com`; documentation content was not available from that response. | No current authoritative usage, rate, retention, commercial, or redistribution terms were verified in this pass. Search-engine snippets or old package examples are not substitutes for current official terms. | Unverified candidate. No adapter or license assumptions until authoritative docs and current service terms can be reviewed. |
| Tonghuashun / TDX local export | The official Tonghuashun help portal is reachable. Repository-local TDX handling exists for `.day` structural parsing and local read-only workbench use. | The help landing page did not establish a machine API, export license, redistribution right, or permission to upload data. Local export formats and source terms remain separate questions. | Keep the TDX path local-only. Real local acceptance must run in an authorized user environment; never upload `.day` or derived rows to cloud validation. |
| Exchange and disclosure primary sources | Public exchange/disclosure sites can be investigated as provenance sources for specific fields and filings. | A public web page does not itself grant bulk API access, systematic collection, storage, derivative-use, or redistribution rights. Field coverage and timestamp semantics need per-source review. | Research-only until specific endpoints, terms and permitted uses are documented. |

## Evidence links

- Tushare API access documentation: <https://tushare.pro/document/1?doc_id=108>
- Tushare user agreement: <https://tushare.pro/document/1?doc_id=409>
- Tushare service agreement: <https://tushare.pro/document/1?doc_id=405>
- AKShare documentation: <https://akshare.akfamily.xyz/>
- AKShare project introduction and data-use warning: <https://akshare.akfamily.xyz/introduction.html>
- AKShare source repository / README: <https://github.com/akfamily/akshare>
- BaoStock documentation URL checked: <https://www.baostock.com/baostock/index.html>
- Tonghuashun / TDX help portal: <https://help.tdx.com.cn/>
- QuantStudio local TDX workbench scope: `docs/LOCAL_DAY_WORKBENCH.md`

## Integration implications

1. Keep the existing `ProviderRegistry`, `DataRequest`, `DataBatch`, and `Authorization` types as the shared contract. The new Issue #17 tests use synthetic mocks only; no parallel provider layer is justified.
2. Store each source's exact terms/evidence, permitted datasets, purposes (read, retain raw, derive, display, sync, AI), expiry, rate limits and credential reference in local configuration. A code-library license and a provider-data license are distinct.
3. Preserve immutable raw source observations only where the specific terms permit it. Normalize into standard tables with source/provenance, currency/unit, revision, event/public/available/received/ingested times; unknown availability time must remain non-PIT.
4. Keep source values separate through quality comparison and conflict quarantine. Deterministic source priority can be applied only after per-dataset rules are approved; never silently overwrite a competing observation.
5. Build adapters against fixture schemas and synthetic providers in cloud CI. Real provider smoke tests and real TDX validation, if later authorized, must run locally with credentials in the OS credential store and data roots outside the repository.

## Open questions before choosing or activating a provider

- Which dataset families and historical ranges are required first?
- Which use rights are required: private local research, retention, derivatives, display, backups, and/or redistribution?
- Which source tiers, quotas, point budgets or subscription fees are acceptable?
- What are the current per-endpoint row limits, rate limits, pagination rules, update schedules, revision behavior, and service-level expectations?
- Does a provider permit caching and long-term storage after account expiry or cancellation?
- What exact disclosure/publication times can be established for strict PIT, and what should happen where a source supplies only event dates?
- Which market calendars, code changes, corporate actions, adjusted/unadjusted values and suspension conventions does each source expose?

These questions remain unresolved. No paid service, account registration, credential use, live provider call, real-data transfer, or formal database migration was performed.
