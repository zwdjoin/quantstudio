# Local TDX Full-Market Raw Ingest

## Result

The existing local Raw DayStore and Worker were used to import the currently available, structurally readable TDX DAY candidates into one immutable, private local Raw version. The source directory remained read-only. The import retained per-file SHA-256 values in the local manifest and per-record source row ordinals in partitioned Raw storage.

An independent streaming audit re-read the source files, recomputed file fingerprints, decoded every imported row, and compared row identity and decoded values with the Raw partitions. It returned **PASS with zero row differences** for the imported version. Unaligned files and the unrecognized filename were not admitted to that Raw version; their detailed identities and failure reasons remain in the private audit report.

An unchanged full-scope incremental run returned the same content-addressed Raw version, record total, and partition set. No duplicate partition or second data version was created. A source change creates a different immutable version through the existing DayStore content-addressed flow; the synthetic regression suite covers changed-file publication and historical version comparison.

An authenticated browser query read the imported Raw version using explicit version, symbol, date bounds, and pagination. The full matching history count was returned and the first page rendered from the imported store. The API also supports the existing local source-file view. A source-file response and a Raw-store response are distinguishable by their scope and version fields.

## Admission boundary

| Dimension | Status | Evidence boundary |
| --- | --- | --- |
| Raw | PASS for this local version | Source-file hashes, row ordinals, immutable manifest, and full row audit are retained locally. |
| Format | PARTIALLY VERIFIED | Candidate 32-byte layout parses the included source bytes. This is not an official TDX binary format attestation. |
| Semantics | PARTIALLY VERIFIED | Raw integer/float values and opaque tail are preserved. Price scaling is still a candidate. Volume and turnover units remain UNKNOWN. |
| Source identity | UNKNOWN | File prefixes provide candidate code strings only. No local authoritative security master was found to verify names, instrument classes, lifecycle, or exchange identity. |
| Authorization | LOCAL USER CONSENT ONLY | The private grant authorizes this requested local Raw operation. It is not vendor licensing evidence and grants no external publication or commercial use. |
| Calendar | UNKNOWN | Missing observations are not classified as suspensions or non-trading days. |
| Corporate actions | UNKNOWN | No validated action/factor history is asserted; this Raw dataset is not an adjusted-price dataset. |
| Availability / PIT | NOT VERIFIED | Import time is recorded as ingestion metadata only. No historical `available_at` is created. |
| Standard | CLOSED | The version remains Raw. No Standard Dataset or formal standardized volume/turnover was published. |

The available directory contained daily `.day` candidates only. No minute periods, verified security master, corporate-action files, adjustment factors, financial files, or historical backup set were found in this exact scope. Prefix counts and security classifications are intentionally not reported publicly because source aggregates and filenames may fingerprint a private local dataset.

## Private evidence

Exact source paths, per-file hashes, security-code candidates, individual file ranges, row counts, rejection details, quality aggregates, local version identifier, timings, storage size, and query outputs are held in the owner-only local audit directory. They are not part of this repository or the PR. The public repository contains no local market file, local database, private grant, credential, or detailed report.

## Limitations

This work makes the complete structurally readable local Raw snapshot queryable. It does not certify every source code as a security, resolve ETF/index/other instrument classes, define unknown units, provide official calendars or actions, or establish historical PIT. Consequently, it does not enable Standard publication, strict PIT backtests, or production trading.
