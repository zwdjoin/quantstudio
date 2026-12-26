# Real Historical Data Source and Authorization Decision

## Scope and result

Reviewed public first-party product/documentation pages for SSE, SZSE, BSE and Tongdaxin, plus the documented access contracts/interfaces for Tushare, AKShare and BaoStock. No account was registered, no key/token was read or used, no API was called, no file was downloaded and no agreement was accepted.

**No candidate is currently admitted for the QuantStudio lifecycle** (read, local retention, internal normalization, display, backup and historical research). This is a product/documentation review, not legal advice or a grant. Product existence, a public web page, an API endpoint, a code license, or a matching row does not prove all of those rights.

## Candidate matrix

| Candidate | Documented data scope / fields | Time, correction and PIT evidence | Use and cost evidence | Decision |
|---|---|---|---|---|
| TDX local DAY | TDX's official personal-data download page says a downloadable package contains Shanghai, Shenzhen and Beijing daily data for multiple instrument types. It does not define DAY binary layout, date encoding, byte order, price scale, volume/turnover units, tail word or format history. Formula and Quant API docs describe other layers and do not fill that gap. | Package page describes an update date, not per-row first-publication time or immutable revisions. No source revision stream documented. | The client download page is not a dataset reuse license for extraction, retaining, transforming, backup or an external research system. Those uses remain `PENDING`. | Raw parse remains structural candidate. Field semantics `UNKNOWN`; use rights `PENDING`; not Standard/PIT. |
| SSE / SSE Info historical data | Official product docs list Level-1 daily/minute K lines and name security, date/time, OHLC, volume and amount fields. The public document does not itself provide the target records or complete unit mapping for the current sample. | No row-level first publication timestamp or historical revision snapshot capability is specified in the reviewed public product material. | Application review and a service agreement precede delivery. Public fee schedule lists standalone daily K-line historical data at CNY 10,000/year. This is not purchased and actual eligibility, scope and contract terms for an individual must be confirmed with the provider. | Best documented candidate for an authorized Shanghai cross-check, conditional on written terms and user purchase approval. It does not by itself resolve TDX's official binary specification or PIT. |
| SZSE / Shenzhen Securities Information | SZSE has a public historical quote query page. Shenzhen Securities Information says it is the exchange-authorized operator for Shenzhen quote information. No full historical raw-file product, target coverage, complete data schema or export contract was established in this review. | Historical version snapshots and row-level publication/receipt timestamps not found. | General quote information authorization is not a blanket QuantStudio grant. Exact product scope, internal research, retention, normalization, backup and fee are `UNKNOWN` pending product-specific terms. | Not a usable authorized historical file on current evidence. |
| BSE | Public market/technical materials and current licensed-unit listings exist. The reviewed license guide concerns Level-1 market-information use, not a complete historical daily-bar file for the target. | Historical version and PIT properties not established. | Current guide describes an institutional application/licensing process. A currently licensed terminal is not a license for QuantStudio to copy or automate that data. | No personal historical dataset entitlement established; not selected. |
| Tushare Pro | `daily` docs describe unadjusted OHLC, `vol` in lots, `amount` in thousands of CNY and exclusion of post-close fixed-price turnover; suspended securities have no row. Docs describe daily update around 15:00–16:00. | A general daily ingest window is not each historical row's original publication/receipt time. No immutable per-row source revision history is documented in the reviewed endpoint page. | Ordinary service agreement states personal, non-transferable, non-commercial, personal-viewing use; endpoint page separately shows a points threshold/free trial. Personal viewing does not establish persistent local retention, normalization, backup or research-backtest rights. No account/token/API use occurred. | Useful provider-specific field documentation only. Do not acquire/persist/use until exact lifecycle rights and an entitlement are confirmed. |
| AKShare | Software documentation describes a wrapper collecting public pages from several upstream sources, with interfaces and fields varying by endpoint. It recommends academic research and warns about commercial risk. | No uniform upstream historical revision or PIT contract; adjustment views may be calculated/changed as upstream events change. | MIT code licensing applies to code, not all underlying exchange/vendor data. Each upstream's access and reuse terms remain separate. | Not a single independent licensed provider; no data collection in this review. |
| BaoStock | API docs describe daily history, adjustment choices, some market metadata and provider-specific units (e.g. volume in shares). The trade-date calendar endpoint in the reviewed documentation is described for SSE coverage. | Documented daily update behavior does not establish historical row-level first availability or version replay. | No complete, reviewable grant for the required local storage, transformation, backup and research lifecycle was found. The client package's open-source code license is not a data license. | Candidate for later documented interface comparison only; not admitted and not queried. |

