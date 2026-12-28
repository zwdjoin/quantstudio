"""Experimental, causal factor diagnostics on explicitly versioned observations.

These calculations never grant research, Standard, PIT or trading permission.
The caller supplies provenance and timestamps; this module does not attest them.
"""
import ast
from collections import defaultdict
from datetime import datetime
import math
import re
import statistics
from zoneinfo import ZoneInfo

from pfrt import indicators
from .model import day, utc
from .trust_registry import digest

FIELDS = frozenset({"open", "high", "low", "close", "volume", "turnover"})
VERSION = "factor-research-v1"
LIMIT = 100_000


def define_factor(name, expression):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_\-\u4e00-\u9fff]{1,80}", name):
        raise ValueError("FACTOR_NAME")
    if not isinstance(expression, str) or len(expression) > 4096:
        raise ValueError("FACTOR_EXPRESSION")
    try:
        tree = ast.parse(expression, mode="eval")
    except (SyntaxError, RecursionError):
        raise ValueError("FACTOR_EXPRESSION") from None
    calls = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
    fields = sorted({node.id for node in ast.walk(tree)
                     if isinstance(node, ast.Name) and id(node) not in calls})
    if not fields or not set(fields) <= FIELDS:
        raise ValueError("FACTOR_FIELDS")
    # Use the existing causal formula engine for syntax and future-function checks.
    indicators.evaluate(expression, {field: [] for field in fields})
    definition = dict(name=name, expression=expression, fields=fields,
                      engine=indicators.VERSION, research_version=VERSION)
    return definition | {"version": digest(definition)}


def _definition(value):
    if not isinstance(value, dict) or set(value) != {
            "name", "expression", "fields", "engine", "research_version", "version"}:
        raise ValueError("FACTOR_DEFINITION")
    expected = define_factor(value["name"], value["expression"])
    if value != expected:
        raise ValueError("FACTOR_VERSION")
    return expected


def _version(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise ValueError("FACTOR_DATA_VERSION")
    return value


def _symbol(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value):
        raise ValueError("FACTOR_SYMBOL")
    return value


def _distribution(values):
    values = sorted(values)
    if not values:
        return None

    def percentile(p):
        pos = (len(values)-1)*p
        lo, hi = math.floor(pos), math.ceil(pos)
        return values[lo] + (values[hi]-values[lo])*(pos-lo)

    return dict(min=values[0], max=values[-1], mean=statistics.fmean(values),
                stddev=statistics.pstdev(values), p25=percentile(.25),
                median=percentile(.5), p75=percentile(.75))


def _pearson(pairs):
    if len(pairs) < 2:
        return None
    x, y = zip(*pairs)
    if min(x) == max(x) or min(y) == max(y):
        return None
    try:
        value = statistics.correlation(x, y)
    except (ArithmeticError, ValueError):
        return None
    return max(-1., min(1., value)) if math.isfinite(value) else None


def analyze_factor(definition, rows, *, data_version, as_of, source_scope):
    """Compute each instrument independently in date order.

    Each row needs its own decision_at and available_at. A late revision cannot
    be silently used for an earlier decision. Availability remains unverified.
    """
    definition = _definition(definition)
    _version(data_version)
    cutoff = utc(as_of)
    if source_scope not in ("SYNTHETIC", "LOCAL_REAL"):
        raise ValueError("FACTOR_SOURCE_SCOPE")
    if not isinstance(rows, (list, tuple)) or not 1 <= len(rows) <= LIMIT:
        raise ValueError("FACTOR_ROW_LIMIT")
    grouped = defaultdict(list)
    seen = set()
    normalized = []
    fields = definition["fields"]
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
                "symbol", "trade_date", "available_at", "decision_at", "fields"}:
            raise ValueError("FACTOR_ROW_SCHEMA")
        symbol, date = _symbol(row["symbol"]), day(row["trade_date"])
        available, decision = utc(row["available_at"]), utc(row["decision_at"])
        if available > decision or decision > cutoff or datetime.fromisoformat(
                decision).astimezone(ZoneInfo("Asia/Shanghai")).date().isoformat() < date:
            raise ValueError("FACTOR_FUTURE_INPUT")
        key = symbol, date
        if key in seen:
            raise ValueError("FACTOR_DUPLICATE")
        seen.add(key)
        supplied = row["fields"]
        if not isinstance(supplied, dict) or set(supplied) != set(fields):
            raise ValueError("FACTOR_FIELD_SCHEMA")
        for value in supplied.values():
            indicators.scalar(value)
        item = dict(symbol=symbol, trade_date=date, available_at=available,
                    decision_at=decision, fields=dict(supplied))
        grouped[symbol].append(item)
        normalized.append(item)
    output = []
    for symbol in sorted(grouped):
        history = sorted(grouped[symbol], key=lambda r: r["trade_date"])
        if any(a["decision_at"] > b["decision_at"] for a, b in zip(history, history[1:])):
            raise ValueError("FACTOR_DECISION_ORDER")
        values = indicators.evaluate(definition["expression"], {
            field: [r["fields"][field] for r in history] for field in fields})
        output.extend(dict(symbol=symbol, trade_date=row["trade_date"],
                           decision_at=row["decision_at"], value=value)
                      for row, value in zip(history, values))
    present = [r["value"] for r in output if r["value"] is not None]
    body = dict(definition=definition, data_version=data_version, as_of=cutoff,
                source_scope=source_scope, input_hash=digest(sorted(normalized,
                    key=lambda r: (r["symbol"], r["trade_date"]))),
                status="EXPERIMENTAL", research_eligible=False, pit_verified=False,
                rows=output, count=len(output), present=len(present),
                missing=len(output)-len(present), coverage=len(present)/len(output),
                distribution=_distribution(present))
    return body | {"report_hash": digest(body)}


