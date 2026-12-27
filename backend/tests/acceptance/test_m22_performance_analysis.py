from copy import deepcopy
from decimal import Decimal, localcontext, ROUND_DOWN
import pytest

from pfrt.datasets.performance_analysis import analyze


def run():
    marks = [dict(trade_date=f"2024-01-0{i+1}",equity=str(v)) for i,v in enumerate([100,110,99,120])]
    fills = [dict(side="BUY",price="10",quantity=1,commission="1"),
             dict(side="SELL",price="15",quantity=1,commission="1"),
             dict(side="BUY",price="10",quantity=1,commission="1"),
             dict(side="SELL",price="8",quantity=1,commission="1")]
    return dict(status="RESEARCH_ONLY",result_hash="a"*64,price_basis="RAW",versions={"data":"b"*64},
        replay=dict(result=dict(initial_cash="100",equity_curve=marks,fills=fills)))


def test_closed_trade_metrics_and_reference():
    r=run();ref=deepcopy(r);ref["result_hash"]="c"*64
    ref["replay"]["result"]["equity_curve"][-1]["equity"]="110"
    result=analyze(r,ref);m=result["metrics"]
    assert Decimal(m["return_fraction"])==Decimal(".2")
    assert Decimal(m["max_drawdown_fraction"])==Decimal(".1")
    assert Decimal(m["win_rate"])==Decimal(".5")
    assert Decimal(m["payoff_ratio"])==Decimal(".75")
    assert Decimal(m["gross_turnover_on_initial"])==Decimal(".43")
    assert Decimal(result["comparison"]["excess_return"])==Decimal(".1")
    assert analyze(r,ref)["analysis_hash"]==result["analysis_hash"]


def test_missing_marks_and_reference_mismatch():
    r=run();r["replay"]["result"]["equity_curve"][1]["equity"]=None
    m=analyze(r)["metrics"]
    assert not m["complete_marks"] and m["max_drawdown_fraction"] is None and m["sharpe_annualized"] is None
    other=run();other["versions"]["data"]="d"*64
    with pytest.raises(ValueError,match="ANALYSIS_REFERENCE_SCOPE"):analyze(r,other)
    other=run();other["replay"]["result"]["equity_curve"].pop()
    with pytest.raises(ValueError,match="ANALYSIS_REFERENCE_DATES"):analyze(r,other)


def test_decimal_context_does_not_change_analysis():
    r=run()
    expected=analyze(r)
    with localcontext() as ctx:
        ctx.prec=6
        ctx.rounding=ROUND_DOWN
        assert analyze(r)==expected
