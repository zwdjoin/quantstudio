"""Synthetic-only contracts for evidence scope, admission and TDX mapping."""
from contextlib import redirect_stderr
from copy import deepcopy
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest

from pfrt.datasets.admission import evaluate_dataset, evaluate_matrix, load_matrix, main, validate_matrix
from pfrt.datasets.tdx_mapping import map_synthetic_tdx_record


ROOT = Path(__file__).resolve().parents[3]
MATRIX = ROOT / "docs/architecture/data-sources/M2.2/provider-capability-matrix.json"
EVIDENCE = ROOT / "docs/architecture/data-sources/M2.2/EVIDENCE_REGISTRY.json"
USES = ["read", "retain_local", "normalize_internal", "display_local", "backup_local"]
TEST_PROVIDER = "fixture-provider"
TEST_DATASET = "fixture.daily_bars"


def complete_case():
    """A fully scoped synthetic fixture used to test admission transitions."""
    evidence = []

    def add(evidence_id, level, *, dataset=TEST_DATASET, field=None,
            capability, gate, uses=(), minimum=None, provider=TEST_PROVIDER):
        evidence.append({
            "evidence_id": evidence_id,
            "status": level,
            "evidence_level": level,
            "applicability": [{
                "provider_id": provider, "dataset_id": dataset, "field": field,
                "capability": capability, "gate": gate, "allowed_uses": list(uses),
                "minimum_evidence_level": minimum or level,
                "effective_from": "2026-01-01", "effective_until": None,
            }],
        })
        return evidence_id

    provider_use_evidence = add("E_PROVIDER_USE", "VERIFIED_PROVIDER_SPECIFIC", dataset=None,
                               capability="source_usage", gate="provider_authorization",
                               uses=USES)
    provider = {
        "provider_id": TEST_PROVIDER,
        "allowed_usage": {"status": "VERIFIED_PROVIDER_SPECIFIC", "values": USES,
                          "evidence_ids": [provider_use_evidence]},
        "datasets": [],
    }
    gates = {}
    for name in ("source_identity", "instrument_mapping", "raw_provenance", "calendar",
                 "field_semantics", "units_precision", "revision_handling", "pit_availability",
                 "quality_rules", "local_real_acceptance_plan"):
        evidence_id = add("E_GATE_" + name, "VERIFIED_PROVIDER_SPECIFIC",
                          capability=name, gate=name)
        gates[name] = {"status": "VERIFIED_PROVIDER_SPECIFIC", "evidence_ids": [evidence_id]}
    auth_evidence = add("E_DATASET_AUTH", "VERIFIED_PROVIDER_SPECIFIC",
                        capability="source_authorization", gate="source_authorization", uses=USES)
    gates["source_authorization"] = {
        "status": "VERIFIED_PROVIDER_SPECIFIC", "evidence_ids": [auth_evidence], "allowed_uses": USES,
    }
    e2e_evidence = add("E_SYNTHETIC_E2E", "INTERNAL_TESTED",
                       capability="synthetic_e2e", gate="synthetic_e2e", minimum="INTERNAL_TESTED")
    gates["synthetic_e2e"] = {
        "status": "INTERNAL_TESTED", "evidence_ids": [e2e_evidence],
        "test_evidence": {
            "test_records": ["tests.synthetic_pipeline::test_import_publish_query"],
            "test_version": "synthetic-admission-v1", "test_result": "PASS",
            "scope": {"provider_id": TEST_PROVIDER, "dataset_id": TEST_DATASET,
                      "capability": "synthetic_e2e", "gate": "synthetic_e2e", "fields": ["open"]},
        },
    }
    field_refs = []
    for component, capability in (("semantic_status", "field_semantics"),
                                  ("unit_status", "field_units"),
                                  ("precision_status", "field_precision"),
                                  ("pit_status", "field_pit")):
        field_refs.append(add("E_FIELD_" + component, "VERIFIED_PROVIDER_SPECIFIC",
                              field="open", capability=capability, gate=None))
    dataset = {"dataset_id": TEST_DATASET, "required_uses": list(USES),
               "required_fields": ["open"], "gates": gates,
               "fields": {"open": {"semantic_status": "VERIFIED_PROVIDER_SPECIFIC",
                                    "unit_status": "VERIFIED_PROVIDER_SPECIFIC",
                                    "precision_status": "VERIFIED_PROVIDER_SPECIFIC",
                                    "pit_status": "VERIFIED_PROVIDER_SPECIFIC",
                                    "evidence_ids": field_refs}}}
    provider["datasets"] = [dataset]
    return provider, dataset, {"schema_version": 2, "evidence": evidence}