def _report(report):
    if not isinstance(report, dict) or digest({k:v for k,v in report.items()
                                              if k != "report_hash"}) != report.get("report_hash"):
        raise ValueError("FACTOR_REPORT_INTEGRITY")
    _definition(report["definition"])
    return report


def compare_factors(left, right):
    """Pairwise complete observations only, with overlap and undefined correlation."""
    _report(left)
    _report(right)
    if any(left[k] != right[k] for k in ("data_version", "as_of", "source_scope")):
        raise ValueError("FACTOR_CONTEXT_MISMATCH")
    def values(report):
        return {(r["symbol"], r["trade_date"], r["decision_at"]): r["value"]
                for r in report["rows"] if r["value"] is not None}
    a, b = values(left), values(right)
    keys = sorted(a.keys() & b.keys())
    return dict(left=left["report_hash"], right=right["report_hash"], pairs=len(keys),
                pearson=_pearson([(a[k], b[k]) for k in keys]), status="EXPERIMENTAL")


def evaluate_outcomes(report, outcomes, *, horizon):
    """Evaluate matured labels separately from factor inputs, by cross-sectional date.

    Outcome availability is checked against the report cutoff. The caller must
    supply the horizon and actual end date; no missing return is imputed.
    """
    _report(report)
    if type(horizon) is not int or not 1 <= horizon <= 252:
        raise ValueError("FACTOR_HORIZON")
    if not isinstance(outcomes, (list, tuple)) or len(outcomes) > LIMIT:
        raise ValueError("FACTOR_OUTCOME_LIMIT")
    labels = {}
    for row in outcomes:
        if not isinstance(row, dict) or set(row) != {
                "symbol", "trade_date", "end_date", "available_at", "return", "horizon"}:
            raise ValueError("FACTOR_OUTCOME_SCHEMA")
        symbol, date, end = _symbol(row["symbol"]), day(row["trade_date"]), day(row["end_date"])
        available = utc(row["available_at"])
        if row["horizon"] != horizon or type(row["horizon"]) is not int or end <= date:
            raise ValueError("FACTOR_OUTCOME_HORIZON")
        if datetime.fromisoformat(available).astimezone(ZoneInfo("Asia/Shanghai")).date().isoformat() < end:
            raise ValueError("FACTOR_OUTCOME_TIME")
        indicators.scalar(row["return"])
        key = symbol, date
        if key in labels:
            raise ValueError("FACTOR_OUTCOME_DUPLICATE")
        labels[key] = (available, row["return"])
    by_date = defaultdict(list)
    for row in report["rows"]:
        label = labels.get((row["symbol"], row["trade_date"]))
        if row["value"] is None or label is None or label[1] is None or label[0] > report["as_of"]:
            continue
        if label[0] <= row["decision_at"]:
            raise ValueError("FACTOR_OUTCOME_NOT_FORWARD")
        by_date[row["trade_date"]].append((row["value"], label[1]))
    daily = [dict(trade_date=d, pairs=len(p), pearson_ic=_pearson(p)) for d,p in sorted(by_date.items())]
    defined = [r["pearson_ic"] for r in daily if r["pearson_ic"] is not None]
    return dict(factor_report=report["report_hash"], horizon=horizon, daily=daily,
                mean_ic=statistics.fmean(defined) if defined else None,
                status="EXPERIMENTAL", research_eligible=False)


