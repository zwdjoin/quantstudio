"""Independent arithmetic checks for the bounded synthetic single-asset ledger.

This validates saved cash, position and equity marks against fills. It does not
regenerate signals, validate market evidence, or certify research eligibility.
"""
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone


MODEL = "SYNTHETIC_DAILY_NEXT_OPEN_FIXED_QUANTITY_FIXED_FEE_V1"


def _decimal(value):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return number if number.is_finite() else None


def audit_backtest_run(run):
    if not isinstance(run, dict) or not isinstance(run.get("result"), dict):
        raise ValueError("BACKTEST_RUN_INVALID")
    result = run["result"]
    if result.get("model") != MODEL:
        return {
            "run_id": run.get("id"),
            "status": "UNSUPPORTED",
            "reason": "LEDGER_MODEL_UNSUPPORTED",
            "model": result.get("model"),
            "limitations": ["Only the fixed-quantity fixed-fee synthetic daily model is audited."],
        }

    definition = run.get("definition") or {}
    issues = []

    def check(ok, code, date=None):
        if not ok:
            issues.append({"code": code, "date": date})

    check(result.get("version") == definition.get("version"), "VERSION_BINDING")
    check(result.get("instrument_id") == definition.get("instrument_id"), "INSTRUMENT_BINDING")
    def timestamp(value):
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            return parsed.astimezone(timezone.utc) if parsed.tzinfo else None
        except (ValueError, TypeError):
            return None
    result_as_of, definition_as_of = timestamp(result.get("as_of")), timestamp(definition.get("as_of"))
    check(result_as_of is not None and result_as_of == definition_as_of, "AS_OF_BINDING")

    initial = _decimal(result.get("initial_cash"))
    starting_cash = _decimal(definition.get("initial_cash"))
    fee = _decimal(result.get("commission_per_fill"))
    definition_fee = _decimal(definition.get("commission_per_fill"))
    quantity = definition.get("quantity")
    check(initial is not None and initial > 0, "INITIAL_CASH_INVALID")
    check(starting_cash is not None and initial == starting_cash, "INITIAL_CASH_BINDING")
    check(fee is not None and fee >= 0, "FIXED_FEE_INVALID")
    check(definition_fee is not None and fee == definition_fee, "FIXED_FEE_BINDING")
    check(type(quantity) is int and quantity > 0 and result.get("quantity") == quantity,
          "QUANTITY_BINDING")

    marks = result.get("equity_curve")
    fills = result.get("fills")
    if (not isinstance(marks, list) or not marks or not isinstance(fills, list) or
            any(not isinstance(mark, dict) or
                not {"trade_date", "cash", "position", "close", "equity"} <= set(mark)
                for mark in marks)):
        raise ValueError("BACKTEST_LEDGER_INVALID")
    dates = [mark["trade_date"] for mark in marks]
    if not all(isinstance(day, str) for day in dates):
        raise ValueError("BACKTEST_LEDGER_INVALID")
    check(dates == sorted(set(dates)), "MARK_ORDER")

    by_date = {}
    for fill in fills:
        day = fill.get("fill_date") if isinstance(fill, dict) else None
        if day not in dates or day in by_date:
            issues.append({"code": "FILL_DATE", "date": day})
            continue
        by_date[day] = fill

    cash = initial if initial is not None else Decimal(0)
    position = 0
    for mark in marks:
        day = mark["trade_date"]
        fill = by_date.get(day)
        if fill:
            side = fill.get("side")
            price = _decimal(fill.get("price"))
            fill_fee = _decimal(fill.get("commission"))
            qty = fill.get("quantity")
            check(side in ("BUY", "SELL"), "FILL_SIDE", day)
            check(price is not None and price > 0, "FILL_PRICE", day)
            check(type(qty) is int and qty == quantity, "FILL_QUANTITY", day)
            check(fill_fee is not None and fee is not None and fill_fee == fee,
                  "FILL_FEE", day)
            if price is not None and fill_fee is not None and type(qty) is int and qty > 0:
                if side == "BUY":
                    check(position == 0 and cash >= price * qty + fill_fee,
                          "BUY_BALANCE", day)
                    cash -= price * qty + fill_fee
                    position += qty
                elif side == "SELL":
                    check(position == qty, "SELL_POSITION", day)
                    cash += price * qty - fill_fee
                    position -= qty
                check(_decimal(fill.get("cash_after")) == cash, "FILL_CASH_AFTER", day)
                check(fill.get("position_after") == position, "FILL_POSITION_AFTER", day)

        mark_cash = _decimal(mark.get("cash"))
        mark_position = mark.get("position")
        check(mark_cash is not None and mark_cash == cash, "MARK_CASH", day)
        check(type(mark_position) is int and mark_position == position,
              "MARK_POSITION", day)
        close = None if mark.get("close") is None else _decimal(mark.get("close"))
        check(mark.get("close") is None or (close is not None and close > 0),
              "MARK_CLOSE", day)
        expected_equity = None if position and close is None else cash + (close or Decimal(0)) * position
        actual_equity = None if mark.get("equity") is None else _decimal(mark.get("equity"))
        check((expected_equity is None and actual_equity is None) or
              (expected_equity is not None and actual_equity == expected_equity),
              "MARK_EQUITY", day)

    check(_decimal(result.get("cash")) == cash, "FINAL_CASH")
    check(result.get("position") == position, "FINAL_POSITION")
    check((result.get("equity") is None and marks[-1].get("equity") is None) or
          result.get("equity") == marks[-1].get("equity"), "FINAL_EQUITY")
    return {
        "run_id": run["id"],
        "model": MODEL,
        "version": result.get("version"),
        "as_of": result.get("as_of"),
        "instrument_id": result.get("instrument_id"),
        "status": "PASS" if not issues else "FAIL",
        "sessions": len(marks),
        "fills": len(fills),
        "issues": issues,
        "limitations": [
            "Checks ledger arithmetic against saved fills and equity marks.",
            "Does not independently regenerate strategy signals or authenticate source evidence.",
            "Does not confer research eligibility or trading permission.",
        ],
    }
