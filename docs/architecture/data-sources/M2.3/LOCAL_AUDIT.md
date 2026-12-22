# Local read-only audit and report

M2.3 extends the existing `pfrt.datasets.day_audit` implementation; it does not create a second Center store or import pipeline. The scanner uses the existing external-root check, refuses symlink paths/files, opens source records read-only with `O_NOFOLLOW`, streams fixed-size chunks, and checks source size/mtime stability during the scan.

The aggregate report contains no raw records, prices, file paths or instrument identifiers. It reports structural error counts and emits unit-verification tasks. It explicitly labels all real TDX fields UNKNOWN, calendar session comparison not evaluated, missing sessions UNKNOWN, and strict PIT disabled. Aggregate counts can still fingerprint a source; the report is marked `external_release_allowed: false` and must be reviewed/redacted before sharing.

To create a private report on a local machine, run the tool only after choosing a permitted local source directory and an output location outside both the source tree and Git repository:

```sh
python -m pfrt.datasets.day_audit "/absolute/path/to/authorized/source" \
  --output "/absolute/path/outside/source/tdx-audit.json"
```

The output must be a new path; it is created with mode `0600` and will not overwrite an existing file. The cloud task did not run this command against the user’s Mac source directory. Tests use temporary synthetic records only and check that source bytes remain unchanged.

## Checks and limits

- Record length alignment, date parse/order, adjacent duplicate dates, OHLC relationships, amount finite/nonnegative, zero-activity observation, and opaque final-word nonzero count.
- `date_errors` includes duplicate/out-of-order dates. A nonzero tail is only counted, never assigned meaning.
- Missing sessions cannot be computed without a verified, effective-dated exchange calendar and instrument scope; the report leaves them UNKNOWN.
- OHLC values are not rescaled, and volume/amount are not converted. Structural success does not mark a financial field verified.
- The tool does not edit, repair, rename, copy or publish source files. It does not create standardized records or strict PIT data.