def define_strategy(name, formula, *, factors=(), optional=(), conditional=None,
                    price_basis="RAW", pit=False, universe_kind="CUSTOM", status="DRAFT",
                    parameters=None, markets=(), security_types=()):
    """Version a research declaration; execution still requires the existing scope gate."""
    from .research_scope import dependencies
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_\-\u4e00-\u9fff]{1,80}", name):
        raise ValueError("STRATEGY_NAME")
    if status not in ("DRAFT", "EXPERIMENTAL") or price_basis not in ("RAW", "FORWARD", "BACKWARD"):
        raise ValueError("STRATEGY_STATUS_OR_BASIS")
    if type(pit) is not bool or universe_kind not in (
            "CURRENT", "CUSTOM", "HISTORICAL", "HISTORICAL_WITH_DELISTED", "HISTORICAL_INDEX"):
        raise ValueError("STRATEGY_SCOPE")
    if not isinstance(formula, str) or not 1 <= len(formula) <= 4096:
        raise ValueError("STRATEGY_FORMULA")
    parameters = {} if parameters is None else parameters
    if (not isinstance(parameters, dict) or len(parameters) > 16 or
            any(not isinstance(k, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,31}", k)
                or k in indicators.NAMES | indicators.FUTURE_FUNCTIONS | {"C"}
                or type(v) is not int or not 0 <= v <= indicators.MAX_PERIOD
                for k, v in parameters.items())):
        raise ValueError("STRATEGY_PARAMETERS")
    try:
        tree = ast.parse(formula, mode="eval")
    except (SyntaxError, RecursionError):
        raise ValueError("STRATEGY_FORMULA") from None
    if len(list(ast.walk(tree))) > 256:
        raise ValueError("STRATEGY_FORMULA")
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id in parameters}
    if used != set(parameters):
        raise ValueError("STRATEGY_PARAMETERS")
    class Bind(ast.NodeTransformer):
        def visit_Name(self, node):
            return ast.copy_location(ast.Constant(parameters[node.id]), node) if node.id in parameters else node
    resolved_formula = ast.unparse(ast.fix_missing_locations(Bind().visit(tree)))
    # Validate the bound expression using the same engine as the execution model.
    indicators.evaluate(resolved_formula, {"C": []})
    def scope_values(values, allowed):
        if (not isinstance(values, (list, tuple)) or any(not isinstance(x, str) or x not in allowed for x in values)
                or len(set(values)) != len(values)):
            raise ValueError("STRATEGY_SCOPE")
        return sorted(values)
    markets = scope_values(markets, {"XSHG", "XSHE", "XBSE"})
    security_types = scope_values(security_types, {"EQUITY", "ETF", "FUND", "INDEX", "OTHER"})
    if not isinstance(factors, (list, tuple)) or len(factors) > 32:
        raise ValueError("STRATEGY_FACTORS")
    factors = [_definition(f) for f in factors]
    if len({f["version"] for f in factors}) != len(factors):
        raise ValueError("STRATEGY_FACTORS")
    field_dependencies = {"open": "ohlc", "high": "ohlc", "low": "ohlc",
                          "close": "ohlc", "volume": "volume", "turnover": "turnover"}
    required = sorted({"ohlc"} | {field_dependencies[f] for item in factors for f in item["fields"]})
    declaration = dict(mode="BACKTEST", required=required, optional=list(optional),
                       conditional={} if conditional is None else conditional)
    resolved = dependencies(declaration, basis=price_basis, pit=pit, universe_kind=universe_kind)
    body = dict(name=name, formula=formula, resolved_formula=resolved_formula,
                parameters=dict(sorted(parameters.items())), markets=markets, security_types=security_types,
                factors=sorted(factors, key=lambda x: x["version"]),
                price_basis=price_basis, pit=pit, universe_kind=universe_kind,
                status=status, dependencies=resolved, engine=indicators.VERSION,
                research_version=VERSION, execution_authorized=False)
    return body | {"version": digest(body)}


