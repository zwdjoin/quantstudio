"""Bounded, non-PIT research over one immutable local TDX DAY file snapshot."""
from decimal import Decimal, InvalidOperation
from pathlib import Path
from datetime import date

from .tdx_local_source import query_bars
from pfrt.backtest import simulate_candidate_snapshot


def _scale(value: str) -> str:
    if not isinstance(value, str) or len(value) > 32:
        raise ValueError("CANDIDATE_SCALE_INVALID")
    try:
        result = Decimal(value)
    except InvalidOperation:
        raise ValueError("CANDIDATE_SCALE_INVALID") from None
    if (not result.is_finite() or result < Decimal("0.00000001")
            or result > Decimal("1000000000000") or result.as_tuple().exponent < -8):
        raise ValueError("CANDIDATE_SCALE_INVALID")
    return format(result, "f")


def run_candidate_backtest(*, source_root: Path, symbol: str, source_version: str,
                           start: str, end: str, formula: str, initial_cash: str,
                           quantity: int, commission_per_fill: str, slippage_bps: str,
                           buy_fee_bps: str, sell_fee_bps: str,
                           price_divisor: str, volume_multiplier: str,
                           turnover_multiplier: str) -> dict:
    """Run on a selected local file hash; never emits PIT or Standard records."""
    scales = {"price_divisor": _scale(price_divisor),
              "volume_multiplier": _scale(volume_multiplier),
              "turnover_multiplier": _scale(turnover_multiplier)}
    try:
        parsed_start, parsed_end = date.fromisoformat(start), date.fromisoformat(end)
    except (TypeError, ValueError):
        raise ValueError("CANDIDATE_RANGE_INVALID") from None
    if parsed_start.isoformat() != start or parsed_end.isoformat() != end or parsed_start > parsed_end:
        raise ValueError("CANDIDATE_RANGE_INVALID")
    source = query_bars(source_root, symbol, start="0001-01-01", end=end)
    if source["source_version"] != source_version:
        raise ValueError("LOCAL_TDX_SOURCE_VERSION_CHANGED")
    bars = []
    for row in source["rows"]:
        raw = row["raw"]
        divisor = Decimal(scales["price_divisor"])
        bars.append({
            "instrument_id": "TDX_LOCAL:" + symbol,
            "period": "1d",
            "trade_date": row["trade_date"],
            "open": format(Decimal(raw["open_raw"]) / divisor, "f"),
            "close": format(Decimal(raw["close_raw"]) / divisor, "f"),
            "status": "OBSERVED",
        })
    context = {
        "source": "TDX_LOCAL",
        "source_version": source_version,
        "symbol": symbol,
        "identity_status": "SOURCE_CODE_ONLY",
        "price_basis": "ORIGINAL_FILE_CANDIDATE; adjustment status UNKNOWN",
        "price_divisor": scales["price_divisor"],
        "volume_multiplier": scales["volume_multiplier"],
        "turnover_multiplier": scales["turnover_multiplier"],
        "pit_status": "NOT_VERIFIED",
        "calendar_status": "NOT_VERIFIED",
        "corporate_actions_status": "NOT_VERIFIED",
        "provider_terms": "UNKNOWN",
    }
    report = simulate_candidate_snapshot(
        instrument_id="TDX_LOCAL:" + symbol, bars=bars, formula=formula,
        initial_cash=initial_cash, quantity=quantity,
        commission_per_fill=commission_per_fill, version=source_version,
        signal_start=start, slippage_bps=slippage_bps,
        buy_fee_bps=buy_fee_bps, sell_fee_bps=sell_fee_bps,
        source_context=context)
    report.update({
        "source": "TDX_LOCAL",
        "source_version": source_version,
        "symbol": symbol,
        "range": {"start": start, "end": end},
        "assumptions": {
            "price_divisor": scales["price_divisor"],
            "volume_multiplier": scales["volume_multiplier"],
            "turnover_multiplier": scales["turnover_multiplier"],
            "price_basis": context["price_basis"],
            "fill_rule": "signal at observed close; fill at next observed bar open",
            "calendar": "observed source rows only; official sessions unknown",
            "fees_bps_and_fixed_fee": {"commission_per_fill": commission_per_fill,
                                        "slippage_bps": slippage_bps,
                                        "buy_fee_bps": buy_fee_bps,
                                        "sell_fee_bps": sell_fee_bps},
        },
        "input_quality": source["quality"],
        "provider_terms": "UNKNOWN",
    })
    return report
