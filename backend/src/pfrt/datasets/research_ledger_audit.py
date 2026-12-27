"""Independent accounting checks for a saved, guarded research result.

This does not regenerate signals or authenticate market inputs. It checks the
ledger arithmetic independently of the execution engine.
"""
from datetime import date
from decimal import Context, Decimal, InvalidOperation, localcontext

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


def audit_ledger(run):
    with localcontext(Context(prec=28)):
        return _audit(run)


def _audit(run):
    if (run.get("status") != "RESEARCH_ONLY" or
        digest({k:v for k,v in run.items() if k != "result_hash"}) != run.get("result_hash")):
        raise ValueError("LEDGER_RUN_INTEGRITY")
    replay = run["replay"]
    if digest({k:v for k,v in replay.items() if k != "sha256"}) != replay.get("sha256"):
        raise ValueError("LEDGER_REPLAY_INTEGRITY")
    ledger = replay["result"]
    if ledger.get("model") != "EVIDENCED_DAILY_OPEN_CAPACITY_V1":
        raise ValueError("LEDGER_MODEL_UNSUPPORTED")
    params = run["parameters"]
    fixed = _amount(params["commission_per_fill"])
    rates = {"BUY":_amount(params["buy_fee_bps"]), "SELL":_amount(params["sell_fee_bps"])}
    cash, position = _amount(ledger["initial_cash"]), 0
    marks = ledger["equity_curve"]
    days = [date.fromisoformat(m["trade_date"]) for m in marks]
    if not days or any(a >= b for a,b in zip(days,days[1:])):
        raise ValueError("LEDGER_DATES")
    index = {d.isoformat():i for i,d in enumerate(days)}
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
    for mark in marks:
        d = mark["trade_date"]
        cash += payments.get(d, Decimal(0))
        fill = fills.get(d)
        if fill:
            side, qty = fill["side"], fill["quantity"]
            if side not in rates or type(qty) is not int or qty <= 0:
                raise ValueError("LEDGER_FILL")
            price, fee = _amount(fill["price"]), _amount(fill["commission"])
            signal_day = fill["signal_date"]
            check(signal_day in index and index[signal_day]+1 == index[d], "NEXT_SESSION", d)
            check(utc(fill["signal_available_at"]) < utc(fill["fill_at"]), "SIGNAL_TIME", d)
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
        receivable = _amount(mark["dividend_receivable"])
        close = None if mark["close"] is None else _amount(mark["close"])
        equity = None if position and close is None else cash+receivable+(close or 0)*position
        actual = None if mark["equity"] is None else _amount(mark["equity"])
        check(equity == actual, "MARK_EQUITY", d)
    check(_amount(ledger["cash"]) == cash and ledger["position"] == position, "FINAL_BALANCE", None)
    body = dict(version="guarded-ledger-audit-v1", result_hash=run["result_hash"],
        status="FAIL" if issues else "PASS", issues=issues, sessions=len(days),
        limitations=["Checks accounting and signal timing only",
                     "Does not verify source evidence, signal formulas, dividend entitlement or opening capacity"])
    return body | {"audit_hash":digest(body)}
