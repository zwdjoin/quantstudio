import csv
from dataclasses import replace
from pathlib import Path
import unittest

from pfrt.datasets.admission import AdmissionResult
from pfrt.datasets.exchange_calendar import EffectiveDateRange
from pfrt.datasets.usage_policy import (
    Capability, Permission, ReviewedRight, UsageScope, permits, research_rights,
)


class UsageTest(unittest.TestCase):
    scope = UsageScope("SYN", "PRODUCT", "FACT", "CN", "internal", "noncommercial")
    admission = AdmissionResult("SYN", "FACT", "ADMITTED", (), (), ("x",), ("x",))
    grant = ReviewedRight(scope, Capability.API_ACCESS, ("SYN_1",), "VERIFIED_PROVIDER_SPECIFIC",
                          Permission.ALLOWED, EffectiveDateRange("2026-01-01", "2026-12-31"))

    def check(self, **changes):
        inputs = dict(admission=self.admission, scope=self.scope, operations=[Capability.API_ACCESS],
                      day="2026-11-02", rights=[self.grant], registered_ids=frozenset({"SYN_1"}))
        return permits(**{**inputs, **changes})

    def test_eight_independent_operations(self):
        self.assertEqual(len(Capability), 8)
        for op in Capability:
            grant = replace(self.grant, operation=op)
            self.assertTrue(self.check(rights=[grant], operations=[op]))
            for other in Capability:
                if op != other:
                    self.assertFalse(self.check(rights=[grant], operations=[op, other]))
        self.assertFalse(self.check(operations=[]))
        self.assertFalse(self.check(operations=["API_ACCESS"]))

    def test_scopes_and_existing_admission(self):
        for key in vars(self.scope):
            self.assertFalse(self.check(scope=replace(self.scope, **{key: "other"})))
        self.assertFalse(self.check(admission=replace(self.admission, status="CONDITIONALLY_ADMITTED")))
        self.assertFalse(self.check(day="2027-01-01"))
        scope = replace(self.scope, purpose="commercial")
        access = replace(self.grant, scope=scope)
        self.assertFalse(self.check(scope=scope, rights=[access]))
        self.assertTrue(self.check(scope=scope, rights=[
            access, replace(access, operation=Capability.COMMERCIAL_USE)]))

    def test_unresolved_and_conflicting(self):
        for change in (dict(evidence_ids=()), dict(evidence_status="UNKNOWN"), dict(coverage=None)):
            with self.assertRaises(ValueError):
                replace(self.grant, **change)
        self.assertFalse(self.check(registered_ids=frozenset()))
        for state in Permission:
            self.assertFalse(self.check(rights=[self.grant, replace(self.grant, decision=state)]))

    def test_research_evidence_cannot_grant(self):
        root = Path(__file__).resolve().parents[3] / "docs/research/m24"
        with (root / "08 来源索引.csv").open(encoding="utf-8-sig") as f:
            old = list(csv.reader(f))[1:]
        with (root / "recheck.csv").open(encoding="utf-8-sig") as f:
            now = list(csv.DictReader(f))
        self.assertEqual(len(old), 25)
        self.assertEqual(old, [[r["id"], r["source"], r["original_url"], r["baseline_sha256"]] for r in now])
        ids = {r["id"] for r in now}
        self.assertEqual(len(ids), 25)
        for row in now:
            self.assertEqual(row["verification"], "UNKNOWN")
            if row["method"] == "GET":
                self.assertRegex(row["response_sha256"], "^[a-f0-9]{64}$")
                self.assertEqual(row["comparison"] == "MATCH", row["baseline_sha256"] == row["response_sha256"])
        rights = research_rights()
        for scope in {r.scope for r in rights}:
            ops = [r.operation for r in rights if r.scope == scope]
            self.assertCountEqual(ops, list(Capability))
        for right in rights:
            self.assertTrue(ids.issuperset(right.evidence_ids))
            self.assertNotEqual(right.decision, Permission.ALLOWED)
            if right.decision is Permission.DENIED:
                self.assertEqual(right.scope.product_id, "AI_POINTS")
