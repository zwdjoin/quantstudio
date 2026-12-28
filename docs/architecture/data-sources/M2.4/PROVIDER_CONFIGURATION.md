# Local provider configuration and credentials

This file describes the current operator-side configuration path. It is deliberately separate from the browser UI and never grants data-use rights by itself.

## Files

- Copy `config/providers.example.json` to a private local file, for example `~/.config/quantstudio/providers.json`.
- Keep provider metadata and authorization evidence in that JSON file. Never put a token, password, cookie, or API key in it.
- Store each secret in a separate file named by its `credential_ref` under a private credential directory.
- The service reads credentials on demand. Rotating a token means replacing the matching secret file; no token is copied into SQLite audit metadata or browser responses.

Example setup (macOS/Linux):

```sh
mkdir -p ~/.config/quantstudio/provider-credentials
chmod 700 ~/.config/quantstudio ~/.config/quantstudio/provider-credentials
cp config/providers.example.json ~/.config/quantstudio/providers.json
chmod 600 ~/.config/quantstudio/providers.json
printf '%s' 'PASTE_YOUR_PROVIDER_TOKEN_HERE' > ~/.config/quantstudio/provider-credentials/TUSHARE
chmod 600 ~/.config/quantstudio/provider-credentials/TUSHARE
```

Start the service with the existing local configuration flags:

```sh
pfrt-service \
  --root /path/to/quantstudio-data \
  --local-provider-config ~/.config/quantstudio/providers.json \
  --provider-credential-dir ~/.config/quantstudio/provider-credentials
```

The token is not needed to load the application. A missing token leaves the provider blocked and is reported as a configuration problem. The current Tushare adapter's explicit connection check validates configuration/credential availability only; it does not make an implicit network request.

## Authorization remains fail-closed

The example intentionally uses `license_id: UNVERIFIED`, `verified: false`, `raw_retention_allowed: false`, and an empty `usage_evidence` list. It cannot fetch or ingest data. After an account/token is obtained, update only the credential file. Do not change authorization flags to make the adapter work. The exact provider terms, dataset scope, local retention, normalization/derivation, display, backup, automation and any commercial-use rights must be reviewed and entered as scoped evidence before access is enabled.

Configuration JSON must be a regular file owned by the current user with permissions no broader than `0600`; symlinks and files larger than 1 MiB are rejected. Credential directories must be user-owned and private (`0700` or stricter); credential files must be regular, user-owned, single-link files with permissions no broader than `0600` and a maximum size of 8 KiB.

## Current implementation boundary

The shared credential-directory is now passed into the existing Tushare adapter, and the local provider config loader accepts an injected credential resolver. The existing configuration shape is intentionally retained for compatibility.

This commit does not claim that AKShare, BaoStock, Sina, Eastmoney or Xueqiu adapters are implemented or authorized. They will use the same `credential_ref` mechanism where required, but each adapter still needs its own verified API contract, upstream lineage, field/unit semantics, rate-limit handling, deterministic tests and provider-specific authorization evidence before it is registered for live access.
