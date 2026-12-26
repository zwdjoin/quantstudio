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