class AdmissionContracts(unittest.TestCase):
    def test_current_provider_matrix_is_valid_and_fail_closed(self):
        matrix = load_matrix(MATRIX)
        registry = json.loads(EVIDENCE.read_text())
        evidence_ids = {item["evidence_id"] for item in registry["evidence"]}
        refs = set()
        results = evaluate_matrix(matrix, registry, evaluation_date="2026-12-22")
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
        registry = json.loads(EVIDENCE.read_text())
        tdx = next(p for p in matrix["providers"] if p["provider_id"] == "tdx-local")
        result = evaluate_dataset(tdx, tdx["datasets"][0], registry, evaluation_date="2026-12-22")
        self.assertEqual(result.status, "NOT_ADMITTED")
        self.assertEqual(result.publishable_fields, ())
        self.assertEqual(result.strict_pit_fields, ())
        self.assertIn("source_authorization", result.blockers)

    def test_tushare_amount_unit_evidence_is_provider_scoped_and_not_tdx(self):
        matrix = load_matrix(MATRIX)
        registry = json.loads(EVIDENCE.read_text())
        tushare = next(p for p in matrix["providers"] if p["provider_id"] == "tushare-pro")
        tdx = next(p for p in matrix["providers"] if p["provider_id"] == "tdx-local")
        tushare_fields = tushare["datasets"][0]["fields"]
        tdx_fields = tdx["datasets"][0]["fields"]
        evidence = next(item for item in registry["evidence"]
                        if item["evidence_id"] == "M24.TUSHARE.DAILY.DOC")

        self.assertEqual(tushare_fields["amount"]["unit_status"], "VERIFIED_PROVIDER_SPECIFIC")
        self.assertEqual(tushare_fields["amount"]["raw_unit"],
                         "thousand CNY (Tushare Pro daily endpoint label only)")
        self.assertEqual(tdx_fields["amount"]["unit_status"], "UNKNOWN")
        self.assertEqual(tdx_fields["volume"]["unit_status"], "UNKNOWN")
        self.assertIn("does not establish TDX .day units", evidence["scope"])

    def test_conditional_admission_excludes_unknown_fields_and_global_unknown_pit(self):
        provider, dataset, registry = complete_case()
        dataset["fields"]["volume"] = {
            "semantic_status": "VERIFIED_PROVIDER_SPECIFIC", "unit_status": "UNKNOWN",
            "precision_status": "VERIFIED_PROVIDER_SPECIFIC", "pit_status": "VERIFIED_PROVIDER_SPECIFIC",
            "evidence_ids": [],
        }
        dataset["required_fields"].append("volume")
        dataset["gates"]["synthetic_e2e"]["test_evidence"]["scope"]["fields"].append("volume")
        dataset["gates"]["pit_availability"] = {"status": "PENDING", "evidence_ids": []}
        result = evaluate_dataset(provider, dataset, registry, evaluation_date="2026-12-22")
        self.assertEqual(result.status, "CONDITIONALLY_ADMITTED")
        self.assertEqual(result.publishable_fields, ("open",))
        self.assertEqual(result.strict_pit_fields, ())
        self.assertIn("field_not_publishable:volume", result.blockers)

    def test_fully_verified_fixture_can_be_admitted(self):
        provider, dataset, registry = complete_case()
        result = evaluate_dataset(provider, dataset, registry, evaluation_date="2026-12-22")
        self.assertEqual(result.status, "ADMITTED")
        self.assertEqual(result.publishable_fields, ("open",))
        self.assertEqual(result.strict_pit_fields, ("open",))

    def test_help_portal_evidence_cannot_support_production_authorization(self):
        provider, dataset, registry = complete_case()
        help_evidence = {
            "evidence_id": "HELP_PORTAL", "status": "VERIFIED_PUBLIC", "evidence_level": "VERIFIED_PUBLIC",
            "applicability": [{"provider_id": TEST_PROVIDER, "dataset_id": TEST_DATASET,
                               "field": None, "capability": "source_identity", "gate": "source_identity",
                               "allowed_uses": [], "minimum_evidence_level": "VERIFIED_PUBLIC",
                               "effective_from": "2026-01-01", "effective_until": None}],
        }
        registry["evidence"].append(help_evidence)
        provider["allowed_usage"]["evidence_ids"] = ["HELP_PORTAL"]
        dataset["gates"]["source_authorization"]["evidence_ids"] = ["HELP_PORTAL"]
        result = evaluate_dataset(provider, dataset, registry, evaluation_date="2026-12-22")
        self.assertEqual(result.status, "NOT_ADMITTED")
        self.assertEqual(result.publishable_fields, ())
        self.assertEqual(result.strict_pit_fields, ())

    def test_cross_provider_evidence_reuse_is_rejected(self):
        provider, dataset, registry = complete_case()
        auth = next(item for item in registry["evidence"] if item["evidence_id"] == "E_DATASET_AUTH")
        auth["applicability"][0]["provider_id"] = "another-provider"
        result = evaluate_dataset(provider, dataset, registry, evaluation_date="2026-12-22")
        self.assertEqual(result.status, "NOT_ADMITTED")
        self.assertEqual(result.publishable_fields, ())

    def test_evidence_below_minimum_level_is_rejected(self):
        provider, dataset, registry = complete_case()
        auth = next(item for item in registry["evidence"] if item["evidence_id"] == "E_DATASET_AUTH")
        auth["status"] = auth["evidence_level"] = "VERIFIED_PUBLIC"
        result = evaluate_dataset(provider, dataset, registry, evaluation_date="2026-12-22")
        self.assertEqual(result.status, "NOT_ADMITTED")
        self.assertEqual(result.publishable_fields, ())

    def test_missing_core_gate_evidence_blocks_all_publication(self):
        provider, dataset, registry = complete_case()
        dataset["gates"]["source_identity"]["evidence_ids"] = []
        result = evaluate_dataset(provider, dataset, registry, evaluation_date="2026-12-22")
        self.assertEqual(result.status, "NOT_ADMITTED")
        self.assertEqual(result.publishable_fields, ())
        self.assertEqual(result.strict_pit_fields, ())
        self.assertIn("evidence_scope_invalid:source_identity", result.blockers)

    def test_invalid_pit_scope_never_emits_strict_pit_fields(self):
        provider, dataset, registry = complete_case()
        gate = next(item for item in registry["evidence"] if item["evidence_id"] == "E_GATE_pit_availability")
        gate["applicability"][0]["effective_until"] = "2026-12-21"
        result = evaluate_dataset(provider, dataset, registry, evaluation_date="2026-12-22")
        self.assertEqual(result.publishable_fields, ("open",))
        self.assertEqual(result.strict_pit_fields, ())
        self.assertIn("field_not_pit_ready:open", result.blockers)

    def test_allowed_uses_dictionary_is_rejected(self):
        provider, dataset, registry = complete_case()
        dataset["gates"]["source_authorization"]["allowed_uses"] = {"read": True}
        with self.assertRaisesRegex(ValueError, "CAPABILITY_STRING_ARRAY"):
            evaluate_dataset(provider, dataset, registry)

    def test_allowed_uses_null_is_rejected(self):
        provider, dataset, registry = complete_case()
        dataset["gates"]["source_authorization"]["allowed_uses"] = None
        with self.assertRaisesRegex(ValueError, "CAPABILITY_STRING_ARRAY"):
            evaluate_dataset(provider, dataset, registry)

    def test_unknown_allowed_use_is_rejected(self):
        provider, dataset, registry = complete_case()
        dataset["gates"]["source_authorization"]["allowed_uses"] = ["read", "all_data_everywhere"]
        with self.assertRaisesRegex(ValueError, "CAPABILITY_UNKNOWN_VALUE"):
            evaluate_dataset(provider, dataset, registry)

    def test_provider_ceiling_and_dataset_grant_conflict_blocks_admission(self):
        provider, dataset, registry = complete_case()
        provider["allowed_usage"]["values"] = ["read", "display_local"]
        provider_claim = next(item for item in registry["evidence"] if item["evidence_id"] == "E_PROVIDER_USE")
        provider_claim["applicability"][0]["allowed_uses"] = ["read", "display_local"]
        result = evaluate_dataset(provider, dataset, registry, evaluation_date="2026-12-22")
        self.assertEqual(result.status, "NOT_ADMITTED")
        self.assertEqual(result.publishable_fields, ())
        self.assertIn("authorization_scope_conflict", result.blockers)

    def test_provider_and_dataset_grants_must_cover_all_required_uses(self):
        provider, dataset, registry = complete_case()
        short = ["read", "display_local"]
        provider["allowed_usage"]["values"] = short
        provider_claim = next(item for item in registry["evidence"] if item["evidence_id"] == "E_PROVIDER_USE")
        provider_claim["applicability"][0]["allowed_uses"] = short
        dataset["gates"]["source_authorization"]["allowed_uses"] = short
        dataset_claim = next(item for item in registry["evidence"] if item["evidence_id"] == "E_DATASET_AUTH")
        dataset_claim["applicability"][0]["allowed_uses"] = short
        result = evaluate_dataset(provider, dataset, registry, evaluation_date="2026-12-22")
        self.assertEqual(result.status, "NOT_ADMITTED")
        self.assertEqual(result.publishable_fields, ())
        self.assertIn("source_authorization", result.blockers)

    def test_synthetic_e2e_requires_test_record_version_result_and_scope(self):
        provider, dataset, registry = complete_case()
        del dataset["gates"]["synthetic_e2e"]["test_evidence"]["test_records"]
        with self.assertRaisesRegex(ValueError, "SYNTHETIC_E2E_TEST_RECORDS_REQUIRED"):
            evaluate_dataset(provider, dataset, registry)

    def test_matrix_and_dataset_entrypoints_are_identical(self):
        provider, dataset, registry = complete_case()
        dataset["gates"]["pit_availability"]["evidence_ids"] = ["WRONG_SCOPE"]
        matrix_result = evaluate_matrix({"schema_version": 1, "providers": [provider]}, registry,
                                        evaluation_date="2026-12-22")[0]
        dataset_result = evaluate_dataset(provider, dataset, registry, evaluation_date="2026-12-22")
        self.assertEqual(matrix_result, dataset_result)
        self.assertEqual(dataset_result.strict_pit_fields, ())

    def test_invalid_core_evidence_never_returns_publishable_fields(self):
        provider, dataset, registry = complete_case()
        dataset["gates"]["raw_provenance"]["evidence_ids"] = ["UNKNOWN_ID"]
        result = evaluate_dataset(provider, dataset, registry, evaluation_date="2026-12-22")
        self.assertEqual(result.status, "NOT_ADMITTED")
        self.assertEqual(result.publishable_fields, ())
        self.assertEqual(result.strict_pit_fields, ())

    def test_expired_evidence_scope_does_not_support_claim(self):
        provider, dataset, registry = complete_case()
        claim = next(item for item in registry["evidence"] if item["evidence_id"] == "E_GATE_source_identity")
        claim["applicability"][0]["effective_until"] = "2026-12-21"
        result = evaluate_dataset(provider, dataset, registry, evaluation_date="2026-12-22")
        self.assertEqual(result.status, "NOT_ADMITTED")
        self.assertEqual(result.publishable_fields, ())

    def test_dataset_field_capability_gate_and_usage_scope_are_all_enforced(self):
        changes = (
            ("dataset_id", "other.dataset"),
            ("capability", "raw_provenance"),
            ("gate", "raw_provenance"),
            ("allowed_uses", ["read"]),
            ("effective_from", "2027-01-01"),
        )
        for key, value in changes:
            with self.subTest(scope_key=key):
                provider, dataset, registry = complete_case()
                item = next(x for x in registry["evidence"] if x["evidence_id"] == "E_GATE_source_identity")
                item["applicability"][0][key] = value
                result = evaluate_dataset(provider, dataset, registry, evaluation_date="2026-12-22")
                self.assertEqual(result.status, "NOT_ADMITTED")
                self.assertEqual(result.publishable_fields, ())

        provider, dataset, registry = complete_case()
        item = next(x for x in registry["evidence"] if x["evidence_id"] == "E_FIELD_semantic_status")
        item["applicability"][0]["field"] = "close"
        result = evaluate_dataset(provider, dataset, registry, evaluation_date="2026-12-22")
        self.assertEqual(result.status, "NOT_ADMITTED")
        self.assertEqual(result.publishable_fields, ())

    def test_provider_allowed_usage_requires_explicit_string_array(self):
        for invalid in ({"read": True}, None, ["read", 7], ["unknown_usage"]):
            with self.subTest(value=invalid):
                provider, dataset, registry = complete_case()
                provider["allowed_usage"]["values"] = invalid
                with self.assertRaises(ValueError):
                    evaluate_dataset(provider, dataset, registry)

    def test_synthetic_e2e_evidence_scope_is_checked(self):
        provider, dataset, registry = complete_case()
        item = next(x for x in registry["evidence"] if x["evidence_id"] == "E_SYNTHETIC_E2E")
        item["applicability"][0]["dataset_id"] = "other.dataset"
        result = evaluate_dataset(provider, dataset, registry, evaluation_date="2026-12-22")
        self.assertIn("synthetic_e2e_evidence_scope_invalid", result.blockers)

    def test_cli_returns_stable_redacted_error_and_nonzero_status(self):
        with tempfile.TemporaryDirectory() as temp:
            private_path = str(Path(temp) / "private-local-provider-matrix.json")
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                result = main([private_path])
        self.assertEqual(result, 2)
        self.assertEqual(stderr.getvalue(), "ADMISSION_VALIDATION_FAILED\n")
        self.assertNotIn(private_path, stderr.getvalue())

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
