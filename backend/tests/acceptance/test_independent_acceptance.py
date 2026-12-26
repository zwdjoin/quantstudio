"""Synthetic-only adversarial checks for the independent acceptance tool."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts/acceptance/verify.py"
spec = importlib.util.spec_from_file_location("independent_acceptance", SCRIPT)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


def data_fixture():
    raw = {"trade_date":"2024-01-02", "open":1000, "high":1100, "low":900,
           "close":1050, "volume":12, "turnover":12600}
    standard = {"trade_date":"2024-01-02", "instrument_id":"SYNTHETIC_1",
                "open":"10", "high":"11", "low":"9", "close":"10.5",
                "volume":"1200", "turnover":"12600"}
    return {"classification":"SYNTHETIC", "evidence_reference":"synthetic-fixture",
            "instrument_id":"SYNTHETIC_1",
            "mapping":{"price_unit":"CNY", "volume_unit":"SHARES", "turnover_unit":"CNY",
                       "price_basis":"RAW", "price_scale":"0.01", "volume_scale":"100",
                       "turnover_scale":"1"},
            "raw":[raw], "standard":[standard], "independent_reference":[copy.deepcopy(standard)],
            "calendar":[{"date":"2024-01-02","state":"TRADING_DAY"}],
            "listing":{"listed_from":"2020-01-01"}, "status_by_date":{}}


def backtest_fixture():
    bars = []
    for d, price in zip(("2024-01-02","2024-01-03","2024-01-04","2024-01-05","2024-01-08"),
                        ("9","10","11","10","10")):
        bars.append({"instrument_id":"SYNTHETIC_1", "period":"1d", "trade_date":d,
                     "available_at":d+"T08:00:00Z", "status":"TRADING", "open":price,"close":price})
    return {"classification":"SYNTHETIC", "evidence_reference":"synthetic-fixture",
            "instrument_id":"SYNTHETIC_1", "formula":"MA(C,2)", "initial_cash":"1000",
            "quantity":10, "commission_per_fill":"1", "version":"a"*32,
            "as_of":"2024-02-01T00:00:00Z", "bars":bars}


def production_result(p, historical=False):
    # Production is the system under test, never the source of reference values.
    from pfrt.backtest import simulate_single_asset, _simulate_single_asset
    keys = ("instrument_id","bars","formula","initial_cash","quantity",
            "commission_per_fill","version","as_of")
    args = {k:p[k] for k in keys}
    if historical:
        from decimal import Decimal
        args.update(_historical=True, slippage_bps=p["slippage_bps"],
                    buy_fee_bps=p["buy_fee_bps"], sell_fee_bps=p["sell_fee_bps"])
        result = _simulate_single_asset(**args)
        # Exercise the same published report shape as historical_backtest.
        peak, drawdown = Decimal(result["initial_cash"]), Decimal(0)
        for mark in result["equity_curve"]:
            if mark["equity"] is not None:
                equity = Decimal(mark["equity"])
                peak = max(peak, equity)
                drawdown = max(drawdown, (peak-equity)/peak)
        result["metrics"] = {
            "return_fraction":None if result["equity"] is None else str(Decimal(result["equity"])/Decimal(result["initial_cash"])-1),
            "max_drawdown_fraction":str(drawdown),
            "drawdown_complete":all(m["equity"] is not None for m in result["equity_curve"]),
            "total_fees":str(sum((Decimal(f["commission"]) for f in result["fills"]), Decimal(0))),
        }
        return result
    return simulate_single_asset(**args)


class DataAcceptance(unittest.TestCase):
    def test_explicit_mapping_and_reference(self):
        self.assertEqual(verify.check_data(data_fixture())["status"], "PASS")

    def test_mapping_reference_and_identity_corruption(self):
        for mutate in (
            lambda p: p["raw"][0].update(close=1051),
            lambda p: p["independent_reference"][0].update(volume="1201"),
            lambda p: p["standard"][0].update(instrument_id="OTHER"),
            lambda p: p["standard"][0].update(high="8"),
            lambda p: p["raw"].append(copy.deepcopy(p["raw"][0])),
            lambda p: p["standard"][0].pop("turnover"),
        ):
            p = data_fixture()
            mutate(p)
            self.assertEqual(verify.check_data(p)["status"], "FAIL")

    def test_unknown_units_and_missing_authority(self):
        p = data_fixture()
        p["mapping"]["volume_unit"] = "UNKNOWN"
        self.assertEqual(verify.check_data(p)["status"], "BLOCKED")
        p = data_fixture()
        p.update(classification="LOCAL_AUTHORIZED")
        self.assertEqual(verify.check_data(p)["status"], "BLOCKED")

    def test_missing_is_not_suspension(self):
        p = data_fixture()
        row = copy.deepcopy(p["standard"][0])
        row["trade_date"] = "2024-01-04"
        p["standard"].append(row)
        row = copy.deepcopy(p["raw"][0])
        row["trade_date"] = "2024-01-04"
        p["raw"].append(row)
        p["independent_reference"].append(copy.deepcopy(p["standard"][-1]))
        p["calendar"] += [{"date":"2024-01-03","state":"TRADING_DAY"},
                          {"date":"2024-01-04","state":"TRADING_DAY"}]
        self.assertEqual(verify.check_data(p)["status"], "BLOCKED")
        p["status_by_date"]["2024-01-03"] = "ACTIVE"
        self.assertEqual(verify.check_data(p)["status"], "FAIL")
        p["status_by_date"]["2024-01-03"] = "SUSPENDED"
        self.assertEqual(verify.check_data(p)["status"], "PASS")
        del p["calendar"][1]
        self.assertEqual(verify.check_data(p)["status"], "BLOCKED")


class BacktestAcceptance(unittest.TestCase):
    def test_hand_checked_ledger_and_production(self):
        p = backtest_fixture()
        reference = verify.reference_backtest(p)
        self.assertEqual([f["price"] for f in reference["fills"]], ["11","10"])
        self.assertEqual([f["cash_after"] for f in reference["fills"]], ["889","988"])
        self.assertEqual(reference["equity"], "988")
        p["result"] = production_result(p)
        self.assertEqual(verify.compare_backtest(p)["status"], "PASS")

    def test_repeating_decimal_metrics(self):
        p = backtest_fixture()
        p.update(initial_cash="1001", model="EVIDENCED_DAILY_NEXT_OPEN_RESEARCH_V1",
                 version="a"*64, slippage_bps="10", buy_fee_bps="5", sell_fee_bps="10")
        for b in p["bars"]:
            b.update(tick_size="0.01", limit_up="20", limit_down="1",
                     open_buy_allowed=True, open_sell_allowed=True)
        p["result"] = production_result(p, historical=True)
        self.assertEqual(verify.compare_backtest(p)["status"], "PASS")

    def test_tampered_result_and_future_visibility(self):
        p = backtest_fixture()
        p["result"] = production_result(p)
        for section, field, value in (("fills","price","10"), ("orders","signal_date","2024-01-02"),
                                      ("equity_curve","equity","100000")):
            q = copy.deepcopy(p)
            q["result"][section][0][field] = value
            self.assertEqual(verify.compare_backtest(q)["status"], "FAIL")
        p["bars"][0]["available_at"] = "2025-01-01T00:00:00Z"
        self.assertEqual(verify.compare_backtest(p)["status"], "BLOCKED")

    def test_historical_tick_fees_and_rejection(self):
        p = backtest_fixture()
        p.update(model="EVIDENCED_DAILY_NEXT_OPEN_RESEARCH_V1", version="a"*64,
                 slippage_bps="10", buy_fee_bps="5", sell_fee_bps="10")
        for b in p["bars"]:
            b.update(tick_size="0.01", limit_up="20", limit_down="1",
                     open_buy_allowed=True, open_sell_allowed=True)
        p["bars"][2]["open_buy_allowed"] = False
        p["result"] = production_result(p, historical=True)
        self.assertEqual(p["result"]["orders"][0]["reason"], "OPEN_RULE_OR_LIMIT")
        self.assertEqual(verify.compare_backtest(p)["status"], "PASS")
        p["bars"][2]["open_buy_allowed"] = True
        p["result"] = production_result(p, historical=True)
        self.assertEqual(verify.compare_backtest(p)["status"], "PASS")
        p["result"]["fills"][0]["commission"] = "0"
        self.assertEqual(verify.compare_backtest(p)["status"], "FAIL")
        p["result"] = production_result(p, historical=True)
        p["result"]["metrics"]["total_fees"] = "0"
        self.assertEqual(verify.compare_backtest(p)["status"], "FAIL")

    def test_private_exclusive_cli_output(self):
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d)/"input.json", Path(d)/"result.json"
            src.write_text(json.dumps(data_fixture()))
            cmd = [sys.executable,str(SCRIPT),"data","--input",str(src),"--output",str(dst)]
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            cmd.append("--authorized-local")
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual(dst.stat().st_mode & 0o777, 0o600)
            before = dst.read_bytes()
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual(dst.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
