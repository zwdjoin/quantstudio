"""Versioned, read-only analysis of a saved research run's ledger.

No missing mark is filled. A reference run must share the data version, price
basis and exact session dates. It is a user-selected comparison, not an index
return unless the supplied run itself represents one.
"""
from datetime import date
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext

from .trust_registry import digest

VERSION = "daily-ledger-analysis-v1"


def _number(value):
    try:
        n = Decimal(str(value))
    except Exception:
        raise ValueError("ANALYSIS_NUMBER") from None
    if not n.is_finite() or n < 0:
        raise ValueError("ANALYSIS_NUMBER")
    return n


def analyze(run, reference=None):
    # Caller/thread Decimal settings must not change the report or its hash.
    with localcontext(Context(prec=32, rounding=ROUND_HALF_EVEN)):
        return _analyze(run, reference)


def _analyze(run, reference=None):
    if run.get("status") != "RESEARCH_ONLY":
        raise ValueError("ANALYSIS_RUN")
    ledger = run["replay"]["result"]
    initial = _number(ledger["initial_cash"])
    if initial <= 0:
        raise ValueError("ANALYSIS_INITIAL")
    marks = ledger["equity_curve"]
    days = [date.fromisoformat(m["trade_date"]) for m in marks]
    if not days or any(a >= b for a,b in zip(days, days[1:])):
        raise ValueError("ANALYSIS_DATES")
    equity = [None if m["equity"] is None else _number(m["equity"]) for m in marks]
    complete = all(v is not None and v > 0 for v in equity)
    returns = []
    drawdown_curve = []
    peak, drawdown = initial, Decimal(0)
    previous = initial
    if complete:
        for value in equity:
            returns.append(value / previous - 1)
            peak = max(peak, value)
            current_drawdown = (peak-value)/peak
            drawdown = max(drawdown, current_drawdown)
            drawdown_curve.append(dict(trade_date=days[len(drawdown_curve)].isoformat(),
                                       fraction=str(current_drawdown)))
            previous = value
    with localcontext() as ctx:
        ctx.prec = 32
        total = None if equity[-1] is None else equity[-1]/initial-1
        annual = None
        elapsed = (days[-1]-days[0]).days
        if complete and elapsed > 0:
            annual = (equity[-1]/initial) ** (Decimal("365.2425")/elapsed) - 1
        sharpe = None
        if len(returns) >= 2:
            mean = sum(returns, Decimal(0))/len(returns)
            variance = sum(((r-mean)**2 for r in returns), Decimal(0))/(len(returns)-1)
            if variance:
                sharpe = mean/variance.sqrt()*Decimal(252).sqrt()
        # The execution engine permits a single long position with fixed size.
        entry = None
        profits = []
        gross = Decimal(0)
        for fill in ledger["fills"]:
            price, fee = _number(fill["price"]), _number(fill["commission"])
            qty = fill["quantity"]
            if type(qty) is not int or qty <= 0:
                raise ValueError("ANALYSIS_FILL")
            gross += price*qty
            if fill["side"] == "BUY" and entry is None:
                entry = (price*qty+fee, qty)
            elif fill["side"] == "SELL" and entry and entry[1] == qty:
                profits.append(price*qty-fee-entry[0])
                entry = None
            else:
                raise ValueError("ANALYSIS_POSITION")
        wins = [p for p in profits if p > 0]
        losses = [-p for p in profits if p < 0]
        payoff = (sum(wins, Decimal(0))/len(wins))/(sum(losses, Decimal(0))/len(losses)) if wins and losses else None
        fmt = lambda n: None if n is None else str(n)
        metrics = dict(return_fraction=fmt(total), annualized_return=fmt(annual),
            max_drawdown_fraction=fmt(drawdown if complete else None),
            sharpe_annualized=fmt(sharpe), win_rate=fmt(Decimal(len(wins))/len(profits) if profits else None),
            payoff_ratio=fmt(payoff), gross_turnover_on_initial=fmt(gross/initial),
            closed_trades=len(profits), open_position=entry is not None, complete_marks=complete)
        comparison = None
        if reference is not None:
            if (reference.get("status") != "RESEARCH_ONLY" or
                reference["versions"]["data"] != run["versions"]["data"] or
                reference["price_basis"] != run["price_basis"]):
                raise ValueError("ANALYSIS_REFERENCE_SCOPE")
            other = reference["replay"]["result"]
            om = other["equity_curve"]
            if [date.fromisoformat(m["trade_date"]) for m in om] != days:
                raise ValueError("ANALYSIS_REFERENCE_DATES")
            oi = _number(other["initial_cash"])
            if oi <= 0:
                raise ValueError("ANALYSIS_INITIAL")
            oe = None if om[-1]["equity"] is None else _number(om[-1]["equity"])
            ref_return = None if oe is None else oe/oi-1
            comparison = dict(reference_hash=reference["result_hash"], reference_return=fmt(ref_return),
                excess_return=fmt(total-ref_return if total is not None and ref_return is not None else None))
    body = dict(version=VERSION, result_hash=run["result_hash"], metrics=metrics, comparison=comparison,
        drawdown_curve=drawdown_curve,
        conventions=dict(annualization="calendar days / 365.2425", sharpe="daily sample deviation, zero risk-free, 252 sessions",
            turnover="gross filled notional / initial cash", wins="closed fill pairs net of fees, excluding dividends and open positions",
            missing="path metrics unavailable when any mark is missing or nonpositive"))
    return body | {"analysis_hash":digest(body)}
