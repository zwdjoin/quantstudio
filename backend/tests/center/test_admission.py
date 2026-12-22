"""Synthetic-only contracts for evidence matrices and TDX candidate mapping."""
import json
from pathlib import Path
import struct
import unittest

from pfrt.datasets.admission import evaluate_dataset, evaluate_matrix, load_matrix, validate_matrix
from pfrt.datasets.tdx_mapping import map_synthetic_tdx_record


ROOT = Path(__file__).resolve().parents[3]
MATRIX = ROOT / "docs/architecture/data-sources/M2.2/provider-capability-matrix.json"
EVIDENCE = ROOT / "docs/architecture/data-sources/M2.2/EVIDENCE_REGISTRY.json"


class AdmissionContracts(unittest.TestCase):
    def test_current_provider_matrix_is_valid_and_fail_closed(self):
        matrix = load_matrix(MATRIX)
        registry = json.loads(EVIDENCE.read_text())
        evidence_ids = {item["evidence_id"] for item in registry["evidence"]}
        refs = set()
        results = evaluate_matrix(matrix, registry)
        self.assertGreaterEqual(len(results), 10)
        for provider in matrix["providers"]:
            refs.update(provider.get("evidence_references", []))
            for dataset in provider["datasets"]:
                for gate in dataset.get("gates", {}).values():
                    refs.update(gate.get("evidence_ids", []))
                for field in dataset.get("fields", {}).values():
                    refs.update(field.get("evidence_ids", []))
        self.assertFalse(refs - evidence_ids)
        self.assertTrue(all(result.status == "NOT_ADMITTED" for result in results))
        self.assertEqual({r.provider_id for r in results if r.provider_id == "tushare-pro"}, {"tushare-pro"})

    def test_unknown_units_and_pit_do_not_become_publishable_or_pit(self):
        matrix = load_matrix(MATRIX)
        tdx = next(p for p in matrix["providers"] if p["provider_id"] == "tdx-local")
        result = evaluate_dataset(tdx, tdx["datasets"][0], set())
        self.assertEqual(result.status, "NOT_ADMITTED")
        self.assertEqual(result.publishable_fields, ())
        self.assertEqual(result.strict_pit_fields, ())
        self.assertIn("source_authorization", result.blockers)

    def test_conditional_admission_excludes_unknown_fields_and_global_unknown_pit(self):
        evidence = ["SYNTHETIC_TEST_EVIDENCE"]
        provider = {"provider_id": "authorized-test"}
        passed = {"status": "VERIFIED_PROVIDER_SPECIFIC", "evidence_ids": evidence}
        gates = {name: passed.copy() for name in (
            "source_identity", "source_authorization", "instrument_mapping", "raw_provenance")}
        gates["source_authorization"]["allowed_uses"] = [
            "read", "retain_local", "normalize_internal", "display_local", "backup_local"]
        gates["synthetic_e2e"] = {"status": "INTERNAL_TESTED", "evidence_ids": evidence}
        gates["field_semantics"] = passed.copy()
        gates["units_precision"] = passed.copy()
        gates["revision_handling"] = passed.copy()
        gates["quality_rules"] = passed.copy()
        gates["local_real_acceptance_plan"] = passed.copy()
        gates["calendar"] = {"status": "PENDING", "evidence_ids": []}
        gates["pit_availability"] = {"status": "PENDING", "evidence_ids": []}
        good = {"semantic_status": passed["status"], "unit_status": passed["status"],
                "precision_status": passed["status"], "pit_status": passed["status"],
                "evidence_ids": evidence}
        dataset = {"dataset_id": "daily", "required_uses": [
            "read", "retain_local", "normalize_internal", "display_local", "backup_local"],
            "required_fields": ["open", "volume"], "gates": gates,
            "fields": {"open": good, "volume": {**good, "unit_status": "UNKNOWN", "evidence_ids": []}}}
        result = evaluate_dataset(provider, dataset, set(evidence))
        self.assertEqual(result.status, "CONDITIONALLY_ADMITTED")
        self.assertEqual(result.conditionally_admitted_fields, ("open",))
        self.assertEqual(result.publishable_fields, ("open",))
        self.assertEqual(result.strict_pit_fields, ())
        self.assertIn("field_not_publishable:volume", result.blockers)

    def test_fully_verified_fixture_can_be_admitted(self):
        evidence = ["SYNTHETIC_TEST_EVIDENCE"]
        provider = {"provider_id": "authorized-test"}
        gates = {name: {"status": "VERIFIED_PROVIDER_SPECIFIC", "evidence_ids": evidence}
                 for name in ("source_identity", "source_authorization", "instrument_mapping", "raw_provenance",
                              "calendar", "field_semantics", "units_precision", "revision_handling",
                              "pit_availability", "quality_rules", "local_real_acceptance_plan")}
        gates["source_authorization"]["allowed_uses"] = [
            "read", "retain_local", "normalize_internal", "display_local", "backup_local"]
        gates["synthetic_e2e"] = {"status": "INTERNAL_TESTED", "evidence_ids": evidence}
        field = {"semantic_status": "VERIFIED_PROVIDER_SPECIFIC", "unit_status": "VERIFIED_PROVIDER_SPECIFIC",
                 "precision_status": "VERIFIED_PROVIDER_SPECIFIC", "pit_status": "VERIFIED_PROVIDER_SPECIFIC",
                 "evidence_ids": evidence}
        dataset = {"dataset_id": "daily", "required_uses": [
            "read", "retain_local", "normalize_internal", "display_local", "backup_local"],
            "required_fields": ["open", "volume"], "gates": gates, "fields": {"open": field, "volume": field}}
        result = evaluate_dataset(provider, dataset, set(evidence))
        self.assertEqual(result.status, "ADMITTED")
        self.assertEqual(result.publishable_fields, ("open", "volume"))
        self.assertEqual(result.strict_pit_fields, ("open", "volume"))

    def test_verified_status_without_evidence_is_rejected(self):
        matrix = {"schema_version": 1, "providers": [{"provider_id": "x", "datasets": [
            {"dataset_id": "daily", "gates": {"source_identity": {"status": "VERIFIED_OFFICIAL"}}}
        ]}]}
        with self.assertRaisesRegex(ValueError, "CAPABILITY_EVIDENCE_REQUIRED:source_identity"):
            validate_matrix(matrix)

    def test_unknown_evidence_reference_is_rejected_by_runtime_checker(self):
        matrix = {"schema_version": 1, "providers": [{"provider_id": "x", "datasets": [
            {"dataset_id": "daily", "gates": {"source_identity": {
                "status": "VERIFIED_OFFICIAL", "evidence_ids": ["FABRICATED"]}}}
        ]}]}
        registry = {"evidence": [{"evidence_id": "REAL_EVIDENCE"}]}
        with self.assertRaisesRegex(ValueError, "CAPABILITY_EVIDENCE_UNKNOWN:source_identity"):
            validate_matrix(matrix, registry)
        with self.assertRaisesRegex(ValueError, "EVIDENCE_REGISTRY_REQUIRED"):
            evaluate_matrix(matrix, None)

    def test_mapping_schema_keeps_real_tdx_units_unknown(self):
        schema = json.loads((MATRIX.parent / "tdx-mapping-schema.json").read_text())
        self.assertEqual(schema["scope"], "synthetic-record-contract-only")
        self.assertFalse(schema["publish_unknown_unit_fields"])
        self.assertTrue(schema["pit"]["fail_closed"])
        for field in schema["fields"]:
            if field["target_field"] in {"open", "high", "low", "close", "volume", "amount"}:
                self.assertEqual(field["unit_status"], "UNKNOWN")
                self.assertEqual(field["mapping_status"], "PENDING")


