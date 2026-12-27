from copy import deepcopy

import pytest

from pfrt.datasets.research_ledger_audit import audit_ledger
from pfrt.datasets.trust_registry import digest


def seal(body):
    body = {k:v for k,v in body.items() if k != "result_hash"}
    return body | {"result_hash":digest(body)}


def fixture():
    days = ["2025-01-02", "2025-01-03"]
    fill = dict(side="BUY", quantity=100, price="10", commission="1.20",
        signal_date=days[0], signal_available_at=days[0]+"T16:00:00+08:00",
        fill_at=days[1]+"T09:30:00+08:00", fill_date=days[1],
        cash_after="8998.80", position_after=100)
    marks = [dict(trade_date=days[0],cash="10000",position=0,close="10",equity="10000",dividend_receivable="0"),
             dict(trade_date=days[1],cash="8998.80",position=100,close="11",equity="10098.80",dividend_receivable="0")]
    ledger = dict(model="EVIDENCED_DAILY_OPEN_CAPACITY_V1",initial_cash="10000",
        fills=[fill],equity_curve=marks,distributions=[],cash="8998.80",position=100)
    replay = dict(result=ledger, status="RESEARCH_ONLY")
    replay["sha256"] = digest(replay)
    spec = dict(actions=[], sessions=[dict(date=d, decision_at=d+"T16:00:00+08:00",
        open_at=d+"T09:30:00+08:00", open_price="10", tick_size="0.01", status="TRADING",
        limit_mode="NO_LIMIT", open_available_quantity=100, open_buy_allowed=True, open_sell_allowed=True) for d in days])
    run = seal(dict(status="RESEARCH_ONLY",replay=replay, versions=dict(signed_spec=digest(spec)),
        parameters=dict(commission_per_fill="1",buy_fee_bps="2",sell_fee_bps="5",slippage_bps="0")))
    return run, spec


def test_accounting_and_timing_audit():
    run, spec = fixture()
    assert audit_ledger(run, spec)["status"] == "PASS"
    altered = deepcopy(run)
    altered["replay"]["result"]["fills"][0]["commission"] = "2"
    with pytest.raises(ValueError, match="REPLAY_INTEGRITY"):
        audit_ledger(seal(altered), spec)
    replay = altered["replay"]
    replay["sha256"] = digest({k:v for k,v in replay.items() if k != "sha256"})
    report = audit_ledger(seal(altered), spec)
    assert report["status"] == "FAIL"
    assert report["issues"][0]["code"] == "FEE"


def test_future_signal_and_missing_mark_are_detected():
    run, spec = fixture()
    replay = run["replay"]
    replay["result"]["fills"][0]["signal_available_at"] = "2025-01-04T16:00:00+08:00"
    replay["result"]["equity_curve"][1]["equity"] = None
    replay["sha256"] = digest({k:v for k,v in replay.items() if k != "sha256"})
    report = audit_ledger(seal(run), spec)
    assert {i["code"] for i in report["issues"]} == {"SIGNAL_TIME", "MARK_EQUITY"}


def test_receivable_and_wrong_session_time_cannot_pass():
    run, spec = fixture()
    replay = run["replay"]
    replay["result"]["fills"][0]["fill_at"] = "2026-01-03T09:30:00+08:00"
    replay["result"]["equity_curve"][1]["dividend_receivable"] = "500"
    replay["result"]["equity_curve"][1]["equity"] = "10598.80"
    replay["sha256"] = digest({k:v for k,v in replay.items() if k != "sha256"})
    report = audit_ledger(seal(run), spec)
    assert {i["code"] for i in report["issues"]} == {"SIGNAL_TIME", "DIVIDEND_RECEIVABLE"}
    with pytest.raises(ValueError, match="SPEC_BINDING"):
        audit_ledger(seal(run), spec | {"actions":[{}]})
