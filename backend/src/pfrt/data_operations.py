"""Operator CLI for local data operations. Run the worker separately from Web."""
import argparse
import json
import logging
import sqlite3
import threading

from pfrt.datasets.data_operations import (
    Operations, authorize, make_worker, plan_incremental, private_config, public_plan,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="Private operator configuration JSON")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    commands.add_parser("plan")
    scan = commands.add_parser("scan", help="Read-only TDX change discovery")
    scan.add_argument("--details", action="store_true", help="Include private file identifiers and fingerprints")
    commands.add_parser("gaps")
    p = commands.add_parser("scan-task")
    p.add_argument("--key", required=True)
    p = commands.add_parser("plan-show")
    p.add_argument("plan_id")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--limit", type=int, default=100)
    p = commands.add_parser("plan-execute")
    p.add_argument("plan_id")
    p.add_argument("--allow-historical", action="store_true")
    p = commands.add_parser("plan-cancel")
    p.add_argument("plan_id")
    for name in ("sync", "quality", "backup", "restore", "activate"):
        p = commands.add_parser(name)
        p.add_argument("--key", required=True, help="Stable idempotency key for this request")
        if name == "quality":
            p.add_argument("--version")
        if name == "restore":
            p.add_argument("--backup-id", required=True)
        if name == "activate":
            p.add_argument("--version", required=True)
            p.add_argument("--expected-active", required=True)
    p = commands.add_parser("task")
    p.add_argument("action", choices=("pause", "resume", "cancel", "retry"))
    p.add_argument("task_id")
    p = commands.add_parser("schedule")
    p.add_argument("--time", required=True, help="Local HH:MM")
    p.add_argument("--zone", required=True, help="IANA time zone")
    p.add_argument("--disable", action="store_true")
    p.add_argument("--scan-only", action="store_true", help="Schedule plan discovery without publishing Raw")
    p = commands.add_parser("worker")
    p.add_argument("--once", action="store_true")
    p.add_argument("--timeout-seconds", type=float, default=3600, help="Cooperative task deadline")
    args = parser.parse_args()
    try:
        config = private_config(args.config)
        ops = None if args.command == "scan" else Operations(config)
        if args.command == "status":
            result = ops.status()
        elif args.command == "scan":
            from pfrt.datasets.tdx_scan import scan_tdx, public_scan
            from pfrt.datasets.data_operations import require_source_enabled
            def permission():
                require_source_enabled(config)
                authorize(config)
            plan = scan_tdx(config["source"], config["raw_root"], authorize=permission)
            result = public_scan(plan, details=args.details)
        elif args.command in ("plan-show", "plan-cancel"):
            from pfrt.datasets.scan_plans import ScanPlans
            plans = ScanPlans(ops.queue)
            result = (plans.get(args.plan_id, offset=args.offset, limit=args.limit)
                      if args.command == "plan-show" else {"cancelled":plans.cancel(args.plan_id, raw_root=config["raw_root"])})
        elif args.command == "scan-task":
            task, created = ops.enqueue("OPS_SCAN", {}, args.key)
            result = {"task":task, "created":created}
        elif args.command == "plan-execute":
            task, created = ops.enqueue("OPS_PLAN_EXECUTE",
                {"plan_id":args.plan_id, "allow_historical":args.allow_historical}, "plan-"+args.plan_id)
            result = {"task":task, "created":created}
        elif args.command == "plan":
            authorize(config)
            result = public_plan(plan_incremental(config["source"], config["raw_root"]))
        elif args.command == "gaps":
            result = ops.recheck_gaps()
        elif args.command == "schedule":
            if not args.disable:
                authorize(config)
            result = ops.scheduler.set_daily(args.time, args.zone, not args.disable, scan_only=args.scan_only)
        elif args.command == "task":
            result = ops.control(args.task_id, args.action)
        elif args.command == "worker":
            worker = make_worker(config, ops.queue, max_runtime_seconds=args.timeout_seconds)
            stop = threading.Event()
            def beat():
                while not stop.is_set():
                    try:
                        ops.scheduler.heartbeat(worker.worker_id)
                    except (sqlite3.Error, OSError):
                        logging.warning("OPERATIONS_HEARTBEAT_UNAVAILABLE")
                    stop.wait(20)
            thread = threading.Thread(target=beat, daemon=True)
            thread.start()
            try:
                if args.once:
                    ops.scheduler.tick()
                    result = {"task_id":worker.run_once()}
                else:
                    while not stop.is_set():
                        try:
                            ops.scheduler.tick()
                        except (OverflowError, sqlite3.Error, OSError):
                            # The due time is retained. Drain the queue and retry.
                            logging.warning("OPERATIONS_SCHEDULE_RETRY")
                        try:
                            task_id = worker.run_once()
                        except (sqlite3.Error, OSError):
                            logging.warning("OPERATIONS_WORKER_RETRY")
                            task_id = None
                        if task_id is None:
                            stop.wait(2)
                    result = {}
            except KeyboardInterrupt:
                worker.stop()
                result = {"stopped": True}
            finally:
                stop.set()
                thread.join(timeout=2)
        else:
            kind = {"sync":"OPS_SYNC", "quality":"LOCAL_QUALITY", "backup":"LOCAL_BACKUP",
                    "restore":"LOCAL_RESTORE", "activate":"LOCAL_ACTIVATE"}[args.command]
            payload = {}
            if args.command == "quality" and args.version:
                payload = {"version":args.version}
            if args.command == "restore":
                payload = {"backup_id":args.backup_id}
            if args.command == "activate":
                payload = {"version":args.version, "expected_active_version":args.expected_active}
            task, created = ops.enqueue(kind, payload, args.key)
            result = {"task":task, "created":created}
        print(json.dumps(result, ensure_ascii=False, default=str))
    except (ValueError, PermissionError, OSError, OverflowError, RuntimeError, KeyError) as exc:
        # Exception messages can contain private filesystem paths.
        code = str(exc)
        if not code.isupper() or not code.replace("_","").isalnum():
            code = "OPERATIONS_UNAVAILABLE"
        parser.exit(1, code+"\n")


if __name__ == "__main__":
    main()
