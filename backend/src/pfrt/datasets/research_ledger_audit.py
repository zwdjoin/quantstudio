"""Independent accounting checks for a saved, guarded research result.

This does not regenerate signals or authenticate market inputs. It checks the
ledger arithmetic independently of the execution engine.
"""
from datetime import date
from decimal import Context, Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, localcontext
from zoneinfo import ZoneInfo
from datetime import datetime

from .model import utc
from .trust_registry import digest


def _amount(value):
    try:
        n = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError("LEDGER_NUMBER") from None
    if not n.is_finite() or n < 0 or n.adjusted() > 20 or n.as_tuple().exponent < -20:
        raise ValueError("LEDGER_NUMBER")
    return n


def audit_ledger(run, spec):
    with localcontext(Context(prec=28)):
        return _audit(run, spec)


def _audit(run, spec):
    if (run.get("status") != "RESEARCH_ONLY" or
        digest({k:v for k,v in run.items() if k != "result_hash"}) != run.get("result_hash")):
        raise ValueError("LEDGER_RUN_INTEGRITY")
    replay = run["replay"]
    if digest({k:v for k,v in replay.items() if k != "sha256"}) != replay.get("sha256"):
        raise ValueError("LEDGER_REPLAY_INTEGRITY")
    ledger = replay["result"]
    if ledger.get("model") != "EVIDENCED_DAILY_OPEN_CAPACITY_V1":
        raise ValueError("LEDGER_MODEL_UNSUPPORTED")
    if digest(spec) != run["versions"]["signed_spec"]:
        raise ValueError("LEDGER_SPEC_BINDING")
    params = run["parameters"]
    fixed = _amount(params["commission_per_fill"])
    rates = {"BUY":_amount(params["buy_fee_bps"]), "SELL":_amount(params["sell_fee_bps"])}
    cash, position = _amount(ledger["initial_cash"]), 0
    marks = ledger["equity_curve"]
    days = [date.fromisoformat(m["trade_date"]) for m in marks]
    if not days or any(a >= b for a,b in zip(days,days[1:])):
        raise ValueError("LEDGER_DATES")
    index = {d.isoformat():i for i,d in enumerate(days)}
    sessions = {s["date"]: s for s in spec["sessions"]}
    if set(sessions) != set(index) or len(sessions) != len(spec["sessions"]):
        raise ValueError("LEDGER_SESSION_BINDING")
    fills, payments = {}, {}
    for fill in ledger["fills"]:
        d = fill["fill_date"]
        if d not in index or d in fills:
            raise ValueError("LEDGER_FILL_DATE")
        fills[d] = fill
    for payment in ledger.get("distributions", []):
        d = payment["paid_on"]
        if d not in index:
            raise ValueError("LEDGER_PAYMENT_DATE")
        payments[d] = payments.get(d, Decimal(0)) + _amount(payment["amount"])
    issues = []
    def check(ok, code, day):
        if not ok:
            issues.append(dict(code=code, date=day))
    entitlement, receivables = {}, {}
    expected_payments = []
    actions = spec["actions"]
    for mark in marks:
        d = mark["trade_date"]
        for action in actions:
            aid = action["id"]
            if action["ex_date"] == d:
                amount = (_amount(action["net_cash_per_share"]) * entitlement[aid]).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP)
                receivables[aid] = amount
            if action["pay_date"] <= d and aid in receivables:
                amount = receivables.pop(aid)
                expected_payments.append(dict(action_id=aid, paid_on=d, amount=amount))
        cash += payments.get(d, Decimal(0))
        fill = fills.get(d)
        if fill:
            side, qty = fill["side"], fill["quantity"]
            if side not in rates or type(qty) is not int or qty <= 0:
                raise ValueError("LEDGER_FILL")
            price, fee = _amount(fill["price"]), _amount(fill["commission"])
            signal_day = fill["signal_date"]
            check(signal_day in index and index[signal_day]+1 == index[d], "NEXT_SESSION", d)
            signal_at, fill_at = utc(fill["signal_available_at"]), utc(fill["fill_at"])
            local = ZoneInfo("Asia/Shanghai")
            check(signal_at < fill_at and
                  datetime.fromisoformat(signal_at).astimezone(local).date().isoformat() == signal_day and
                  datetime.fromisoformat(fill_at).astimezone(local).date().isoformat() == d and
                  signal_day in sessions and signal_at == utc(sessions[signal_day]["decision_at"]) and
                  fill_at == utc(sessions[d]["open_at"]), "SIGNAL_TIME", d)
            session = sessions[d]
            tick = _amount(session["tick_size"])
            if not tick:
                raise ValueError("LEDGER_TICK")
            direction = Decimal(1) if side == "BUY" else Decimal(-1)
            rounding = ROUND_CEILING if side == "BUY" else ROUND_FLOOR
            expected_price = ((_amount(session["open_price"]) *
                (1 + direction * _amount(params["slippage_bps"]) / 10000) / tick)
                .to_integral_value(rounding=rounding) * tick)
            check(price == expected_price, "FILL_PRICE", d)
            if session["limit_mode"] == "LIMITED":
                check(_amount(session["limit_down"]) <= price <= _amount(session["limit_up"]),
                      "PRICE_LIMIT", d)
            elif session["limit_mode"] != "NO_LIMIT":
                check(False, "PRICE_LIMIT", d)
            check(session["status"] == "TRADING" and qty <= session["open_available_quantity"] and
                  session["open_buy_allowed" if side == "BUY" else "open_sell_allowed"] is True,
                  "OPEN_CAPACITY_OR_RULE", d)
            check(fee == fixed + price*qty*rates[side]/10000, "FEE", d)
            if side == "BUY":
                check(position == 0 and cash >= price*qty+fee, "BUY_BALANCE", d)
                cash -= price*qty+fee
                position += qty
            else:
                check(position == qty, "SELL_POSITION", d)
                cash += price*qty-fee
                position -= qty
            check(_amount(fill["cash_after"]) == cash and fill["position_after"] == position,
                  "FILL_BALANCE", d)
        check(_amount(mark["cash"]) == cash and mark["position"] == position, "MARK_BALANCE", d)
        for action in actions:
            if action["record_date"] == d:
                entitlement[action["id"]] = position
        receivable = _amount(mark["dividend_receivable"])
        check(receivable == sum(receivables.values(), Decimal(0)), "DIVIDEND_RECEIVABLE", d)
        close = None if mark["close"] is None else _amount(mark["close"])
        equity = None if position and close is None else cash+receivable+(close or 0)*position
        actual = None if mark["equity"] is None else _amount(mark["equity"])
        check(equity == actual, "MARK_EQUITY", d)
    actual_payments = [dict(action_id=p["action_id"], paid_on=p["paid_on"],
                            amount=_amount(p["amount"])) for p in ledger.get("distributions", [])]
    check(actual_payments == expected_payments, "DIVIDEND_PAYMENTS", None)
    check(_amount(ledger["cash"]) == cash and ledger["position"] == position, "FINAL_BALANCE", None)
    body = dict(version="guarded-ledger-audit-v1", result_hash=run["result_hash"],
        status="FAIL" if issues else "PASS", issues=issues, sessions=len(days),
        limitations=["Checks ledger arithmetic against the bound specification",
                     "Does not authenticate source evidence or independently regenerate strategy signals"])
    return body | {"audit_hash":digest(body)}
