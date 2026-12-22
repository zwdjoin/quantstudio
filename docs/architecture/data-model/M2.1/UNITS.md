# M2.1 Unit and precision evidence

## Evidence-backed scope

ISO 4217 is a currency-code/minor-unit reference. It is not a price tick, share lot, contract multiplier, trading volume, or turnover unit standard. SEC Rule 612 is scoped to NMS stocks and contains eligibility/price-dependent minimum pricing increments. The exact effective eCFR version, thresholds and eligibility inputs are not pinned here, so this evidence remains PENDING and no numeric US tick validation is enabled. Exchange product rules must be added with date and instrument scope before converting a field to a verified market rule.

## Unit contract

A unit definition is immutable, dimensioned and scoped by market, asset type, field and validity interval. Currency is part of compatibility: two monetary units cannot convert across currencies without a separate, sourced, time-aware FX rule. `as_of` is required for conversions and the unit effective interval is checked as half-open `[effective_from, effective_to)`. Conversion is permitted only between compatible dimensions and requires a deterministic exact scale and explicit rounding mode. A unit is VERIFIED only when an evidence reference is present and the evidence scope covers the record; a missing or PENDING registry reference cannot silently promote `UNKNOWN`. Numeric magnitude is never used to infer a unit. Data from separate sources retains separate unit declarations until an explicit conversion has been recorded.

`amount` is an amount in an explicit currency and denomination. `volume` may be shares, lots, contracts or another quantity and must not be merged across units. Currency minor units do not imply traded-price decimal precision.

## Pending catalog entries

CN/HK lot sizes and instrument-specific tick schedules; contract multipliers; yield conventions; vendor volume/amount scale; and historical effective dates require more scoped official evidence. These remain UNKNOWN/PENDING and block strict normalization.
