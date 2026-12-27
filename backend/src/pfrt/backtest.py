"""Bounded single-asset daily backtest replay using the shared causal formula core.

This research subset uses raw prices and a fixed-order, fixed-fee synthetic model.
It is not a market rules engine or an execution/trading interface.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP
from typing import Any, Dict, Iterable, List, Mapping, Optional

from pfrt.indicators import evaluate, VERSION as INDICATOR_VERSION
from pfrt.datasets.model import utc


MAX_BARS = 10_000
MAX_FORMULA_BYTES = 512
MAX_MONEY = Decimal("1000000000000000")
MAX_MONEY_SCALE = 8


def _money(value: Any, name: str, *, positive: bool = False) -> Decimal:
    if not isinstance(value, (str, int, Decimal)) or isinstance(value, bool):
        raise ValueError(name)
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(name) from None
    # Bound both magnitude and scale before formatting any ledger values. This
    # rejects tiny/huge exponents that can expand to enormous strings in f format.
    parts = amount.as_tuple()
    if (
        not amount.is_finite()
        or (amount <= 0 if positive else amount < 0)
        or len(parts.digits) > 32
        or parts.exponent < -MAX_MONEY_SCALE
        or amount > MAX_MONEY
    ):
        raise ValueError(name)
    return amount


def _simulate_single_asset(
    *, instrument_id: str, bars: Iterable[Mapping[str, Any]], formula: str,
    initial_cash: Any, quantity: int, commission_per_fill: Any,
    version: str, as_of: str, _historical: bool = False, slippage_bps: Any = "0",
    buy_fee_bps: Any = "0", sell_fee_bps: Any = "0",
    _snapshot_research: bool = False, signal_start: Optional[str] = None,
    _execution_guard: bool = False,
    _cash_actions: Iterable[Mapping[str, Any]] = (),
) -> Dict[str, Any]:
    """Run a long-only close-vs-formula rule with next-observed-daily-open fills.

    A close signal on day D can only schedule a fill at the next returned bar's
    raw open. Positions are all-or-none, one fixed quantity, with a fixed
    per-fill commission. No leverage, shorting, slippage, corporate actions,
    or automatic liquidation are modeled.
    """
    if not isinstance(instrument_id, str) or not instrument_id or len(instrument_id) > 80:
        raise ValueError("BACKTEST_INSTRUMENT")
    if not isinstance(formula, str) or not formula or len(formula.encode("utf-8")) > MAX_FORMULA_BYTES:
        raise ValueError("BACKTEST_FORMULA")
    if type(quantity) is not int or not 1 <= quantity <= 1_000_000:
        raise ValueError("BACKTEST_QUANTITY")
    cash = _money(initial_cash, "BACKTEST_INITIAL_CASH", positive=True)
    commission = _money(commission_per_fill, "BACKTEST_COMMISSION")
    slip = _money(slippage_bps, "BACKTEST_SLIPPAGE")
    buy_fee = _money(buy_fee_bps, "BACKTEST_BUY_FEE")
    sell_fee = _money(sell_fee_bps, "BACKTEST_SELL_FEE")
    if max(slip, buy_fee, sell_fee) > 1000 or (not _historical and not _snapshot_research and any((slip, buy_fee, sell_fee))):
        raise ValueError("BACKTEST_COST")
    if _historical and _snapshot_research:
        raise ValueError("BACKTEST_VISIBILITY_MODE")
    if _execution_guard and not _historical:
        raise ValueError("BACKTEST_VISIBILITY_MODE")
    actions = list(_cash_actions)
    if actions and not _execution_guard:
        raise ValueError("BACKTEST_ACTION_MODE")
    if not isinstance(version, str) or len(version) != (32 if not _historical and not _snapshot_research else 64) or any(c not in "0123456789abcdef" for c in version):
        raise ValueError("BACKTEST_VERSION")
    if _snapshot_research:
        if as_of is not None:
            raise ValueError("BACKTEST_NON_PIT_AS_OF_FORBIDDEN")
        cutoff = None
        if signal_start is not None:
            try:
                if date.fromisoformat(signal_start).isoformat() != signal_start:
                    raise ValueError()
            except (TypeError, ValueError):
                raise ValueError("BACKTEST_SIGNAL_START") from None
    else:
        try:
            cutoff = utc(as_of)
        except (TypeError, ValueError):
            raise ValueError("BACKTEST_AS_OF")

    rows = list(bars)
    if not rows or len(rows) > MAX_BARS:
        raise ValueError("BACKTEST_BAR_COUNT")
    dates: List[str] = []
    closes: List[Optional[float]] = []
    normalized: List[Dict[str, Any]] = []
    previous = ""
    for raw in rows:
        if not isinstance(raw, Mapping) or raw.get("instrument_id") != instrument_id or raw.get("period") != "1d":
            raise ValueError("BACKTEST_BAR_SCOPE")
        day = raw.get("trade_date")
        try:
            date.fromisoformat(day)
        except (TypeError, ValueError):
            raise ValueError("BACKTEST_BAR_DATE") from None
        if day <= previous:
            raise ValueError("BACKTEST_BAR_ORDER")
        previous = day
        if _snapshot_research:
            if raw.get("status") != "OBSERVED" or raw.get("available_at") is not None:
                raise ValueError("BACKTEST_CANDIDATE_BAR_SCOPE")
            available_at = None
            status = "TRADING"
        else:
            try:
                available_at = utc(raw.get("available_at"))
            except (TypeError, ValueError):
                raise ValueError("BACKTEST_BAR_NOT_PIT_VISIBLE") from None
            if available_at > cutoff:
                raise ValueError("BACKTEST_BAR_NOT_PIT_VISIBLE")
            status = raw.get("status")
            if status not in ("TRADING", "SUSPENDED"):
                raise ValueError("BACKTEST_BAR_STATUS")
        close = None if raw.get("close") is None else _money(raw["close"], "BACKTEST_CLOSE", positive=True)
        open_price = None if raw.get("open") is None else _money(raw["open"], "BACKTEST_OPEN", positive=True)
        if status == "TRADING" and (close is None or open_price is None):
            raise ValueError("BACKTEST_TRADING_PRICE_MISSING")
        if status == "SUSPENDED" and (close is not None or open_price is not None):
            raise ValueError("BACKTEST_SUSPENSION_PRICE_PRESENT")
        execution = {}
        if _historical and status == "TRADING":
            if type(raw.get("open_buy_allowed")) is not bool or type(raw.get("open_sell_allowed")) is not bool:
                raise ValueError("BACKTEST_EXECUTION_RULES")
            tick = _money(raw.get("tick_size"), "BACKTEST_TICK", positive=True)
            upper = None if raw.get("limit_up") is None else _money(raw["limit_up"], "BACKTEST_LIMIT", positive=True)
            lower = None if raw.get("limit_down") is None else _money(raw["limit_down"], "BACKTEST_LIMIT", positive=True)
            if (upper is None) != (lower is None) or upper is not None and lower > upper:
                raise ValueError("BACKTEST_LIMIT")
            execution = dict(tick=tick, upper=upper, lower=lower,
                buy=raw["open_buy_allowed"], sell=raw["open_sell_allowed"])
            if _execution_guard:
                capacity = raw.get("open_available_quantity")
                open_at = utc(raw.get("open_at"))
                if type(capacity) is not int or capacity < 0 or open_at >= available_at:
                    raise ValueError("BACKTEST_OPEN_EVIDENCE")
                execution.update(capacity=capacity, open_at=open_at)
        normalized.append({"trade_date": day, "status": status, "open": open_price, "close": close,
                           "available_at": available_at, "execution":execution})
        dates.append(day)
        closes.append(None if close is None else float(close))

    values = evaluate(formula, {"C": closes})
    if not isinstance(values, list):
        raise ValueError("BACKTEST_FORMULA_OUTPUT")

    position = 0
    pending: Optional[Dict[str, Any]] = None
    fills: List[Dict[str, Any]] = []
    marks: List[Dict[str, Any]] = []
    orders: List[Dict[str, Any]] = []
    entitlements, receivables, distributions = {}, {}, []
    for index, bar in enumerate(normalized):
        for action in actions:
            aid = action["id"]
            if action["ex_date"] == bar["trade_date"]:
                amount = (Decimal(action["net_cash_per_share"]) * entitlements[aid]).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP)
                receivables[aid] = amount
            if action["pay_date"] <= bar["trade_date"] and aid in receivables:
                amount = receivables.pop(aid)
                cash += amount
                distributions.append(dict(action_id=aid, paid_on=bar["trade_date"], amount=format(amount, "f")))
        if pending is not None:
            order = pending
            pending = None
            if bar["status"] != "TRADING" or bar["open"] is None:
                orders.append({**order, "status": "CANCELLED", "reason": "NEXT_BAR_NOT_TRADING", "fill_date": bar["trade_date"]})
            else:
                price = bar["open"]
                execution = bar["execution"]
                fill_time = ({"fill_at": execution["open_at"]} if _execution_guard else
                             {"bar_available_at": bar["available_at"]} if bar["available_at"] is not None else {})
                if _historical:
                    side = order["side"].lower()
                    if _execution_guard and utc(order["signal_available_at"]) >= execution["open_at"]:
                        raise ValueError("BACKTEST_SIGNAL_NOT_VISIBLE")
                    tick = execution["tick"]
                    direction = Decimal(1) if side == "buy" else Decimal(-1)
                    price = ((price * (1 + direction * slip / 10000) / tick)
                             .to_integral_value(rounding=ROUND_CEILING if side == "buy" else ROUND_FLOOR) * tick)
                    if _execution_guard and quantity > execution["capacity"]:
                        orders.append({**order, "status":"REJECTED", "reason":"OPEN_CAPACITY",
                                       "fill_date":bar["trade_date"]})
                        price = None
                    elif (not execution[side] or price <= 0 or execution["upper"] is not None and
                            not execution["lower"] <= price <= execution["upper"]):
                        orders.append({**order, "status":"REJECTED", "reason":"OPEN_RULE_OR_LIMIT",
                                       "fill_date":bar["trade_date"]})
                        price = None
                if price is None:
                    pass
                elif order["side"] == "BUY":
                    fee = commission + price * quantity * buy_fee / 10000
                    total = price * quantity + fee
                    if position != 0 or cash < total:
                        orders.append({**order, "status": "REJECTED", "reason": "POSITION_OR_CASH_LIMIT", "fill_date": bar["trade_date"]})
                    else:
                        cash -= total
                        position = quantity
                        fill = {**order, "status": "FILLED", "fill_date": bar["trade_date"], **fill_time, "price": format(price, "f"), "quantity": quantity, "commission": format(fee, "f"), "cash_after": format(cash, "f"), "position_after": position}
                        fills.append(fill)
                        orders.append(fill)
                elif order["side"] == "SELL":
                    fee = commission + price * position * sell_fee / 10000
                    proceeds = price * position - fee
                    if position != quantity or proceeds < 0:
                        orders.append({**order, "status": "REJECTED", "reason": "POSITION_OR_FEE_LIMIT", "fill_date": bar["trade_date"]})
                    else:
                        cash += proceeds
                        position = 0
                        fill = {**order, "status": "FILLED", "fill_date": bar["trade_date"], **fill_time, "price": format(price, "f"), "quantity": quantity, "commission": format(fee, "f"), "cash_after": format(cash, "f"), "position_after": position}
                        fills.append(fill)
                        orders.append(fill)
        close = bar["close"]
        for action in actions:
            if action["record_date"] == bar["trade_date"]:
                entitlements[action["id"]] = position
        balance = cash + sum(receivables.values(), Decimal(0))
        equity = balance if position == 0 else None if close is None else balance + close * position
        marks.append({"trade_date": bar["trade_date"], "cash": format(cash, "f"), "position": position, "close": None if close is None else format(close, "f"), "equity": None if equity is None else format(equity, "f"), "mark_status": "UNKNOWN_SUSPENDED" if close is None else "VALUED",
                      **({"dividend_receivable": format(sum(receivables.values(), Decimal(0)), "f")} if _execution_guard else {})})
        indicator = values[index]
        if close is None or indicator is None or (_snapshot_research and signal_start and bar["trade_date"] < signal_start):
            continue
        compare = Decimal(str(indicator))
        side = "BUY" if position == 0 and close > compare else "SELL" if position == quantity and close < compare else None
        if side is not None and pending is None:
            pending = {"side": side, "signal_date": bar["trade_date"], "rule": "CLOSE_GT_FORMULA" if side == "BUY" else "CLOSE_LT_FORMULA", "formula": formula}
            if bar["available_at"] is not None:
                pending["signal_available_at"] = bar["available_at"]
                if _execution_guard:
                    pending["submitted_at"] = bar["available_at"]
    if pending is not None:
        orders.append({**pending, "status": "PENDING", "reason": "NO_NEXT_BAR"})
    return {
        "version": version, "as_of": cutoff, "instrument_id": instrument_id,
        "formula": formula, "formula_engine": INDICATOR_VERSION, "price_view": "raw", "initial_cash": format(_money(initial_cash, "BACKTEST_INITIAL_CASH", positive=True), "f"),
        "quantity": quantity, "commission_per_fill": format(commission, "f"),
        "cash": format(cash, "f"), "position": position,
        "equity": marks[-1]["equity"], "fills": fills, "orders": orders,
        "equity_curve": marks,
        **({"distributions": distributions, "dividend_receivables": format(sum(receivables.values(), Decimal(0)), "f")}
           if _execution_guard else {}),
        "status": "COMPLETED" if all(mark["equity"] is not None for mark in marks) else "COMPLETED_WITH_UNKNOWN_MARKS",
        "model": ("EVIDENCED_DAILY_OPEN_CAPACITY_V1" if _execution_guard else
                  "LOCAL_REAL_NON_PIT_CANDIDATE_DAILY_NEXT_OBSERVED_OPEN_V1" if _snapshot_research else
                  "EVIDENCED_DAILY_NEXT_OPEN_RESEARCH_V1" if _historical else
                  "SYNTHETIC_DAILY_NEXT_OPEN_FIXED_QUANTITY_FIXED_FEE_V1"),
        "limitations": (["research simulation", "single asset", "raw prices and evidenced cash dividends only",
                         "opening capacity and price are evidenced assumptions", "no automatic liquidation"]
                        if _execution_guard else ["local real snapshot research candidate", "not PIT and no available_at claimed",
                          "single source code; security identity not verified", "price scale and basis are candidate assumptions",
                          "volume and turnover are not validated or used by this strategy",
                          "observed bars only; missing sessions are unknown", "calendar and corporate actions are unknown",
                          "historical revisions and survivor bias are unknown", "next observed bar open is a research fill assumption",
                          "not Standard or an execution/trading model"] if _snapshot_research else
                         ["research simulation", "single asset", "raw daily prices",
                          "fixed quantity", "no order book or intraday matching",
                          "corporate actions excluded", "no automatic liquidation"] if _historical else ["synthetic-only", "single asset", "raw daily prices", "fixed quantity and commission", "formula signals reuse the m04.2 binary64 output and are not ledger amounts", "no slippage or corporate actions", "no automatic liquidation", "not a market execution or trading model"]),
    }


def simulate_single_asset(*, instrument_id, bars, formula, initial_cash, quantity,
                          commission_per_fill, version, as_of):
    """Existing synthetic-only contract."""
    return _simulate_single_asset(instrument_id=instrument_id, bars=bars, formula=formula,
        initial_cash=initial_cash, quantity=quantity, commission_per_fill=commission_per_fill,
        version=version, as_of=as_of)


def simulate_candidate_snapshot(*, instrument_id, bars, formula, initial_cash, quantity,
                                commission_per_fill, version, signal_start,
                                slippage_bps, buy_fee_bps, sell_fee_bps,
                                source_context):
    """Run a causal strategy on observed rows without inventing PIT timestamps."""
    required = {"source", "source_version", "symbol", "identity_status", "price_basis",
                "price_divisor", "volume_multiplier", "turnover_multiplier", "pit_status",
                "calendar_status", "corporate_actions_status", "provider_terms"}
    if (not isinstance(source_context, dict) or set(source_context) != required
            or source_context.get("source") != "TDX_LOCAL"
            or source_context.get("source_version") != version
            or source_context.get("identity_status") != "SOURCE_CODE_ONLY"
            or source_context.get("pit_status") != "NOT_VERIFIED"
            or source_context.get("calendar_status") != "NOT_VERIFIED"
            or source_context.get("corporate_actions_status") != "NOT_VERIFIED"
            or source_context.get("provider_terms") != "UNKNOWN"):
        raise ValueError("BACKTEST_SOURCE_CONTEXT")
    context = dict(source_context)
    for key in ("price_divisor", "volume_multiplier", "turnover_multiplier"):
        context[key] = format(_money(context[key], "BACKTEST_CANDIDATE_SCALE", positive=True), "f")
    result = _simulate_single_asset(
        instrument_id=instrument_id, bars=bars, formula=formula,
        initial_cash=initial_cash, quantity=quantity,
        commission_per_fill=commission_per_fill, version=version, as_of=None,
        _snapshot_research=True, signal_start=signal_start,
        slippage_bps=slippage_bps, buy_fee_bps=buy_fee_bps,
        sell_fee_bps=sell_fee_bps)
    return {"status": "RESEARCH_CANDIDATE_ONLY", "scope": "LOCAL_REAL",
            "source_context": context, "result": result,
            "strict_pit_allowed": False, "standard_allowed": False}
