"""Synthetic GitHub CLI responses for the fail-closed merge preflight."""
import json
from pathlib import Path
import tempfile
import unittest

from scripts.acceptance import pr_merge_gate


HEAD = "a" * 40
PR = {"number": 123, "state": "OPEN", "isDraft": False,
      "baseRefName": "main", "headRefOid": HEAD, "mergeable": "MERGEABLE"}
CHECK = {"name": "Synthetic data import and research checks", "bucket": "pass",
         "state": "SUCCESS", "workflow": "QuantStudio MVP checks",
         "event": "pull_request", "link": "https://example.invalid/run"}


class FakeRunner:
    def __init__(self, *, check_rows=None, views=None, check_exit=0, merge_exit=0):
        self.check_rows = [CHECK] if check_rows is None else check_rows
        self.views = [PR, PR] if views is None else views
        self.check_exit = check_exit
        self.merge_exit = merge_exit
        self.commands = []

    def __call__(self, command, **kwargs):
        self.commands.append(command)
        if command[1:3] == ["pr", "view"]:
            return pr_merge_gate.subprocess.CompletedProcess(
                command, 0, json.dumps(self.views.pop(0)), "")
        if command[1:3] == ["pr", "checks"]:
            return pr_merge_gate.subprocess.CompletedProcess(
                command, self.check_exit, json.dumps(self.check_rows), "")
        if command[1:3] == ["pr", "merge"]:
            return pr_merge_gate.subprocess.CompletedProcess(
                command, self.merge_exit, "", "")
        raise AssertionError(command)


class MergeGateTests(unittest.TestCase):
    def evaluate(self, runner, **kwargs):
        return pr_merge_gate.evaluate("123", expected_check=CHECK["name"],
                                      expected_workflow=CHECK["workflow"],
                                      runner=runner, **kwargs)

    def test_current_pr_ci_success_is_ready_without_merging_by_default(self):
        runner = FakeRunner()
        report = self.evaluate(runner)
        self.assertEqual(report["decision"], "READY_FOR_EXPLICIT_ACTION")
        self.assertFalse(report["auto_merge_requested"])
        self.assertFalse(any(command[1:3] == ["pr", "merge"] for command in runner.commands))

    def test_auto_merge_is_requested_only_after_ci_and_pinned_to_head(self):
        runner = FakeRunner()
        report = self.evaluate(runner, enable_auto_merge=True)
        self.assertTrue(report["auto_merge_requested"])
        self.assertEqual(runner.commands[-1], ["gh", "pr", "merge", "123", "--auto", "--merge",
                                                "--match-head-commit", HEAD])

    def test_empty_pending_failed_skipped_or_unexpected_check_blocks(self):
        variants = [
            [],
            [CHECK | {"bucket": "pending", "state": "IN_PROGRESS"}],
            [CHECK | {"bucket": "fail", "state": "FAILURE"}],
            [CHECK | {"bucket": "cancel", "state": "CANCELLED"}],
            [CHECK | {"bucket": "skipping", "state": "SKIPPED"}],
            [CHECK | {"name": "Unrelated check"}],
            [CHECK | {"event": "push"}],
        ]
        for rows in variants:
            with self.subTest(rows=rows):
                with self.assertRaises(pr_merge_gate.GateError):
                    self.evaluate(FakeRunner(check_rows=rows))

    def test_pr_head_race_blocks_merge(self):
        changed = PR | {"headRefOid": "b" * 40}
        runner = FakeRunner(views=[PR, changed])
        with self.assertRaisesRegex(pr_merge_gate.GateError, "PR_HEAD_CHANGED_DURING_CHECK"):
            self.evaluate(runner, enable_auto_merge=True)
        self.assertFalse(any(command[1:3] == ["pr", "merge"] for command in runner.commands))

    def test_closed_draft_wrong_base_and_unconfirmed_mergeability_block(self):
        cases = [PR | {"state": "MERGED"}, PR | {"isDraft": True},
                 PR | {"baseRefName": "develop"}, PR | {"mergeable": "UNKNOWN"}]
        for invalid in cases:
            with self.subTest(invalid=invalid):
                with self.assertRaises(pr_merge_gate.GateError):
                    self.evaluate(FakeRunner(views=[invalid, invalid]))

    def test_gh_pending_exit_still_blocks_on_json_state(self):
        runner = FakeRunner(check_rows=[CHECK | {"bucket": "pending", "state": "QUEUED"}],
                            check_exit=8)
        with self.assertRaisesRegex(pr_merge_gate.GateError, "PR_CHECKS_NOT_ALL_SUCCESS"):
            self.evaluate(runner)

    def test_merge_failure_is_reported(self):
        runner = FakeRunner(merge_exit=1)
        with self.assertRaisesRegex(pr_merge_gate.GateError, "GH_AUTO_MERGE_REQUEST_FAILED"):
            self.evaluate(runner, enable_auto_merge=True)

    def test_private_report_is_exclusive_and_mode_0600(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "gate.json"
            report = {"pr": 123, "head_sha": HEAD}
            repo_root = Path(__file__).resolve().parents[3]
            pr_merge_gate._write_private_report(target, report, repo_root=repo_root)
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(target.read_text()), report)
            with self.assertRaisesRegex(pr_merge_gate.GateError, "REPORT_EXISTS"):
                pr_merge_gate._write_private_report(target, report, repo_root=repo_root)

    def test_private_report_rejects_repository_paths(self):
        repo_root = Path(__file__).resolve().parents[3]
        with self.assertRaisesRegex(pr_merge_gate.GateError, "REPORT_PATH_NOT_PRIVATE_EXTERNAL"):
            pr_merge_gate._write_private_report(repo_root / "blocked.json", {}, repo_root=repo_root)


if __name__ == "__main__":
    unittest.main()
