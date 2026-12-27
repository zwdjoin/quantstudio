"""Snapshot-bound, read-only research execution. No publication or trading authority."""
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from zoneinfo import ZoneInfo

from .evidence_registry import Scope
from .historical_backtest import historical_backtest
from .research_scope import evaluate, observe_experimental
from .trust_registry import canonical, digest, _private_path
from .evidence_registry import timestamp

MODEL = "snapshot-next-open-capacity-v1"
PARAMETERS = {"formula", "initial_cash", "quantity", "commission_per_fill",
              "slippage_bps", "buy_fee_bps", "sell_fee_bps"}


def definition_input(d):
    return {k: d[k] for k in ("start", "end", "markets", "security_types", "frequency",
                              "fields", "price_basis", "pit", "decision_time",
                              "data_version", "dependencies")} | {
        "universe": {k: v for k, v in d["universe"].items() if k != "version"}}


def execute_research(*, snapshot, run_id, parameters, store, registry, sources, catalog):
    """Re-evaluate current evidence before using an immutable snapshot.

    A signed run supplies market/session evidence, never user-controlled prices,
    dates, universe or limits. Only strategy and cost parameters may be overridden.
    """
    report = snapshot["report"]
    d = report["definition"]
    version = d["data_version"]

    def blocked(reason):
        body = dict(status="BLOCKED", reason=reason, model=MODEL, data_version=version,
                    snapshot_id=snapshot["snapshot_id"], strict_pit_allowed=False,
                    standard_allowed=False, live_allowed=False)
        return body | {"result_hash": digest(body)}

    if digest({k:v for k,v in report.items() if k != "report_sha256"}) != report.get("report_sha256"):
        return blocked("SNAPSHOT_INTEGRITY")
    if report["status"] != "PASS":
        return blocked("RESEARCH_SCOPE_NOT_PASS")
    if (d["dependencies"].get("mode") != "BACKTEST" or not d["pit"]
            or d["price_basis"] != "RAW" or not d["universe"]["kind"].startswith("HISTORICAL")
            or "close" not in d["fields"] or not d["decision_time"]
            or not {"actions", "suspensions", "availability"} <= set(report["dependencies"]["required"])):
        return blocked("EXECUTION_SCOPE_UNSUPPORTED")
    members = d["universe"]["members"]
    if (len(members) != 1 or members[0]["from"] > d["start"] or members[0]["until"] <= d["end"]):
        return blocked("SINGLE_FULL_INTERVAL_SECURITY_REQUIRED")
    if parameters is not None and (not isinstance(parameters, dict) or set(parameters) - PARAMETERS):
        return blocked("BACKTEST_PARAMETERS")
    scope = Scope("TDX_LOCAL", "experimental", version)
    rights = sources.authorized_sources(scope, "research_backtest") if sources else {}
    if "TDX_LOCAL" not in rights or not registry or not catalog:
        return blocked("RESEARCH_AUTHORIZATION_UNKNOWN")
    raw_definition = definition_input(d)
    observation = observe_experimental(raw_definition, store, catalog, scope)
    current = evaluate(raw_definition, scope=scope, registry=registry, sources=rights,
                       catalog=catalog, observed=observation)
    if current["status"] != "PASS" or current["report_sha256"] != report["report_sha256"]:
        return blocked("RESEARCH_EVIDENCE_CHANGED")
    try:
        spec = catalog.backtest_run(scope, run_id)
    except ValueError:
        return blocked("BACKTEST_RUN_UNKNOWN_OR_AMBIGUOUS")
    if (spec.get("research_report_sha256") != report["report_sha256"]
            or spec.get("data_version") != version or spec.get("instrument") != members[0]["symbol"]
            or spec.get("start") != d["start"] or spec.get("end") != d["end"]
            or spec.get("execution_model") != MODEL):
        return blocked("BACKTEST_SCOPE_BINDING")
    records=catalog.replay_records(scope)
    if spec.get("replay_sha256") != digest(records):
        return blocked("BACKTEST_REPLAY_BINDING")
    try:
        if any(timestamp(s["decision_at"]).astimezone(ZoneInfo("Asia/Shanghai")).strftime("%H:%M:%S")
               != d["decision_time"] for s in spec["sessions"]):
            return blocked("BACKTEST_DECISION_TIME")
    except (KeyError, TypeError, ValueError):
        return blocked("BACKTEST_DECISION_TIME")
    result = historical_backtest(spec=spec, records=records, scope=scope,
                                 registry=registry, authorized_sources=rights,
                                 parameters=parameters or {}, execution_guard=True)
    if result["status"] != "RESEARCH_ONLY":
        return blocked(result["reason"])
    effective = {k:(parameters or {}).get(k, spec[k]) for k in PARAMETERS}
    versions = dict(scope=d["version"], universe=d["universe"]["version"], data=version,
                    evidence=report["evidence_versions"], strategy=digest({
                        "formula":effective["formula"], "engine":result["result"]["formula_engine"]}),
                    parameters=digest(effective), execution=MODEL,
                    commission=digest({k:effective[k] for k in
                        ("commission_per_fill","buy_fee_bps","sell_fee_bps")}),
                    slippage=digest({"slippage_bps":effective["slippage_bps"]}),
                    signed_spec=digest(spec))
    body = dict(status="RESEARCH_ONLY", model=MODEL, snapshot_id=snapshot["snapshot_id"],
                run_id=run_id, instrument=members[0]["symbol"], start=d["start"], end=d["end"],
                price_basis="RAW", sources=report["authorized_source_versions"],
                pit_status="SCOPE_EVIDENCE_REVIEWED", universe_status="HISTORICAL_MEMBERSHIP_REVIEWED",
                versions=versions, parameters=effective,
                risks=["Research simulation, single security and fixed quantity",
                       "Next-open fills require evidenced opening capacity",
                       "Only evidenced cash dividends are supported; adjusted prices and other actions are blocked",
                       "Strict PIT, Standard and live trading remain disabled"],
                replay=result, strict_pit_allowed=False, standard_allowed=False, live_allowed=False)
    return body | {"result_hash":digest(body)}


