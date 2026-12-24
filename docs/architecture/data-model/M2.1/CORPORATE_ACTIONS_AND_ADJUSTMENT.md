# M2.1 Corporate action and adjustment semantics

## Separate event and information times

The standard model preserves `announced_at`, `available_at`, `revision`, `record_date`, `ex_date`, `effective_date`, `pay_date`, and ingestion provenance separately. The synthetic adjustment contract also accepts optional `announced_at` and `revised_at`; availability cannot precede announcement, and an explicit revision time cannot precede availability. The trading event's ex-date is not substituted for disclosure availability. PIT uses `available_at`, never the report/event date as a proxy.

Dates remain source-scoped and append-only. A correction creates a new revision with its own source and availability time. The PIT selector chooses one latest visible revision per event and source. If multiple sources publish different visible values, computation fails with a source conflict until a source is explicitly selected. Same-ex-date components must be represented as one composite event; applying separate theoretical factors using the same previous close would double-count the event.

No universal order among announcement, record, ex, effective and payment dates is asserted. The relationship depends on the action and applicable market rule. The `CORPACTION.GLOBAL.DATE_RELATIONS` evidence item remains `PENDING`; no production release or adapter can promote it based on these synthetic examples.

## Raw and adjusted prices

Raw bars are immutable inputs. Adjusted bars and factors are derived, versioned research views. The existing Center already owns factor storage and `adjusted_bars`; the M2.1 calculator below is an input-to-factor contract and does not replace Center storage. Its outputs include selected source/revision IDs, method version, and factor basis. Provider-supplied adjusted series remain provider-specific and are not silently equated with this internal policy.

## Internal synthetic ex-price policy

The executable policy is explicitly named `synthetic-terp-v1`. M2 action records now distinguish `RIGHTS_PER_OLD_SHARE`, `ADDITIONAL_SHARES_PER_OLD_SHARE` and `POST_EVENT_SHARES_PER_OLD_SHARE`; the corresponding ratio values are not overloaded across action types. Rights records require a subscription price and currency. It is an arithmetic contract for hand-recomputable synthetic examples, not an SSE/SZSE/HKEX/US rule and not a claim about any provider's historical adjusted-price convention.

For previous/reference close `P`, cash distribution per old share `C`, new shares per old share from bonus/transfer/split `K`, rights shares per old share `R`, and rights subscription price `S`, the synthetic theoretical post-event reference price and continuity factor are:

`P_post = (P - C + R*S) / (K + R)`

`f = P_post / P`

For no share change use `K=1`; a 2-for-1 split has `K=2`, a 1-for-2 consolidation has `K=0.5`, and a 50% bonus/transfer has `K=1.5`. A pure rights issue uses `K=1` and its explicit `R` and `S`. Missing/inconsistent terms, nonpositive denominator/result, unknown currency, or unknown PIT availability fail closed. Cash is treated as a gross amount in the event currency; tax, fees, withholding, fractional-share settlement and market rounding rules are excluded.

Hand-checkable synthetic factors at `P=100`, rounded to 8 decimal places using `ROUND_HALF_UP`:

| Event | Terms | Calculation | `f` |
|---|---|---|---:|
| Cash dividend | `C=1`, `K=1`, `R=0` | `(100-1)/100` | 0.99000000 |
| Rights issue | `C=0`, `K=1`, `R=0.25`, `S=60` | `(100+0.25*60)/(100*1.25)` | 0.92000000 |
| Bonus issue | `K=1.5` | `100/(100*1.5)` | 0.66666667 |
| Capitalization/transfer | `K=1.2` | `100/(100*1.2)` | 0.83333333 |
| Split | `K=2` | `100/(100*2)` | 0.50000000 |
| Reverse split | `K=0.5` | `100/(100*0.5)` | 2.00000000 |

Bonus and capitalization are retained as distinct action types even though this simplified internal arithmetic uses the same share-ratio term. That does not establish equivalent legal or tax treatment.

## Explicit adjustment modes

- `RAW`: no factor application; exact raw input is returned.
- `FORWARD_TO_BASIS`: for a row before an event and a later `basis_date`, multiply the row by each selected event factor where `row_date < ex_date <= basis_date`.
- `BACKWARD_TO_ORIGIN`: for a row after an event and an earlier basis date, divide by each selected event factor where `basis_date < ex_date <= row_date`.

These names define QuantStudio's synthetic calculation direction; they do not presume vendor meanings of “forward adjusted” or “backward adjusted”. Changing `basis_date` recomputes the selected event set. Factors are rounded at the declared precision and mode; each selected `(event_id, source_id, revision_id, factor)` is returned as lineage. Events are selected as-of the caller's PIT cutoff, with one latest visible revision per event/source. Same-event revisions are never multiplied together.

## Pending external rules

No official market-wide source in the current registry establishes the exact date relationships, price-reference conventions, tax basis, rounding and rights/combined-event method needed to classify `synthetic-terp-v1` as verified for any real market. Cash/rights/bonus/split factors therefore remain `INTERNAL_POLICY` for synthetic testing only. Do not publish them as verified market adjusted prices or use them in an Adapter until a market/product-scoped rule is cited and reviewed.