## Evidence distinctions

- **Officially documented:** SSE Info offers historical daily K-line products; its public fee schedule lists CNY 10,000/year for standalone daily K-line data; its application flow includes review and a service agreement. TDX has an official PC daily-data download page. BSE and SZSE publish market-data authorization information.
- **Provider-specific, not TDX DAY semantics:** Tushare and BaoStock API field labels. They can describe those APIs only.
- **Technical inference only:** the `price_raw / 100` candidate and volume/amount scale relationships from the existing local sample analysis. These are not promoted to a normative TDX format claim.
- **Not evidenced:** QuantStudio's entitlement to persist/transform/backup these provider datasets, any provider's per-row historical first-available time, and complete source revision history.

## One decision needed

To obtain the strongest official independent Shanghai history, request a written quote and contract scope from SSE Info for **sh600000 daily K-line data**. Before any purchase or data transfer, the response must state whether an individual may use it for local personal research/backtesting and may retain, normalize, back up and compare the records inside QuantStudio; whether the file is raw/unadjusted; exact volume/amount units and display precision; available date range and correction/version behavior; delivery format and fee. The public schedule currently lists CNY 10,000/year for standalone daily K-line data, but the actual quote and individual eligibility are not confirmed.

No purchase or contract acceptance is requested or performed by this report. A no-purchase fallback is to keep using only the existing local TDX data at `LOCAL_REAL_NON_PIT`, keep Standard/PIT/backtest gates closed, and wait for user-supplied licensed reference data or a written grant.

## Primary sources reviewed

- [TDX personal daily-data download page](https://www.tdx.com.cn/article/vipdata.html.)
- [TDX formula functions](https://help.tdx.com.cn/gspt/docs/markdown/redword/functionlist.html) and [TDX Quant K-line API](https://help.tdx.com.cn/quant/docs/markdown/mindoc-1ctuhthaq5qmg/mindoc-1h10g60jt68sc.html)
- [SSE Info historical data product](https://www.sseinfo.com/services/assortment/historical/), [published historical data specification](https://www.sseinfo.com/services/assortment/market/hqywwd/wdcpsms/c/10782125/files/f2ba70dea74a4323bf13b76fffce0e40.pdf), [application flow](https://bsp.sseinfo.com/business/?id=1703682586115227650), [price schedule](https://www.sseinfo.com/services/cpfwjg/)
- [SZSE historical quote page](https://www.szse.cn/market/trend/index.html) and [Shenzhen Securities Information quote authorization](https://www.szsi.cn/cpfw/fwsq/hq/index.htm)
- [BSE domestic quote authorization guide](https://www.bse.cn/application/guide.html) and [licensed-unit listing](https://www.bse.cn/application/Licensing_unit.html)
- [Tushare daily endpoint](https://tushare.pro/document/2?doc_id=27) and [data service agreement](https://tushare.pro/document/1?doc_id=405)
- [AKShare project overview](https://akshare.akfamily.xyz/introduction.html)
- [BaoStock API documentation](https://baostock.com/mainContent?file=pythonAPI.md)

## Admission outcome

| Dimension | Status |
|---|---|
| Existing Raw and experimental lineage | `PASS` for their previously audited exact scope only |
| TDX DAY official layout and field units | `UNKNOWN` |
| Independent licensed historical file | `NOT VERIFIED` |
| Data-use authorization for persistent QuantStudio lifecycle | `BLOCKED` |
| Historical first availability and revisions | `NOT VERIFIED` |
| Full official calendars and corporate actions | `NOT VERIFIED` |
| Strict PIT | `BLOCKED` |
| Standard | `BLOCKED` |
| Real historical backtest | `BLOCKED` |
