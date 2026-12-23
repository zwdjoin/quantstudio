# M2.4 anomaly analyzer contract — implementation v3

The analyzer is a local-only, read-only aggregate over the repository's candidate 32-byte little-endian record layout. That layout is a parser hypothesis, not a verified real TDX specification. It MUST NOT normalize, repair, publish, or infer field units or semantics.

## Safety and output

- Open regular files read-only through a root directory descriptor, applying `O_NOFOLLOW` to every directory component and the leaf; stream 4096-record chunks. Compare the opened file's device, inode, size and nanosecond mtime before/after, and reopen the anchored relative path to detect replacement.
- Reject symlink files/directories and path escapes. A changing or unreadable file is counted as incomplete, never silently treated as valid.
- Emit aggregate class counts, 256 coarse unsigned-value bins, coarse date-year buckets, and frequency-count buckets only. No raw rows, exact field values, paths, filenames, symbols, or reversible samples. Per-file identifiers are keyed random pseudonyms and stable only within a report.
- Reports are created with exclusive create, mode 0600, outside source and repository; never overwrite.
- Report `complete=false` if discovery or any candidate file scan fails. Preserve classified totals and failure counts. The file count invariant covers discovered candidate entries only; if directory traversal reports an error, `source_directory_total_known=false` and the candidate total is a lower bound.
- For aligned files, `records_expected` comes from initial byte length. Each successfully decoded record is exactly one of valid/anomalous. A changed or failed file is quarantined as a whole and contributes no global records; its expected record count is rejected and any not-read count is reported separately. Unaligned bytes are not guessed into records.
- An aligned byte sequence is only an `aligned_candidate_layout`; the analyzer does not recognize headers, prove truncation, or identify historical format versions. Alignment differences remain candidates/unknowns, not format evidence.
- Zero-activity runs are separate for zero-volume/nonzero-OHLC, zero-volume/all-zero-OHLC and zero-amount. Run lengths are record-position lengths, date labels are coarse year buckets, and runs never merge across files. They do not imply trading-session continuity or suspension.
- Tail-frequency candidates use fixed-capacity Misra–Gries (64) and expose only lower-frequency buckets; the 256-bin unsigned histogram is fixed-size. Quantile intervals are value-bin intervals of width 2**24, not rank approximations. No negative values can occur in this candidate unsigned layout.
- Ctrl-C/exception aborts before a report is written. Recovery is a safe full restart from source; no resumable checkpoint is claimed or persisted.
- Keep every financial meaning, byte order applicability, units, precision, historical format applicability and PIT status UNKNOWN absent independent normative evidence.

## Classification contract

Record anomaly labels are multi-label. Report both distinct anomalous-record count and per-label hit count. Labels are structural observations only: invalid date, duplicate date, non-monotonic date, zero/negative price, high-below-low, open/close outside range, invalid amount, zero volume/amount, and opaque nonzero tail. Do not call these business errors. The binary candidate has unsigned price slots, so negative-price handling is tested only at the Standard Model layer.

Files are classified by discovery rejection, empty, non-32-byte-aligned, unstable/unreadable, or aligned candidate layout. Alignment alone does not prove a format version. Header status is `NOT_INFERRED_NO_HEADER_CONTRACT`; historical format status remains `UNKNOWN`.

## Limits

This tool cannot determine exchange sessions, listing status, suspension, vendor units, semantic tail meaning, or PIT availability. Correlations and value distributions are research leads only. A whole-file restart is safe but may repeat completed work after interruption; checkpoint/resume is a future feature.