class ResearchRuns:
    """Opt-in private, append-only result storage under the snapshot directory."""
    def __init__(self, snapshot_root):
        parent = _private_path(Path(snapshot_root) / "probe").parent
        if (parent / "runs").is_symlink():
            raise PermissionError("RESEARCH_STORE_PRIVATE")
        (parent / "runs").mkdir(mode=0o700, exist_ok=True)
        self.root = _private_path(Path(snapshot_root) / "runs" / "probe").parent
        st = self.root.stat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
            raise PermissionError("RESEARCH_STORE_PRIVATE")

    def put(self, result):
        if result.get("status") != "RESEARCH_ONLY" or digest(
                {k:v for k,v in result.items() if k != "result_hash"}) != result.get("result_hash"):
            raise ValueError("RESEARCH_RUN_INTEGRITY")
        rid = result["result_hash"]
        raw = canonical(result)
        if len(raw) > 16 * 1024 * 1024:
            raise ValueError("RESEARCH_RUN_SIZE")
        fd, temp = tempfile.mkstemp(prefix=".run-", dir=self.root)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(raw); f.flush(); os.fsync(f.fileno())
            try:
                os.link(temp, self.root / (rid + ".json"))
            except FileExistsError:
                self.get(rid)
        finally:
            os.unlink(temp)
        return rid

    def get(self, rid):
        if not isinstance(rid, str) or not re.fullmatch("[a-f0-9]{64}", rid):
            raise ValueError("RESEARCH_RUN_ID")
        fd = os.open(self.root / (rid + ".json"), os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as f:
            st = os.fstat(f.fileno())
            if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid()
                    or st.st_mode & 0o077 or st.st_size > 16 * 1024 * 1024):
                raise PermissionError("RESEARCH_RUN_PRIVATE")
            result = json.load(f)
        if result.get("result_hash") != rid or digest(
                {k:v for k,v in result.items() if k != "result_hash"}) != rid:
            raise ValueError("RESEARCH_RUN_INTEGRITY")
        return result

    def list(self):
        return [self.get(p.stem) for p in sorted(self.root.glob("*.json"))]


def compare_runs(a, b):
    keys = ("snapshot_id", "instrument", "start", "end", "versions", "parameters", "risks")
    return dict(left=a["result_hash"], right=b["result_hash"],
                changes={k:dict(before=a[k], after=b[k]) for k in keys if a[k] != b[k]},
                metrics=dict(before=a["replay"]["result"]["metrics"],
                             after=b["replay"]["result"]["metrics"]))


def reproduce_run(saved, *, snapshot, store, registry, sources, catalog):
    """Re-execute a saved run under the current evidence gate without persisting.

    Matching hashes demonstrate deterministic replay with this implementation.
    They do not constitute an independent financial implementation or grant access.
    """
    if (saved.get("status") != "RESEARCH_ONLY"
            or digest({k: v for k, v in saved.items() if k != "result_hash"})
            != saved.get("result_hash")
            or saved.get("snapshot_id") != snapshot.get("snapshot_id")):
        raise ValueError("RESEARCH_RUN_INTEGRITY")
    result = execute_research(snapshot=snapshot, run_id=saved["run_id"],
        parameters=saved["parameters"], store=store, registry=registry,
        sources=sources, catalog=catalog)
    status = ("BLOCKED" if result["status"] != "RESEARCH_ONLY" else
              "MATCH" if result["result_hash"] == saved["result_hash"] else "DIFFERENT")
    body = dict(status=status, original_hash=saved["result_hash"],
                replay_hash=result.get("result_hash"),
                reason=result.get("reason") if status == "BLOCKED" else None,
                independent_implementation=False)
    return body | {"report_hash": digest(body)}