class StrategyCatalog:
    """Append-only declarations in the existing local preferences database.

    A strategy head is a compare-and-swap pointer. No market data or results are
    persisted here and a saved declaration cannot authorize execution.
    """
    def __init__(self, path):
        from pathlib import Path
        import sqlite3
        self.path = Path(path)
        with sqlite3.connect(self.path) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS research_strategy_versions(
                    version TEXT PRIMARY KEY, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS research_strategy_heads(
                    name TEXT PRIMARY KEY, version TEXT NOT NULL
                        REFERENCES research_strategy_versions(version));
            """)

    def save(self, declaration, expected_version=None):
        import sqlite3
        from .trust_registry import canonical
        if not isinstance(declaration, dict):
            raise ValueError("STRATEGY_DECLARATION")
        # Rebuild from source fields so clients cannot forge dependencies or status.
        try:
            deps = declaration["dependencies"]["declaration"]
            expected = define_strategy(declaration["name"], declaration["formula"],
                factors=declaration["factors"], optional=deps["optional"],
                conditional=deps["conditional"], price_basis=declaration["price_basis"],
                pit=declaration["pit"], universe_kind=declaration["universe_kind"],
                status=declaration["status"], parameters=declaration["parameters"],
                markets=declaration["markets"], security_types=declaration["security_types"])
        except (KeyError, TypeError):
            raise ValueError("STRATEGY_DECLARATION") from None
        if declaration != expected:
            raise ValueError("STRATEGY_VERSION")
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT version FROM research_strategy_heads WHERE name=?",
                             (declaration["name"],)).fetchone()
            if (row[0] if row else None) != expected_version:
                raise ValueError("STRATEGY_HEAD_CONFLICT")
            db.execute("INSERT OR IGNORE INTO research_strategy_versions VALUES (?,?)",
                       (declaration["version"], canonical(declaration).decode()))
            db.execute("INSERT INTO research_strategy_heads VALUES (?,?) ON CONFLICT(name) DO UPDATE SET version=excluded.version",
                       (declaration["name"], declaration["version"]))
        return declaration

    def get(self, version):
        import json
        import sqlite3
        _version(version)
        with sqlite3.connect(self.path) as db:
            row = db.execute("SELECT body FROM research_strategy_versions WHERE version=?", (version,)).fetchone()
        if not row:
            raise ValueError("STRATEGY_NOT_FOUND")
        body = json.loads(row[0])
        if digest({k:v for k,v in body.items() if k != "version"}) != version:
            raise ValueError("STRATEGY_INTEGRITY")
        return body

    def list(self):
        import sqlite3
        with sqlite3.connect(self.path) as db:
            versions = [r[0] for r in db.execute("SELECT version FROM research_strategy_heads ORDER BY name")]
        return [self.get(v) for v in versions]


class FactorCatalog:
    """Append-only, content-addressed factor definitions in the local DB."""
    def __init__(self, path):
        from pathlib import Path
        import sqlite3
        self.path = Path(path)
        with sqlite3.connect(self.path) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS research_factor_versions(
                    version TEXT PRIMARY KEY, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS research_factor_heads(
                    name TEXT PRIMARY KEY, version TEXT NOT NULL
                        REFERENCES research_factor_versions(version));
            """)

    def save(self, definition, expected_version=None):
        import sqlite3
        from .trust_registry import canonical
        if not isinstance(definition, dict):
            raise ValueError("FACTOR_DEFINITION")
        try:
            expected = define_factor(definition["name"], definition["expression"])
        except (KeyError, TypeError):
            raise ValueError("FACTOR_DEFINITION") from None
        if definition != expected:
            raise ValueError("FACTOR_VERSION")
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT version FROM research_factor_heads WHERE name=?",
                             (expected["name"],)).fetchone()
            if (row[0] if row else None) != expected_version:
                raise ValueError("FACTOR_HEAD_CONFLICT")
            db.execute("INSERT OR IGNORE INTO research_factor_versions VALUES (?,?)",
                       (expected["version"], canonical(expected).decode()))
            db.execute("INSERT INTO research_factor_heads VALUES (?,?) ON CONFLICT(name) DO UPDATE SET version=excluded.version",
                       (expected["name"], expected["version"]))
        return expected

    def get(self, version):
        import json
        import sqlite3
        _version(version)
        with sqlite3.connect(self.path) as db:
            row = db.execute("SELECT body FROM research_factor_versions WHERE version=?", (version,)).fetchone()
        if not row:
            raise ValueError("FACTOR_NOT_FOUND")
        body = json.loads(row[0])
        if _definition(body)["version"] != version:
            raise ValueError("FACTOR_INTEGRITY")
        return body

    def list(self):
        import sqlite3
        with sqlite3.connect(self.path) as db:
            versions = [row[0] for row in db.execute("SELECT version FROM research_factor_heads ORDER BY name")]
        return [self.get(version) for version in versions]


