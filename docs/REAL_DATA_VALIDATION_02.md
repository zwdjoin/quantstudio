# Real Data Validation & Admission Evidence 0.2

## Scope and dependency

This work extends the experimental local workbench from PR #90. It covers five
locally selected A-share daily histories. It does not establish whole-market
coverage. The scope remains `LOCAL_REAL_NON_PIT`. Standard publication,
strict PIT, trading and adjusted-price publication remain disabled.

Related tracking issues are #15, #20 and #30. The local validation records,
original files, screenshots, identifiers of file contents and databases remain
outside the repository. Public test fixtures contain generated observations only.

## Import and local verification

The experimental CLI accepts a local `--sources` JSON mapping symbols to
`raw_root` and `raw_version`. Use the existing `--identities` mapping and
repeat `--symbol` for a batch. A single symbol uses the same command.
The existing single-root interface remains supported. Each successful version
is immutable. A full-symbol incremental import can use `--parent` and
`--expected` with the current version. A failed symbol is recorded in the
manifest, and any inherited snapshot remains associated with its original
Raw version. Check failures before interpreting the new version as a refresh.
Use `select VERSION --expected CURRENT` for rollback. Backup creates a new
file, and restore requires a new directory.

The local independent validation command is
`python -m pfrt.datasets.real_validation --sources CONFIG --store STORE --version VERSION --output NEW_REPORT`.
The report is created with mode 0600 and exclusive creation. Keep the input
configuration, report and store outside the repository. The check compares
original bytes with the Raw ledger and independently derives candidate row
coverage and moving averages. A PASS describes structural and numerical
agreement under the candidate mapping only.

THS chart readings may be supplied with `--reference`. The existing batch
comparison requires at least three dates. The experimental importer also
accepts one or two explicitly scoped samples through the single-row comparator.
Record display precision and quantums, and retain every difference locally.
The declared price view and display-unit interpretations require independent
confirmation. A matching rounded display cannot establish historical format,
adjustment state, legal permission or publication time.

## Evidence and admission

The semantics endpoint reports `VERIFIED`, `PARTIALLY_VERIFIED`, `UNKNOWN`
or `CONFLICTED` per field. Sample matches are partial evidence. A mismatch
is a conflict. Missing evidence remains unknown. The admission endpoint
reports integrity, semantics, provenance, authorization and availability
separately. A blocker in any mandatory dimension prevents a review request.
This assessment never grants Standard or strict PIT access.

The official [TDX quantitative K-line API documentation](https://help.tdx.com.cn/quant/docs/markdown/mindoc-1ctuhthaq5qmg/mindoc-1h10g60jt68sc.html)
describes API price, volume, amount and adjustment parameters. It does not
establish the binary layout or historical semantics of a local day file.
The [TDX personal data page](https://www.tdx.com.cn/article/vipdata.html)
describes data availability. The reviewed page does not establish permission
for the following uses. Obtain applicable written terms and retain their
scope and effective dates before changing authorization status.

| Use | Status |
| --- | --- |
| Personal local use, research and backtesting | UNKNOWN |
| Persistence, conversion and backup | UNKNOWN |
| Device synchronization | UNKNOWN |
| External publication, commercial use and third-party provision | UNKNOWN |

THS comparison establishes limited technical agreement only. It cannot grant
TDX rights. Source provenance, binary specification, field semantics,
authenticity and authorization require separate evidence.

## Adjustment research and temporal risk

Raw prices should represent the exchange quotation for the session before
any retrospective transformation. Whether the local file meets that definition
remains unknown. Forward adjustment generally rescales earlier prices relative
to a later basis. Backward adjustment generally rescales later prices relative
to an earlier basis. The exact formulas and rounding depend on the provider.

Cash dividends, bonus shares, capitalization, rights issues and splits can
change adjustment factors. A reliable reconstruction needs event type, terms,
effective date, factor methodology and historical revisions. The day records
alone do not establish those inputs. No adjusted series is published.

Historical backfill and revisions, first availability, incomplete corporate
actions, delistings, historical identity and adjustment look-ahead remain
unresolved. Import time records local acquisition only. It cannot establish
when a historical observation was available. Strict PIT and claims of
survivorship-free backtests remain disabled.

## Verification

Generated tests cover independent source isolation, inherited versions,
rollback, evidence conflicts, missing candidate rows and fail-closed
admission. Local real-data acceptance results and screenshots are retained
privately. Browser regression uses generated fixtures. Run the repository
financial, Center, Level 2, Level 2B and web gates for the exact commit under
review.
