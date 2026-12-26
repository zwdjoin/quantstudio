"""Fail-closed PR CI gate before requesting GitHub Auto Merge.

GitHub Auto Merge is not itself a CI gate. This command waits for every check
on the current PR head to pass, confirms the head did not change, and pins the
merge request to that exact commit. It never changes repository protections.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from typing import Any


class GateError(RuntimeError):
    pass


def _gh_json(args: list[str], *, runner=subprocess.run) -> Any:
    result = runner(["gh", *args], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise GateError(f"GH_COMMAND_FAILED:{args[0]}:{result.returncode}")
    try:
        return json.loads(result.stdout)
    except (TypeError, json.JSONDecodeError):
        raise GateError(f"GH_JSON_INVALID:{args[0]}") from None


def _view(pr: str, *, runner=subprocess.run) -> dict[str, Any]:
    data = _gh_json(["pr", "view", pr, "--json",
                     "number,state,isDraft,baseRefName,headRefOid,mergeable"], runner=runner)
    if not isinstance(data, dict):
        raise GateError("PR_METADATA_INVALID")
    if data.get("state") != "OPEN":
        raise GateError("PR_NOT_OPEN")
    if data.get("isDraft") is not False:
        raise GateError("PR_DRAFT")
    if data.get("baseRefName") != "main":
        raise GateError("PR_BASE_NOT_MAIN")
    if data.get("mergeable") != "MERGEABLE":
        raise GateError("PR_NOT_CONFIRMED_MERGEABLE")
    sha = data.get("headRefOid")
    if (not isinstance(sha, str) or len(sha) != 40
            or any(c not in "0123456789abcdef" for c in sha)):
        raise GateError("PR_HEAD_SHA_INVALID")
    return data


def _checks(pr: str, *, expected_check: str, expected_workflow: str,
            runner=subprocess.run) -> list[dict[str, Any]]:
    result = runner(["gh", "pr", "checks", pr,
                     "--json", "name,bucket,state,workflow,event,link"],
                    capture_output=True, text=True, check=False)
    # gh returns 8 when checks are pending, but still returns JSON. Other
    # nonzero codes are API/CLI failures and cannot be treated as evidence.
    if result.returncode not in (0, 8):
        raise GateError(f"GH_COMMAND_FAILED:pr-checks:{result.returncode}")
    try:
        checks = json.loads(result.stdout)
    except (TypeError, json.JSONDecodeError):
        raise GateError("PR_CHECKS_JSON_INVALID") from None
    if not isinstance(checks, list) or not checks:
        raise GateError("PR_CHECKS_EMPTY")
    matches = [item for item in checks if isinstance(item, dict)
               and item.get("name") == expected_check
               and item.get("workflow") == expected_workflow
               and item.get("event") == "pull_request"]
    if not matches:
        raise GateError("EXPECTED_PROJECT_CI_MISSING")
    if any(not isinstance(item, dict) or item.get("bucket") != "pass"
           or item.get("state") != "SUCCESS" for item in checks):
        raise GateError("PR_CHECKS_NOT_ALL_SUCCESS")
    if any(item.get("bucket") != "pass" or item.get("state") != "SUCCESS"
           for item in matches):
        raise GateError("EXPECTED_PROJECT_CI_NOT_SUCCESS")
    return checks


def _write_private_report(path: Path, report: dict[str, Any], *, repo_root: Path) -> None:
    target = path.absolute()
    parent = target.parent
    try:
        if target.is_symlink() or target.resolve().is_relative_to(repo_root.resolve()):
            raise GateError("REPORT_PATH_NOT_PRIVATE_EXTERNAL")
        metadata = parent.stat()
    except OSError:
        raise GateError("REPORT_PARENT_INVALID") from None
    if metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
        raise GateError("REPORT_PARENT_NOT_PRIVATE")
    payload = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(payload)
    except FileExistsError:
        raise GateError("REPORT_EXISTS") from None


def _update_private_report(path: Path, report: dict[str, Any], *, repo_root: Path) -> None:
    target = path.absolute()
    if not hasattr(os, "getuid") or target.is_symlink() or target.resolve().is_relative_to(repo_root.resolve()):
        raise GateError("REPORT_PATH_NOT_PRIVATE_EXTERNAL")
    fd = os.open(target, os.O_WRONLY | os.O_TRUNC | os.O_NOFOLLOW)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        metadata = os.fstat(stream.fileno())
        if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.getuid()
                or metadata.st_mode & 0o077):
            raise GateError("REPORT_FILE_NOT_PRIVATE")
        stream.write(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def _request_auto_merge(pr_number: int, sha: str, *, runner=subprocess.run) -> None:
    merged = runner(["gh", "pr", "merge", str(pr_number), "--auto", "--merge",
                     "--match-head-commit", sha], capture_output=True, text=True, check=False)
    if merged.returncode != 0:
        raise GateError(f"GH_AUTO_MERGE_REQUEST_FAILED:{merged.returncode}")


def evaluate(pr: str, *, expected_check: str, expected_workflow: str,
             enable_auto_merge: bool = False, runner=subprocess.run) -> dict[str, Any]:
    """Check current-head CI; optionally request Auto Merge for that exact head."""
    before = _view(pr, runner=runner)
    checks = _checks(pr, expected_check=expected_check,
                     expected_workflow=expected_workflow, runner=runner)
    after = _view(pr, runner=runner)
    if before["headRefOid"] != after["headRefOid"]:
        raise GateError("PR_HEAD_CHANGED_DURING_CHECK")
    sha = after["headRefOid"]
    result: dict[str, Any] = {
        "pr": after["number"],
        "base": "main",
        "head_sha": sha,
        "ci_workflow": expected_workflow,
        "expected_check": expected_check,
        "checks": [{"name": item["name"], "workflow": item.get("workflow"),
                    "state": item["state"], "bucket": item["bucket"],
                    "link": item.get("link")} for item in checks],
        "decision": "READY_FOR_EXPLICIT_ACTION",
        "auto_merge_requested": False,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }
    if enable_auto_merge:
        _request_auto_merge(after["number"], sha, runner=runner)
        result["auto_merge_requested"] = True
        result["decision"] = "AUTO_MERGE_REQUESTED_AFTER_CI_PASS"
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pr", help="open pull request number")
    parser.add_argument("--expected-check", default="Synthetic data import and research checks")
    parser.add_argument("--expected-workflow", default="QuantStudio MVP checks")
    parser.add_argument("--enable-auto-merge", action="store_true",
                        help="request merge only after current-head CI has passed")
    parser.add_argument("--report", type=Path,
                        help="new 0600 report in a private directory outside the repository")
    args = parser.parse_args()
    if args.enable_auto_merge and args.report is None:
        parser.error("--report is required with --enable-auto-merge")
    try:
        # Persist the verified preflight before requesting a merge so a later
        # CLI or filesystem error cannot erase the CI decision record.
        report = evaluate(args.pr, expected_check=args.expected_check,
                          expected_workflow=args.expected_workflow)
        if args.report:
            repo_root = Path(__file__).resolve().parents[2]
            if not hasattr(os, "getuid"):
                raise GateError("REPORT_OWNER_CHECK_UNSUPPORTED")
            _write_private_report(args.report, report, repo_root=repo_root)
        if args.enable_auto_merge:
            try:
                _request_auto_merge(report["pr"], report["head_sha"])
            except GateError as error:
                report["decision"] = "AUTO_MERGE_REQUEST_FAILED"
                report["auto_merge_error"] = str(error)
                if args.report:
                    _update_private_report(args.report, report, repo_root=repo_root)
                raise
            report["auto_merge_requested"] = True
            report["decision"] = "AUTO_MERGE_REQUESTED_AFTER_CI_PASS"
            if args.report:
                _update_private_report(args.report, report, repo_root=repo_root)
        print(json.dumps({key: report[key] for key in (
            "pr", "head_sha", "decision", "auto_merge_requested")}, ensure_ascii=False))
        return 0
    except GateError as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
