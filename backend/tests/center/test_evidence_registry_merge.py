"""Regression coverage for the M2.2/M2.3 evidence registry integration."""
import json
import unittest

from pfrt.datasets.admission import evaluate_dataset, evaluate_matrix, load_matrix
from test_admission import EVIDENCE, MATRIX, complete_case


class EvidenceRegistryMergeTests(unittest.TestCase):
    def test_research_evidence_cannot_grant_dataset_authorization(self):
        registry = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        notice = next(e for e in registry["evidence"]
                      if e["evidence_id"] == "M23.SSE.CALENDAR.2025.NOTICE")
        self.assertEqual(notice["applicability"], [])
        provider, dataset, fixture = complete_case()
        fixture["evidence"].append(notice)
        dataset["gates"]["source_authorization"] = {
            "status": "VERIFIED_OFFICIAL",
            "evidence_ids": [notice["evidence_id"]],
            "allowed_uses": dataset["required_uses"],
        }
        result = evaluate_dataset(provider, dataset, fixture, "2026-12-22")
        self.assertEqual(result.status, "NOT_ADMITTED")
        self.assertEqual(result.publishable_fields, ())
        self.assertEqual(result.strict_pit_fields, ())

    def test_merged_registry_preserves_fail_closed_tdx_admission(self):
        registry = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        matrix = load_matrix(MATRIX, EVIDENCE)
        results = evaluate_matrix(matrix, registry, "2026-12-22")
        tdx = [result for result in results if result.provider_id == "tdx-local"]
        self.assertTrue(tdx)
        for result in tdx:
            self.assertEqual(result.status, "NOT_ADMITTED")
            self.assertEqual(result.publishable_fields, ())
            self.assertEqual(result.strict_pit_fields, ())
