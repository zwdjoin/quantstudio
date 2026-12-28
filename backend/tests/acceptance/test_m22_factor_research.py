"""Synthetic-only tests for causal experimental factor research."""
import copy
import json
import subprocess
import sys

import pytest

from pfrt.datasets.factor_research import (
    FactorCatalog, StrategyCatalog, analyze_factor, compare_factors, define_factor,
    define_strategy, dispatch, evaluate_outcomes,
)


def rows():
    return [dict(symbol=s, trade_date=f"2024-01-0{d}", available_at=f"2024-01-0{d}T08:00:00Z",
                 decision_at=f"2024-01-0{d}T09:00:00Z", fields={"close": v})
            for s, values in (("a", (1, 2, 3)), ("b", (2, 4, 6)))
            for d, v in enumerate(values, 2)]


def report(expression="MA(close,2)", data=None):
    return analyze_factor(define_factor("test", expression), rows() if data is None else data,
                          data_version="a"*64, as_of="2024-01-10T00:00:00Z",
                          source_scope="SYNTHETIC")


def test_causal_warmup_and_stable_version():
    a = report()
    assert a["status"] == "EXPERIMENTAL" and not a["research_eligible"]
    assert a["missing"] == 2 and a["present"] == 4 and a["coverage"] == 4/6
    assert a["rows"][0]["value"] is None and a["rows"][1]["value"] == 1.5
    assert a["distribution"]["median"] == 2.75
    assert a == report(data=list(reversed(rows())))
    b = report("MA(close,3)")
    assert a["definition"]["version"] != b["definition"]["version"]
    assert compare_factors(a, b)["pairs"] == 2
    assert compare_factors(a, b)["pearson"] == pytest.approx(1)


def test_no_future_or_duplicate_or_unknown_fields():
    with pytest.raises(ValueError):
        define_factor("leak", "REFX(close,1)")
    with pytest.raises(ValueError):
        define_factor("bad", "__import__(close)")
    data = rows()
    data[0]["available_at"] = "2024-01-03T08:00:00Z"
    with pytest.raises(ValueError, match="FACTOR_FUTURE_INPUT"):
        report(data=data)
    with pytest.raises(ValueError, match="FACTOR_DUPLICATE"):
        report(data=rows()+rows()[:1])
    data = rows()
    data[0]["fields"]["close"] = float("nan")
    with pytest.raises(ValueError):
        report(data=data)
    data = rows()
    data[0]["decision_at"] = "2024-01-04T09:00:00Z"
    data[1]["available_at"] = "2024-01-02T08:00:00Z"
    with pytest.raises(ValueError, match="FACTOR_DECISION_ORDER"):
        report(data=data)


def test_missing_values_and_undefined_correlation():
    data = rows()
    data[1]["fields"]["close"] = None
    a = report("close", data)
    assert a["missing"] == 1
    flat = rows()
    for row in flat:
        row["fields"]["close"] = 1
    b = report("close", flat)
    assert compare_factors(a, b)["pearson"] is None
    bad = copy.deepcopy(a)
    bad["rows"][0]["value"] = 999
    with pytest.raises(ValueError, match="FACTOR_REPORT_INTEGRITY"):
        compare_factors(a, bad)


def test_forward_labels_mature_separately():
    a = report("close")
    labels = [dict(symbol=s, trade_date="2024-01-02", end_date="2024-01-03",
                   available_at="2024-01-03T09:00:00Z", horizon=1, **{"return": v})
              for s, v in (("a", .01), ("b", .02))]
    result = evaluate_outcomes(a, labels, horizon=1)
    assert result["daily"][0]["pairs"] == 2
    assert result["mean_ic"] == pytest.approx(1)
    labels[1]["available_at"] = "2024-01-11T09:00:00Z"
    assert evaluate_outcomes(a, labels, horizon=1)["mean_ic"] is None
    with pytest.raises(ValueError, match="FACTOR_OUTCOME_HORIZON"):
        evaluate_outcomes(a, labels, horizon=2)
    assert a == report("close")


def test_strategy_versions_and_compare_and_swap(tmp_path):
    factor = define_factor("volume", "MA(volume,5)")
    first = define_strategy("trend", "MA(C,N)", factors=[factor], parameters={"N":5},
                            markets=["XSHG"], security_types=["EQUITY"])
    assert {"volume", "ohlc", "suspensions"} <= set(first["dependencies"]["required"])
    assert first["resolved_formula"] == "MA(C, 5)"
    assert first["markets"] == ["XSHG"] and first["security_types"] == ["EQUITY"]
    assert not first["execution_authorized"]
    second = define_strategy("trend", "MA(C,N)", factors=[factor], status="EXPERIMENTAL",
                             parameters={"N":10}, markets=["XSHG"], security_types=["EQUITY"])
    assert second["version"] != first["version"]
    catalog = StrategyCatalog(tmp_path/"prefs.sqlite")
    catalog.save(first)
    with pytest.raises(ValueError, match="STRATEGY_HEAD_CONFLICT"):
        catalog.save(second)
    catalog.save(second, expected_version=first["version"])
    assert catalog.list() == [second] and catalog.get(first["version"]) == first
    forged = copy.deepcopy(second)
    forged["execution_authorized"] = True
    with pytest.raises(ValueError, match="STRATEGY_VERSION"):
        catalog.save(forged, expected_version=second["version"])
    with pytest.raises(ValueError, match="STRATEGY_PARAMETERS"):
        define_strategy("trend", "MA(C,N)", parameters={"OTHER":5})
    with pytest.raises(ValueError, match="STRATEGY_SCOPE"):
        define_strategy("trend", "MA(C,5)", markets=["UNKNOWN"])


def test_json_dispatch_and_cli():
    request = dict(operation="define", arguments=dict(name="mean", expression="MA(close,2)"))
    expected = dispatch(request)
    run = subprocess.run([sys.executable, "-m", "pfrt.datasets.factor_research"],
                         input=json.dumps(request), capture_output=True, text=True, check=True)
    assert json.loads(run.stdout) == expected
    with pytest.raises(ValueError):
        dispatch(dict(operation="execute", arguments={}))


def test_factor_catalog_is_append_only_versioned_and_validated(tmp_path):
    first = define_factor("momentum", "close / MA(close,3)")
    second = define_factor("momentum", "close / MA(close,5)")
    catalog = FactorCatalog(tmp_path/"prefs.sqlite")
    assert catalog.save(first) == first
    with pytest.raises(ValueError, match="FACTOR_HEAD_CONFLICT"):
        catalog.save(second)
    assert catalog.save(second, expected_version=first["version"]) == second
    assert catalog.list() == [second]
    assert catalog.get(first["version"]) == first
    forged = copy.deepcopy(second)
    forged["fields"] = ["volume"]
    with pytest.raises(ValueError, match="FACTOR_VERSION"):
        catalog.save(forged, expected_version=second["version"])
    with pytest.raises(ValueError, match="FACTOR_FIELDS"):
        define_factor("bad", "close + secret")
