# M2.1 Corporate action and adjustment semantics

## Event dates

`announced_at` is information time and participates in PIT eligibility. `record_date`, `ex_date`, `pay_date`, and `effective_date` are separate business dates; none is inferred from another. A source can revise any date, so revisions are append-only, source-scoped records. Cross-date ordering is not globally asserted because action types and market rules differ. A type-specific relation is validated only when a scoped evidence rule defines it. `available_at` must be known for PIT use and cannot be backfilled from an event date.

## Raw and adjusted prices

Raw bars are immutable inputs. Adjusted bars/factors are derived, versioned outputs that pin the method version, basis date, source/action revisions, rounding and input lineage. Provider-supplied adjusted series are provider-specific observations and must not be mixed with an internal calculation as if equivalent.

No general market-wide cash dividend/rights/bonus adjustment formula is asserted by this release. Such rules need scoped evidence and explicit treatment of taxes, subscription price, currency, rounding, and market effective dates.

## Synthetic arithmetic contract

The executable synthetic split helper accepts an explicit row date, basis date and PIT `as_of`. It multiplies all split ratios where `row_date < ex_date <= basis_date` and the action revision was available by `as_of`; it returns selected revision IDs as lineage. Unknown availability fails closed. This helper defines only the internal test convention “adjust pre-event rows to an explicit later basis”; it does not label this as a market-wide forward/backward convention.

For a synthetic pure split of `S=2` new shares for each old share, with no cash leg, the internal split-only mapping is price factor `1/S=0.5` and volume factor `S=2`. A synthetic pre-event close 100 and volume 10 becomes adjusted close 50 and volume 20; notional remains 1,000. This tests arithmetic and provenance only; it is explicitly `INTERNAL_POLICY`, not a provider or exchange adjustment formula. PIT may use an event only after its `available_at` cutoff. The helper has no cash dividend, rights, tax, currency conversion or supplier adjustment implementation; those remain pending.

## Pending

Cash dividends, rights issues, combined events, withholding tax, and market-specific ex-date reference-price formulas are pending. Do not publish them as verified adjusted prices until a scoped rule and tests exist.