class TDXMappingContracts(unittest.TestCase):
    def test_synthetic_raw_values_are_retained_without_assumed_units_or_pit(self):
        raw = struct.pack("<5IfII", 20250102, 1000, 1200, 900, 1100, 12345.0, 700, 9)
        mapped = map_synthetic_tdx_record(raw, source_record_id="SYNTHETIC-ROW-0001",
                                          caller_asserts_synthetic=True)
        self.assertTrue(mapped["synthetic_only"])
        self.assertIn("caller-asserted", mapped["synthetic_provenance"])
        self.assertEqual(mapped["trading_date"]["value"], "2025-01-02")
        self.assertEqual(mapped["trading_date"]["status"], "INTERNAL_TESTED")
        self.assertEqual(mapped["trading_date"]["meaning"], "record date only; not event_time or available_at")
        self.assertEqual(mapped["fields"]["open"]["raw_value"], 1000)
        self.assertIsNone(mapped["fields"]["open"]["standardized_value"])
        self.assertEqual(mapped["fields"]["volume"]["unit_status"], "UNKNOWN")
        self.assertEqual(mapped["fields"]["amount"]["unit_status"], "UNKNOWN")
        self.assertEqual(mapped["reserved_raw"], 9)
        self.assertIsNone(mapped["available_at"])
        self.assertFalse(mapped["strict_pit_eligible"])

    def test_invalid_or_path_shaped_record_locator_fails_closed(self):
        raw = struct.pack("<5IfII", 20250102, 1000, 1200, 900, 1100, 12345.0, 700, 0)
        for locator in ("/Users/private/file.day", "../real.day", "x\\y"):
            with self.subTest(locator=locator), self.assertRaisesRegex(ValueError, "TDX_OPAQUE_RECORD_ID_REQUIRED"):
                map_synthetic_tdx_record(raw, source_record_id=locator, caller_asserts_synthetic=True)
        with self.assertRaisesRegex(ValueError, "TDX_RECORD_SIZE"):
            map_synthetic_tdx_record(raw[:-1], source_record_id="SYNTHETIC-ROW-0002",
                                     caller_asserts_synthetic=True)

    def test_mapping_requires_explicit_caller_synthetic_assertion(self):
        raw = struct.pack("<5IfII", 20250102, 1000, 1200, 900, 1100, 12345.0, 700, 0)
        with self.assertRaisesRegex(ValueError, "TDX_SYNTHETIC_CALLER_ASSERTION_REQUIRED"):
            map_synthetic_tdx_record(raw, source_record_id="SYNTHETIC-ROW-0003")


if __name__ == "__main__":
    unittest.main()
