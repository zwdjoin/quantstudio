"""Bounded single-asset daily backtest replay using the shared causal formula core.

This research subset uses raw prices and a fixed-order, fixed-fee synthetic model.
It is not a market rules engine or an execution/trading interface.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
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


def simulate_single_asset(
    *, instrument_id: str, bars: Iterable[Mapping[str, Any]], formula: str,
    initial_cash: Any, quantity: int, commission_per_fill: Any,
    version: str, as_of: str,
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
    if not isinstance(version, str) or len(version) != 32 or any(c not in "0123456789abcdef" for c in version):
        raise ValueError("BACKTEST_VERSION")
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
        normalized.append({"trade_date": day, "status": status, "open": open_price, "close": close, "available_at": available_at})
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
    for index, bar in enumerate(normalized):
        if pending is not None:
            order = pending
            pending = None
            if bar["status"] != "TRADING" or bar["open"] is None:
                orders.append({**order, "status": "CANCELLED", "reason": "NEXT_BAR_NOT_TRADING", "fill_date": bar["trade_date"]})
            else:
                price = bar["open"]
                if order["side"] == "BUY":
                    total = price * quantity + commission
                    if position != 0 or cash < total:
                        orders.append({**order, "status": "REJECTED", "reason": "POSITION_OR_CASH_LIMIT", "fill_date": bar["trade_date"]})
                    else:
                        cash -= total
                        position = quantity
                        fill = {**order, "status": "FILLED", "fill_date": bar["trade_date"], "bar_available_at": bar["available_at"], "price": format(price, "f"), "quantity": quantity, "commission": format(commission, "f"), "cash_after": format(cash, "f"), "position_after": position}
                        fills.append(fill)
                        orders.append(fill)
                elif order["side"] == "SELL":
                    proceeds = price * position - commission
                    if position != quantity or proceeds < 0:
                        orders.append({**order, "status": "REJECTED", "reason": "POSITION_OR_FEE_LIMIT", "fill_date": bar["trade_date"]})
                    else:
                        cash += proceeds
                        position = 0
                        fill = {**order, "status": "FILLED", "fill_date": bar["trade_date"], "bar_available_at": bar["available_at"], "price": format(price, "f"), "quantity": quantity, "commission": format(commission, "f"), "cash_after": format(cash, "f"), "position_after": position}
                        fills.append(fill)
                        orders.append(fill)
        close = bar["close"]
        equity = cash if position == 0 else None if close is None else cash + close * position
        marks.append({"trade_date": bar["trade_date"], "cash": format(cash, "f"), "position": position, "close": None if close is None else format(close, "f"), "equity": None if equity is None else format(equity, "f"), "mark_status": "UNKNOWN_SUSPENDED" if close is None else "VALUED"})
        indicator = values[index]
        if close is None or indicator is None:
            continue
        compare = Decimal(str(indicator))
        side = "BUY" if position == 0 and close > compare else "SELL" if position == quantity and close < compare else None
        if side is not None and pending is None:
            pending = {"side": side, "signal_date": bar["trade_date"], "signal_available_at": bar["available_at"], "rule": "CLOSE_GT_FORMULA" if side == "BUY" else "CLOSE_LT_FORMULA", "formula": formula}
    if pending is not None:
        orders.append({**pending, "status": "PENDING", "reason": "NO_NEXT_BAR"})
    return {
        "version": version, "as_of": cutoff, "instrument_id": instrument_id,
        "formula": formula, "formula_engine": INDICATOR_VERSION, "price_view": "raw", "initial_cash": format(_money(initial_cash, "BACKTEST_INITIAL_CASH", positive=True), "f"),
        "quantity": quantity, "commission_per_fill": format(commission, "f"),
        "cash": format(cash, "f"), "position": position,
        "equity": marks[-1]["equity"], "fills": fills, "orders": orders,
        "equity_curve": marks,
        "status": "COMPLETED" if all(mark["equity"] is not None for mark in marks) else "COMPLETED_WITH_UNKNOWN_MARKS",
        "model": "SYNTHETIC_DAILY_NEXT_OPEN_FIXED_QUANTITY_FIXED_FEE_V1",
        "limitations": ["synthetic-only", "single asset", "raw daily prices", "fixed quantity and commission", "formula signals reuse the m04.2 binary64 output and are not ledger amounts", "no slippage or corporate actions", "no automatic liquidation", "not a market execution or trading model"],
    }
