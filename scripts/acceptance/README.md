# Independent acceptance checks

The verifier uses Python's standard library. It does not import QuantStudio's
calculation code. It reads only the explicitly supplied JSON file. Use a private
directory outside the repository for inputs and output. Do not commit either.
The output is created exclusively with mode 0600. Exit codes are 0 for technical
PASS, 1 for FAIL and 2 for BLOCKED or a command-line error.

```sh
python3 scripts/acceptance/verify.py data --input /private/path/input.json --output /private/path/new-report.json --authorized-local
python3 scripts/acceptance/verify.py backtest --input /private/path/run.json --output /private/path/new-run-report.json --authorized-local
PYTHONPATH="$PWD/backend/src" .venv311/bin/python -m unittest discover -s backend/tests/acceptance -v
```

Synthetic examples of the input structure are in
`backend/tests/acceptance/test_independent_acceptance.py`. The data input
contains explicit raw-to-standard scales, units, listing dates, calendar
states and independent reference rows in standard units. Missing observations
are distinguished from independently supplied suspension status. Comparisons
are exact after scaling. Record differences and verify source precision
separately before interpreting mismatches.

Backtest input supplies bars, formula, cutoff, parameters and the published
inner `result` object. Supported signal formulas are C and MA(C,n). The
historical model additionally takes explicit slippage and fee basis points,
tick sizes, price bounds and open permissions. Its published metrics are
checked against the independent ledger. Other formulas and models are blocked.
Decimal reference means can differ from the production binary64 indicator near
a comparison boundary; investigate any discrepancy.

A PASS checks the provided values only. The program cannot authenticate
authorization, source documents, actual calendar provenance, timestamps or
independent references. LOCAL_AUTHORIZED inputs therefore remain BLOCKED
pending separate evidence review. It cannot grant Standard Dataset or PIT
admission.

## Local TDX audit

`python scripts/acceptance/tdx_local_audit.py --help` describes the separate
read-only local audit. Supply an authorized source file, explicit symbol,
optional Raw and experimental versions, and optional private reference JSON.
The output must be a new file in a private directory outside the repository.
Exit 1 reports differences, including reference rounding mismatches. The
reference schema requires a symbol, source, price basis, display conversion
factors and decimal precision for each field. Optional event references contain
a symbol, source and dated event types. A matching event date does not establish
complete corporate-action coverage or historical availability. Detailed inputs
and outputs must remain local.

## TDX unit and float32 hypotheses

python scripts/acceptance/tdx_reference_diagnostics.py --help describes the companion diagnostic. It reuses the independent DAY decoder and emits all supplied sample values, candidate scale matrices and float32 neighboring representable values. It marks indexed excerpts NOT VERIFIED as a source. Output contains private financial data, so keep it outside the repository in a 0600 file under a private directory.

## PR CI merge gate

`python scripts/acceptance/pr_merge_gate.py --help` describes the fail-closed
PR preflight. It accepts only an open, non-draft PR to `main` with confirmed
mergeability, the named QuantStudio pull-request workflow present, and every
reported check successful. It reads the PR head before and after check status;
when explicitly enabled, it pins the GitHub Auto Merge request to that exact
head SHA. Pending, failed, cancelled, skipped, missing or unrelated-event
checks block the request. The command does not edit branch protection.

Run a read-only preflight first:

```sh
python scripts/acceptance/pr_merge_gate.py 123
```

After inspecting the successful preflight, an authorized operator may request
Auto Merge with a new private report path:

```sh
python scripts/acceptance/pr_merge_gate.py 123 --enable-auto-merge --report /private/path/pr-123-merge-gate.json
```

The action path is intentionally explicit. A GitHub Auto Merge request by
itself is not treated as evidence that CI passed.
