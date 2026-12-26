# Local TDX Asset Inventory Contract

## Scope

The inventory command accepts one explicitly configured local root. It never
walks above that root, follows symlinks, writes into the source tree, or turns
filesystem timestamps into vendor publication or PIT times. Its detailed output
contains local filenames, per-file hashes and date/count metadata; it must be
written to a private directory outside the repository and source root.

Run it on the authorized Mac only:

```sh
python scripts/tdx_asset_inventory.py --root /authorized/tdx/root \
  --output /private/audit/tdx-assets.json
```

The output is a private audit artifact and must not be attached to a public PR.
Tests use generated synthetic `.day` files.

## Interpretation

- A filename accepted by the candidate DAY decoder is a source symbol candidate,
  not a verified instrument identity or asset type.
- A structurally aligned file is only a candidate layout result. It does not
  certify the official format, OHLC scaling, volume/amount units, adjustment
  basis, authorization, calendar coverage or historical availability.
- Malformed and anomalous rows remain visible in the report. They are not
  corrected or silently omitted from the source.
- A missing record remains unknown. It is not classified as a suspension.
- File creation/modification times are filesystem metadata only.

## Current local observation

The authorized directory scan found daily `.day` files only. No minute-bar,
security-master, sector/industry, corporate-action, factor, financial, index
constituent, or historical-backup files were present in that directory. TDX
code prefixes are retained as source identifiers; the asset class/name/lifecycle
is unknown because no local security master was found. Detailed counts,
identifiers, hashes, anomalies and paths are held only in the private local
inventory report.

This observation covers only the configured directory. It says nothing about
other TDX installations or files outside that authorized root.
