from copy import deepcopy

from pfrt.datasets.backtest_ledger_audit import audit_backtest_run


def sample_run():
    definition = {"initial_cash": "1000", "quantity": 2, "commission_per_fill": "1"}
    result = {
        "model": "SYNTHETIC_DAILY_NEXT_OPEN_FIXED_QUANTITY_FIXED_FEE_V1",
        "initial_cash": "1000", "quantity": 2, "commission_per_fill": "1",
        "cash": "1000", "position": 0, "equity": "1000",
        "equity_curve": [
            {"trade_date": "2024-01-02", "cash": "1000", "position": 0, "close": "10", "equity": "1000"},
            {"trade_date": "2024-01-03", "cash": "979", "position": 2, "close": "12", "equity": "1003"},
            {"trade_date": "2024-01-04", "cash": "1000", "position": 0, "close": "11", "equity": "1000"},
        ],
        "fills": [
            {"fill_date": "2024-01-03", "side": "BUY", "price": "10", "quantity": 2, "commission": "1", "cash_after": "979", "position_after": 2},
            {"fill_date": "2024-01-04", "side": "SELL", "price": "11", "quantity": 2, "commission": "1", "cash_after": "1000", "position_after": 0},
        ],
    }
    return {"id": "run-1", "definition": definition, "result": result}


def test_independent_synthetic_ledger_audit_passes():
    report = audit_backtest_run(sample_run())
    assert report["status"] == "PASS"
    assert report["sessions"] == 3
    assert report["fills"] == 2
    assert report["issues"] == []


def test_independent_synthetic_ledger_audit_reports_arithmetic_defect():
    run = sample_run()
    run["result"]["equity_curve"][1]["cash"] = "978"
    report = audit_backtest_run(run)
    assert report["status"] == "FAIL"
    assert {"code": "MARK_CASH", "date": "2024-01-03"} in report["issues"]


def test_independent_ledger_audit_fails_closed_for_unsupported_models():
    run = deepcopy(sample_run())
    run["result"]["model"] = "EVIDENCED_DAILY_OPEN_CAPACITY_V1"
    report = audit_backtest_run(run)
    assert report["status"] == "UNSUPPORTED"
    assert report["reason"] == "LEDGER_MODEL_UNSUPPORTED"