def dispatch(request):
    """JSON-compatible, stateless research interface. Does not publish or execute trades."""
    if not isinstance(request, dict) or set(request) != {"operation", "arguments"}:
        raise ValueError("FACTOR_REQUEST")
    operations = {"define": define_factor, "analyze": analyze_factor, "compare": compare_factors,
                  "outcomes": evaluate_outcomes, "strategy": define_strategy}
    fn = operations.get(request["operation"]) if isinstance(request["operation"], str) else None
    if fn is None or not isinstance(request["arguments"], dict):
        raise ValueError("FACTOR_REQUEST")
    try:
        return fn(**request["arguments"])
    except TypeError as exc:
        raise ValueError("FACTOR_ARGUMENTS") from exc


if __name__ == "__main__":
    import json
    import sys
    try:
        raw = sys.stdin.buffer.read(16 * 1024 * 1024 + 1)
        if len(raw) > 16 * 1024 * 1024:
            raise ValueError("FACTOR_REQUEST_LIMIT")
        print(json.dumps(dispatch(json.loads(raw)), ensure_ascii=False, allow_nan=False))
    except (ValueError, KeyError, UnicodeError, OverflowError):
        print('{"error":"FACTOR_REQUEST_INVALID"}', file=sys.stderr)
        raise SystemExit(1)
