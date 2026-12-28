# Local provider configuration and credentials

This file describes the current operator-side configuration path. It is deliberately separate from the browser UI and never grants data-use rights by itself.

## Files

- Copy `config/providers.example.json` to a private local file, for example `~/.config/quantstudio/providers.json`.
- Keep provider metadata and authorization evidence in that JSON file. Never put a token, password, cookie, or API key in it.
- Store each required secret in a separate file named by its `credential_ref` under a private credential directory. In the current six-provider set, Tushare Pro and Xueqiu use credential aliases; AKShare, BaoStock, Sina and Eastmoney do not require a personal token for the implemented daily-bar interfaces. For Xueqiu, the file may contain either the `xq_a_token` value alone or a complete Cookie string beginning with `xq_a_token=`.
- The service reads credentials on demand. Rotating a token means replacing the matching secret file; no token is copied into SQLite audit metadata or browser responses.

Example setup (macOS/Linux):

```sh
mkdir -p ~/.config/quantstudio/provider-credentials
chmod 700 ~/.config/quantstudio ~/.config/quantstudio/provider-credentials
cp config/providers.example.json ~/.config/quantstudio/providers.json
chmod 600 ~/.config/quantstudio/providers.json
printf '%s' 'PASTE_YOUR_PROVIDER_TOKEN_HERE' > ~/.config/quantstudio/provider-credentials/TUSHARE
chmod 600 ~/.config/quantstudio/provider-credentials/TUSHARE
printf '%s' 'PASTE_XUEQIU_XQ_A_TOKEN_HERE' > ~/.config/quantstudio/provider-credentials/XUEQIU
chmod 600 ~/.config/quantstudio/provider-credentials/XUEQIU
```

Install the project in the backend environment with `pip install -e '.[market-providers]'` (or install only the provider extras you need), then start the market service with the local configuration flags. The market service launcher is `quantstudio-market-service`; `pfrt-service` is only the minimal health service and does not accept provider configuration flags:

```sh
quantstudio-market-service \
  --root /path/to/quantstudio-data \
  --local-provider-config ~/.config/quantstudio/providers.json \
  --provider-credential-dir ~/.config/quantstudio/provider-credentials
```

The market service also requires the existing runtime session credentials `PFRT_NATIVE_TOKEN` and `PFRT_WEB_ENROLLMENT` to be provisioned in its process environment; these are separate from market-data provider credentials. The provider token is not needed to load the application. A missing token leaves the credentialed provider blocked and is reported as a configuration problem. AKShare and BaoStock require their optional Python packages (`pip install -e '.[market-providers]'`) in the backend environment; the adapters import them lazily. Current AKShare releases require Python 3.11.5 or newer; on older Python versions the optional extra deliberately skips AKShare. Their `check()` methods verify local package/configuration availability only and do not make an implicit network request.

## Authorization remains fail-closed

The example intentionally uses `license_id: UNVERIFIED`, `verified: false`, `raw_retention_allowed: false`, and an empty `usage_evidence` list. It cannot fetch or ingest data. After an account/token is obtained, place it in the matching credential file. A token only resolves authentication; it does not authorize data use. Keep the provider blocked until the relevant terms and scoped usage evidence have been reviewed and approved. Do not change authorization flags just to make the adapter work. The exact provider terms, dataset scope, local retention, normalization/derivation, display, backup, automation and any commercial-use rights must be reviewed and entered as scoped evidence before access is enabled.

Configuration JSON must be a regular file owned by the current user with permissions no broader than `0600`; symlinks and files larger than 1 MiB are rejected. Credential directories must be user-owned and private (`0700` or stricter); credential files must be regular, user-owned, single-link files with permissions no broader than `0600` and a maximum size of 8 KiB.

## Current implementation boundary

The shared credential directory is passed into all adapters that require a secret. The six daily-bar adapters now have a common registration contract and deterministic, synthetic-response tests:

| Provider | Current daily-bar implementation | Credential |
| --- | --- | --- |
| Tushare Pro | Existing Pro daily endpoint adapter | `TUSHARE` token |
| AKShare | `stock_zh_a_hist_sina` wrapper | None; current wrapper uses Sina upstream |
| BaoStock | `query_history_k_data_plus` SDK wrapper with login/logout | No personal token in the documented SDK flow |
| Sina Finance | Direct historical K-line JSON endpoint (bounded to the latest 1,970 bars by this interface) | None |
| Eastmoney | Historical K-line HTTP endpoint, unadjusted prices | None |
| Xueqiu | Historical K-line endpoint | `XUEQIU` cookie token |

All six providers are configured in the example file. The example intentionally marks every authorization `UNVERIFIED`, disables raw retention and contains no usage evidence. It therefore loads provider metadata but cannot authorize live reads or retention. The credential file is only an authentication secret; it does not grant data-use rights.

These adapters currently provide bounded daily-bar retrieval and metadata-only health checks. They deliberately do not claim stable upstream snapshots or complete historical coverage. They do not implement `source_fingerprint` / `verify_complete`, so they are not eligible for durable raw ingestion or standard-dataset publication. Captured reference snapshots remain explicitly non-standard and completeness/independence unverified. Sina does not supply turnover amount in the selected endpoint; that field remains null rather than being inferred. Volume units are preserved in `source_volume_unit`; do not combine sources until unit conversion has been independently verified.

AKShare's selected `stock_zh_a_hist_sina` wrapper currently uses Sina as its upstream and supports an explicit historical date range. It must be treated as a library/interface path to Sina, not as an independent sixth-party observation. The direct Sina adapter uses the bounded K-line JSON endpoint (latest 1,970 bars); use the AKShare/Sina wrapper when an older date range is required. AKShare's current interface names have changed over time; the adapter targets the documented `stock_zh_a_hist_sina` API and its returned English column names. The adapter records this lineage.

The adapters need provider-specific authorization evidence for each dataset and use (read, retention, derivation, display, backup and any external/cloud use) before the operator can enable them. Public endpoint availability, an SDK license, or possession of a token does not prove those rights. No live data request is made during configuration loading or passive provider-management diagnostics. Explicit remote health-probe tasks, previews and reference captures do make bounded upstream requests.
