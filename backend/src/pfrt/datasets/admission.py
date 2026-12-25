"""Fail-closed provider capability and first-Adapter admission evaluation."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
from typing import Any


STATUSES = {
    "VERIFIED_OFFICIAL", "VERIFIED_PROVIDER_SPECIFIC", "VERIFIED_PUBLIC",
    "INTERNAL_TESTED", "PENDING", "UNKNOWN", "NOT_SUPPORTED",
}
EVIDENCE_LEVELS = {
    "INTERNAL_TESTED": 1,
    "VERIFIED_PUBLIC": 2,
    "VERIFIED_PROVIDER_SPECIFIC": 3,
    "VERIFIED_OFFICIAL": 4,
}
EVIDENCE_STATUSES = set(EVIDENCE_LEVELS) - {"INTERNAL_TESTED"}
ADMISSION_STATES = {"ADMITTED", "CONDITIONALLY_ADMITTED", "NOT_ADMITTED"}
USAGE_ENUM = {
    "read", "retain_local", "normalize_internal", "display_local", "backup_local",
    "research_interface_access", "software_use_under_mit_code_license",
}
REQUIRED_USES = {"read", "retain_local", "normalize_internal", "display_local", "backup_local"}
CORE_GATES = ("source_identity", "source_authorization", "instrument_mapping", "raw_provenance")
ALL_GATES = CORE_GATES + (
    "calendar", "field_semantics", "units_precision", "revision_handling",
    "pit_availability", "quality_rules", "synthetic_e2e", "local_real_acceptance_plan",
)
FIELD_COMPONENTS = {
    "semantic_status": "field_semantics",
    "unit_status": "field_units",
    "precision_status": "field_precision",
    "pit_status": "field_pit",
}
_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


@dataclass(frozen=True)
class AdmissionResult:
    provider_id: str
    dataset_id: str
    status: str
    blockers: tuple[str, ...]
    conditionally_admitted_fields: tuple[str, ...]
    publishable_fields: tuple[str, ...]
    strict_pit_fields: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "dataset_id": self.dataset_id,
            "status": self.status,
            "blockers": list(self.blockers),
            "conditionally_admitted_fields": list(self.conditionally_admitted_fields),
            "publishable_fields": list(self.publishable_fields),
            "strict_pit_fields": list(self.strict_pit_fields),
        }


def _status(value: Any, label: str) -> str:
    if not isinstance(value, str) or value not in STATUSES:
        raise ValueError(f"CAPABILITY_STATUS:{label}")
    return value


def _string_array(value: Any, label: str, vocabulary: set[str]) -> list[str]:
    if type(value) is not list or any(type(item) is not str for item in value):
        raise ValueError(f"CAPABILITY_STRING_ARRAY:{label}")
    if len(value) != len(set(value)):
        raise ValueError(f"CAPABILITY_DUPLICATE_VALUE:{label}")
    if set(value) - vocabulary:
        raise ValueError(f"CAPABILITY_UNKNOWN_VALUE:{label}")
    return value


def _date(value: Any, label: str, *, nullable: bool = False) -> date | None:
    if nullable and value is None:
        return None
    if type(value) is not str or not _DATE.fullmatch(value):
        raise ValueError(f"EVIDENCE_DATE:{label}")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"EVIDENCE_DATE:{label}") from None


def _registry_map(evidence_registry: Any) -> dict[str, dict[str, Any]]:
    if (not isinstance(evidence_registry, dict) or evidence_registry.get("schema_version") != 2
            or not isinstance(evidence_registry.get("evidence"), list)):
        raise ValueError("EVIDENCE_REGISTRY_SCHEMA")
    result = {}
    for item in evidence_registry["evidence"]:
        if not isinstance(item, dict) or type(item.get("evidence_id")) is not str or not item["evidence_id"]:
            raise ValueError("EVIDENCE_REGISTRY_ENTRY")
        evidence_id = item["evidence_id"]
        if evidence_id in result:
            raise ValueError("EVIDENCE_REGISTRY_DUPLICATE")
        level = item.get("evidence_level")
        if type(level) is not str or level not in EVIDENCE_LEVELS or item.get("status") != level:
            raise ValueError(f"EVIDENCE_LEVEL_INVALID:{evidence_id}")
        applicability = item.get("applicability")
        if type(applicability) is not list:
            raise ValueError(f"EVIDENCE_SCOPE_REQUIRED:{evidence_id}")
        seen_scopes = set()
        for scope in applicability:
            if not isinstance(scope, dict):
                raise ValueError(f"EVIDENCE_SCOPE_INVALID:{evidence_id}")
            for key in ("provider_id", "capability"):
                if type(scope.get(key)) is not str or not scope[key]:
                    raise ValueError(f"EVIDENCE_SCOPE_INVALID:{evidence_id}")
            for key in ("dataset_id", "field", "gate"):
                if scope.get(key) is not None and (type(scope[key]) is not str or not scope[key]):
                    raise ValueError(f"EVIDENCE_SCOPE_INVALID:{evidence_id}")
            _string_array(scope.get("allowed_uses"), f"{evidence_id}.allowed_uses", USAGE_ENUM)
            minimum = scope.get("minimum_evidence_level")
            if type(minimum) is not str or minimum not in EVIDENCE_LEVELS:
                raise ValueError(f"EVIDENCE_SCOPE_LEVEL:{evidence_id}")
            scope_key = (scope["provider_id"], scope.get("dataset_id"), scope.get("field"),
                         scope["capability"], scope.get("gate"), tuple(scope["allowed_uses"]))
            if scope_key in seen_scopes:
                raise ValueError(f"EVIDENCE_SCOPE_DUPLICATE:{evidence_id}")
            seen_scopes.add(scope_key)
            start = _date(scope.get("effective_from"), f"{evidence_id}.effective_from")
            end = _date(scope.get("effective_until"), f"{evidence_id}.effective_until", nullable=True)
            if end is not None and end < start:
                raise ValueError(f"EVIDENCE_SCOPE_RANGE:{evidence_id}")
        result[evidence_id] = item
    return result


def _validate_synthetic_e2e(gate: dict[str, Any], provider_id: str,
                            dataset: dict[str, Any]) -> None:
    metadata = gate.get("test_evidence")
    if not isinstance(metadata, dict):
        raise ValueError("SYNTHETIC_E2E_EVIDENCE_REQUIRED")
    records = metadata.get("test_records")
    if type(records) is not list or not records or any(type(record) is not str or not record for record in records):
        raise ValueError("SYNTHETIC_E2E_TEST_RECORDS_REQUIRED")
    if type(metadata.get("test_version")) is not str or not metadata["test_version"]:
        raise ValueError("SYNTHETIC_E2E_TEST_VERSION_REQUIRED")
    if metadata.get("test_result") != "PASS":
        raise ValueError("SYNTHETIC_E2E_TEST_RESULT_INVALID")
    scope = metadata.get("scope")
    if (not isinstance(scope, dict) or scope.get("provider_id") != provider_id
            or scope.get("dataset_id") != dataset["dataset_id"] or scope.get("capability") != "synthetic_e2e"
            or scope.get("gate") != "synthetic_e2e"):
        raise ValueError("SYNTHETIC_E2E_SCOPE_MISMATCH")
    fields = _string_array(scope.get("fields"), "synthetic_e2e.scope.fields", set(dataset.get("fields", {})))
    if not fields or not set(dataset.get("required_fields", [])).issubset(fields):
        raise ValueError("SYNTHETIC_E2E_SCOPE_FIELDS_INCOMPLETE")


def _validate_dataset(provider: dict[str, Any], dataset: dict[str, Any]) -> None:
    if not isinstance(dataset, dict) or type(dataset.get("dataset_id")) is not str or not dataset["dataset_id"]:
        raise ValueError("CAPABILITY_DATASET")
    gates = dataset.get("gates", {})
    if not isinstance(gates, dict):
        raise ValueError("CAPABILITY_GATES")
    required = _string_array(dataset.get("required_uses", sorted(REQUIRED_USES)),
                             f"{dataset['dataset_id']}.required_uses", USAGE_ENUM)
    if not REQUIRED_USES.issubset(required):
        raise ValueError("CAPABILITY_REQUIRED_USE_POLICY")
    provider_id = provider["provider_id"]
    for gate_name, gate in gates.items():
        if type(gate_name) is not str or gate_name not in ALL_GATES or not isinstance(gate, dict):
            raise ValueError("CAPABILITY_GATE_INVALID")
        status = _status(gate.get("status", "PENDING"), gate_name)
        refs = gate.get("evidence_ids", [])
        _string_array(refs, f"{gate_name}.evidence_ids", set(refs) if type(refs) is list and all(type(x) is str for x in refs) else set())
        if gate_name == "source_authorization" and "allowed_uses" in gate:
            _string_array(gate["allowed_uses"], "source_authorization.allowed_uses", USAGE_ENUM)
        if gate_name == "synthetic_e2e" and status == "INTERNAL_TESTED":
            _validate_synthetic_e2e(gate, provider_id, dataset)
    fields = dataset.get("fields", {})
    if not isinstance(fields, dict):
        raise ValueError("CAPABILITY_FIELDS")
    for field_name, field in fields.items():
        if type(field_name) is not str or not field_name or not isinstance(field, dict):
            raise ValueError("CAPABILITY_FIELD")
        for component in FIELD_COMPONENTS:
            status = _status(field.get(component, "UNKNOWN"), f"{field_name}.{component}")
        refs = field.get("evidence_ids", [])
        _string_array(refs, f"{field_name}.evidence_ids", set(refs) if type(refs) is list and all(type(x) is str for x in refs) else set())
    if "required_fields" in dataset:
        _string_array(dataset["required_fields"], "required_fields", set(fields))


def validate_matrix(matrix: Any, evidence_registry: Any | None = None) -> dict[str, Any]:
    if not isinstance(matrix, dict) or matrix.get("schema_version") != 1:
        raise ValueError("CAPABILITY_SCHEMA_VERSION")
    if evidence_registry is not None:
        _registry_map(evidence_registry)
    providers = matrix.get("providers")
    if type(providers) is not list:
        raise ValueError("CAPABILITY_PROVIDERS")
    seen = set()
    for provider in providers:
        if not isinstance(provider, dict) or type(provider.get("provider_id")) is not str or not provider["provider_id"]:
            raise ValueError("CAPABILITY_PROVIDER")
        provider_id = provider["provider_id"]
        if provider_id in seen:
            raise ValueError("CAPABILITY_PROVIDER_DUPLICATE")
        seen.add(provider_id)
        for key in ("official_status", "license_status", "unit_status", "pit_status",
                    "revision_support", "availability"):
            if key in provider:
                _status(provider[key], f"{provider_id}.{key}")
        if "adapter_readiness" in provider and (type(provider["adapter_readiness"]) is not str
                                                  or provider["adapter_readiness"] not in ADMISSION_STATES):
            raise ValueError("CAPABILITY_ADMISSION_STATE")
        allowed_usage = provider.get("allowed_usage")
        if not isinstance(allowed_usage, dict):
            raise ValueError("PROVIDER_ALLOWED_USAGE_REQUIRED")
        usage_status = _status(allowed_usage.get("status", "PENDING"), "provider.allowed_usage")
        values = _string_array(allowed_usage.get("values"), "provider.allowed_usage.values", USAGE_ENUM)
        refs = _string_array(allowed_usage.get("evidence_ids", []), "provider.allowed_usage.evidence_ids",
                             set(allowed_usage.get("evidence_ids", [])) if type(allowed_usage.get("evidence_ids", [])) is list and all(type(x) is str for x in allowed_usage.get("evidence_ids", [])) else set())
        for key in ("market_coverage", "asset_type_coverage", "dataset_coverage",
                    "history_start", "update_frequency", "field_coverage"):
            value = provider.get(key)
            if isinstance(value, dict) and "status" in value:
                _status(value["status"], f"{provider_id}.{key}")
        datasets = provider.get("datasets")
        if type(datasets) is not list:
            raise ValueError("CAPABILITY_DATASETS")
        dataset_ids = set()
        for dataset in datasets:
            _validate_dataset(provider, dataset)
            dataset_id = dataset["dataset_id"]
            if dataset_id in dataset_ids:
                raise ValueError("CAPABILITY_DATASET_DUPLICATE")
            dataset_ids.add(dataset_id)
    return matrix


def _supports(registry: dict[str, dict[str, Any]], evidence_ids: Any, *,
              provider_id: str, dataset_id: str | None, field: str | None,
              capability: str, gate: str | None, allowed_uses: list[str],
              minimum_level: str, evaluation_date: date) -> bool:
    if type(evidence_ids) is not list or not evidence_ids:
        return False
    target_rank = EVIDENCE_LEVELS.get(minimum_level, 999)
    for evidence_id in evidence_ids:
        evidence = registry.get(evidence_id)
        if evidence is None:
            continue
        level = evidence.get("evidence_level")
        if EVIDENCE_LEVELS.get(level, 0) < target_rank:
            continue
        for scope in evidence.get("applicability", []):
            if (scope["provider_id"] != provider_id or scope.get("dataset_id") != dataset_id
                    or scope.get("field") != field or scope["capability"] != capability
                    or scope.get("gate") != gate):
                continue
            start = date.fromisoformat(scope["effective_from"])
            end = date.fromisoformat(scope["effective_until"]) if scope.get("effective_until") else None
            if evaluation_date < start or (end is not None and evaluation_date > end):
                continue
            if EVIDENCE_LEVELS[level] < EVIDENCE_LEVELS[scope["minimum_evidence_level"]]:
                continue
            if ((allowed_uses and set(allowed_uses).issubset(scope["allowed_uses"]))
                    or (not allowed_uses and not scope["allowed_uses"])):
                return True
    return False


def _gate_supported(provider_id: str, dataset: dict[str, Any], gate_name: str,
                    registry: dict[str, dict[str, Any]], evaluation_date: date,
                    allowed_uses: list[str] | None = None) -> bool:
    gate = dataset.get("gates", {}).get(gate_name, {})
    status = gate.get("status", "PENDING") if isinstance(gate, dict) else "PENDING"
    if status not in EVIDENCE_STATUSES:
        return False
    required_uses = allowed_uses or []
    if not required_uses:
        return _supports(registry, gate.get("evidence_ids"), provider_id=provider_id,
                         dataset_id=dataset["dataset_id"], field=None,
                         capability=gate_name, gate=gate_name, allowed_uses=[],
                         minimum_level=status, evaluation_date=evaluation_date)
    return all(_supports(registry, gate.get("evidence_ids"), provider_id=provider_id,
                         dataset_id=dataset["dataset_id"], field=None,
                         capability=gate_name, gate=gate_name,
                         allowed_uses=[usage], minimum_level=status,
                         evaluation_date=evaluation_date)
               for usage in required_uses)


def _provider_usage(provider: dict[str, Any], registry: dict[str, dict[str, Any]],
                    evaluation_date: date) -> list[str]:
    policy = provider["allowed_usage"]
    status = policy.get("status", "PENDING")
    values = policy.get("values", [])
    if status not in EVIDENCE_STATUSES or not values:
        return []
    return [usage for usage in values if _supports(
        registry, policy.get("evidence_ids"), provider_id=provider["provider_id"],
        dataset_id=None, field=None, capability="source_usage",
        gate="provider_authorization", allowed_uses=[usage],
        minimum_level=status, evaluation_date=evaluation_date)]


def _evaluate_dataset(provider: dict[str, Any], dataset: dict[str, Any],
                      registry: dict[str, dict[str, Any]], evaluation_date: date) -> AdmissionResult:
    provider_id, dataset_id = provider["provider_id"], dataset["dataset_id"]
    gates = dataset.get("gates", {})
    blockers = []
    provider_uses = _provider_usage(provider, registry, evaluation_date)
    auth_gate = gates.get("source_authorization", {})
    dataset_uses = auth_gate.get("allowed_uses", []) if isinstance(auth_gate, dict) else []
    auth_supported = _gate_supported(provider_id, dataset, "source_authorization", registry,
                                     evaluation_date, dataset_uses)
    required_uses = set(dataset.get("required_uses", sorted(REQUIRED_USES)))
    usage_conflict = bool(dataset_uses) and not set(dataset_uses).issubset(provider_uses)
    required_use_missing = not required_uses.issubset(set(dataset_uses)) or not required_uses.issubset(set(provider_uses))
    if usage_conflict:
        blockers.append("authorization_scope_conflict")
    elif required_use_missing:
        blockers.append("source_authorization")
    for gate_name in ALL_GATES:
        gate = gates.get(gate_name, {"status": "PENDING"})
        status = gate.get("status", "PENDING") if isinstance(gate, dict) else "PENDING"
        if gate_name == "synthetic_e2e" and status == "INTERNAL_TESTED":
            if not _supports(registry, gate.get("evidence_ids"), provider_id=provider_id,
                             dataset_id=dataset_id, field=None, capability="synthetic_e2e",
                             gate="synthetic_e2e", allowed_uses=[],
                             minimum_level="INTERNAL_TESTED", evaluation_date=evaluation_date):
                blockers.append("synthetic_e2e_evidence_scope_invalid")
            continue
        if status in EVIDENCE_STATUSES:
            if not _gate_supported(provider_id, dataset, gate_name, registry, evaluation_date,
                                   dataset_uses if gate_name == "source_authorization" else []):
                blockers.append(f"evidence_scope_invalid:{gate_name}")
        else:
            blockers.append(gate_name)
    if not auth_supported:
        blockers.append("source_authorization")

    publishable, pit_ready = [], []
    global_pit_verified = _gate_supported(provider_id, dataset, "pit_availability", registry, evaluation_date)
    for field_name, field in dataset.get("fields", {}).items():
        component_ok = {}
        for component, capability in FIELD_COMPONENTS.items():
            status = field.get(component, "UNKNOWN")
            component_ok[component] = (
                status in EVIDENCE_STATUSES and _supports(
                    registry, field.get("evidence_ids"), provider_id=provider_id,
                    dataset_id=dataset_id, field=field_name, capability=capability,
                    gate=None, allowed_uses=[], minimum_level=status,
                    evaluation_date=evaluation_date)
            )
        if all(component_ok[x] for x in ("semantic_status", "unit_status", "precision_status")):
            publishable.append(field_name)
            if global_pit_verified and component_ok["pit_status"]:
                pit_ready.append(field_name)
    required_fields = set(dataset.get("required_fields", []))
    for field_name in sorted(required_fields - set(publishable)):
        blockers.append(f"field_not_publishable:{field_name}")
    for field_name in sorted(required_fields - set(pit_ready)):
        blockers.append(f"field_not_pit_ready:{field_name}")

    core_clear = (not usage_conflict and not required_use_missing and auth_supported
                  and all(_gate_supported(provider_id, dataset, gate, registry, evaluation_date,
                                          dataset_uses if gate == "source_authorization" else [])
                          for gate in CORE_GATES))
    if not core_clear:
        publishable = []
        pit_ready = []
    all_required_published = bool(required_fields) and required_fields.issubset(publishable)
    all_required_pit = bool(required_fields) and required_fields.issubset(pit_ready)
    if not blockers and all_required_published and all_required_pit:
        result_status = "ADMITTED"
        conditional = tuple(sorted(required_fields))
    elif core_clear and publishable:
        result_status = "CONDITIONALLY_ADMITTED"
        conditional = tuple(sorted(publishable))
    else:
        result_status = "NOT_ADMITTED"
        conditional = ()
    return AdmissionResult(
        provider_id=provider_id, dataset_id=dataset_id,
        status=result_status, blockers=tuple(sorted(set(blockers))),
        conditionally_admitted_fields=conditional,
        publishable_fields=tuple(sorted(publishable)),
        strict_pit_fields=tuple(sorted(pit_ready)),
    )


def _evaluation_date(value: str | date | None) -> date:
    if value is None:
        return datetime.now(timezone.utc).date()
    if isinstance(value, datetime):
        raise ValueError("EVALUATION_DATE_INVALID")
    if isinstance(value, date):
        return value
    parsed = _date(value, "evaluation_date")
    return parsed


def evaluate_dataset(provider: dict[str, Any], dataset: dict[str, Any],
                     evidence_registry: Any, evaluation_date: str | date | None = None) -> AdmissionResult:
    matrix = {"schema_version": 1, "providers": [{
        "provider_id": provider.get("provider_id") if isinstance(provider, dict) else None,
        "allowed_usage": provider.get("allowed_usage") if isinstance(provider, dict) else None,
        "datasets": [dataset],
    }]}
    validate_matrix(matrix, evidence_registry)
    registry = _registry_map(evidence_registry)
    return _evaluate_dataset(matrix["providers"][0], dataset, registry, _evaluation_date(evaluation_date))


def load_matrix(path: str | Path, evidence_registry_path: str | Path | None = None) -> dict[str, Any]:
    try:
        matrix = json.loads(Path(path).read_text(encoding="utf-8"))
        registry_path = (Path(evidence_registry_path) if evidence_registry_path is not None
                         else Path(path).with_name("EVIDENCE_REGISTRY.json"))
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError):
        raise ValueError("CAPABILITY_OR_EVIDENCE_REGISTRY_UNREADABLE") from None
    return validate_matrix(matrix, registry)


def evaluate_matrix(matrix: dict[str, Any], evidence_registry: Any,
                    evaluation_date: str | date | None = None) -> list[AdmissionResult]:
    if evidence_registry is None:
        raise ValueError("EVIDENCE_REGISTRY_REQUIRED")
    validate_matrix(matrix, evidence_registry)
    registry = _registry_map(evidence_registry)
    evaluated_on = _evaluation_date(evaluation_date)
    return [_evaluate_dataset(provider, dataset, registry, evaluated_on)
            for provider in matrix["providers"] for dataset in provider["datasets"]]


def main(argv: list[str] | None = None) -> int:
    import argparse
    import sys
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", help="path to the public, non-secret capability matrix JSON")
    parser.add_argument("--evidence-registry", help="path to the matching public evidence registry JSON")
    args = parser.parse_args(argv)
    try:
        matrix = load_matrix(args.matrix, args.evidence_registry)
        registry_path = (Path(args.evidence_registry) if args.evidence_registry
                         else Path(args.matrix).with_name("EVIDENCE_REGISTRY.json"))
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        results = [result.as_dict() for result in evaluate_matrix(matrix, registry)]
    except Exception:
        print("ADMISSION_VALIDATION_FAILED", file=sys.stderr)
        return 2
    print(json.dumps({"schema_version": 1, "results": results}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
