"""Fail-closed provider capability and first-Adapter admission evaluation.

This evaluates evidence metadata only. It never downloads, parses or validates
market records, licenses, credentials, or local data directories.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any


STATUSES = {
    "VERIFIED_OFFICIAL", "VERIFIED_PROVIDER_SPECIFIC", "VERIFIED_PUBLIC",
    "INTERNAL_TESTED", "PENDING", "UNKNOWN", "NOT_SUPPORTED",
}
EVIDENCE_STATUSES = {"VERIFIED_OFFICIAL", "VERIFIED_PROVIDER_SPECIFIC", "VERIFIED_PUBLIC"}
ADMISSION_STATES = {"ADMITTED", "CONDITIONALLY_ADMITTED", "NOT_ADMITTED"}
REQUIRED_USES = {"read", "retain_local", "normalize_internal", "display_local", "backup_local"}
CORE_GATES = ("source_identity", "source_authorization", "instrument_mapping", "raw_provenance")
ALL_GATES = CORE_GATES + (
    "calendar", "field_semantics", "units_precision", "revision_handling",
    "pit_availability", "quality_rules", "synthetic_e2e", "local_real_acceptance_plan",
)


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


def _verified(item: dict[str, Any]) -> bool:
    return item.get("status") in EVIDENCE_STATUSES and bool(item.get("evidence_ids"))


def validate_matrix(matrix: Any, evidence_registry: Any | None = None) -> dict[str, Any]:
    if not isinstance(matrix, dict) or matrix.get("schema_version") != 1:
        raise ValueError("CAPABILITY_SCHEMA_VERSION")
    evidence_ids: set[str] | None = None
    if evidence_registry is not None:
        if not isinstance(evidence_registry, dict) or not isinstance(evidence_registry.get("evidence"), list):
            raise ValueError("EVIDENCE_REGISTRY_SCHEMA")
        evidence_ids = set()
        for item in evidence_registry["evidence"]:
            if not isinstance(item, dict) or not isinstance(item.get("evidence_id"), str):
                raise ValueError("EVIDENCE_REGISTRY_ENTRY")
            if item["evidence_id"] in evidence_ids:
                raise ValueError("EVIDENCE_REGISTRY_DUPLICATE")
            evidence_ids.add(item["evidence_id"])

    providers = matrix.get("providers")
    if not isinstance(providers, list):
        raise ValueError("CAPABILITY_PROVIDERS")
    seen = set()
    for provider in providers:
        if not isinstance(provider, dict) or not isinstance(provider.get("provider_id"), str):
            raise ValueError("CAPABILITY_PROVIDER")
        if provider["provider_id"] in seen:
            raise ValueError("CAPABILITY_PROVIDER_DUPLICATE")
        seen.add(provider["provider_id"])
        for key in ("official_status", "license_status", "unit_status", "pit_status",
                    "revision_support", "availability"):
            if key in provider:
                _status(provider[key], f"{provider['provider_id']}.{key}")
        if "adapter_readiness" in provider and provider["adapter_readiness"] not in ADMISSION_STATES:
            raise ValueError(f"CAPABILITY_ADMISSION_STATE:{provider['provider_id']}")
        allowed_usage = provider.get("allowed_usage")
        if isinstance(allowed_usage, dict) and "status" in allowed_usage:
            _status(allowed_usage["status"], f"{provider['provider_id']}.allowed_usage")
        for key in ("market_coverage", "asset_type_coverage", "dataset_coverage",
                    "history_start", "update_frequency", "field_coverage"):
            value = provider.get(key)
            if isinstance(value, dict) and "status" in value:
                _status(value["status"], f"{provider['provider_id']}.{key}")
        datasets = provider.get("datasets")
        if not isinstance(datasets, list):
            raise ValueError("CAPABILITY_DATASETS")
        dataset_ids = set()
        for dataset in datasets:
            if not isinstance(dataset, dict) or not isinstance(dataset.get("dataset_id"), str):
                raise ValueError("CAPABILITY_DATASET")
            if dataset["dataset_id"] in dataset_ids:
                raise ValueError("CAPABILITY_DATASET_DUPLICATE")
            dataset_ids.add(dataset["dataset_id"])
            if not isinstance(dataset.get("gates", {}), dict):
                raise ValueError("CAPABILITY_GATES")
            required_uses = dataset.get("required_uses", sorted(REQUIRED_USES))
            if (not isinstance(required_uses, list)
                    or any(not isinstance(use, str) for use in required_uses)):
                raise ValueError("CAPABILITY_REQUIRED_USES")
            for gate in ALL_GATES:
                item = dataset.get("gates", {}).get(gate, {"status": "PENDING"})
                if not isinstance(item, dict):
                    raise ValueError(f"CAPABILITY_GATE:{gate}")
                _status(item.get("status", "PENDING"), gate)
                if item.get("status") in EVIDENCE_STATUSES:
                    refs = item.get("evidence_ids")
                    if not isinstance(refs, list) or not refs or any(not isinstance(ref, str) for ref in refs):
                        raise ValueError(f"CAPABILITY_EVIDENCE_REQUIRED:{gate}")
                    if evidence_ids is not None and set(refs) - evidence_ids:
                        raise ValueError(f"CAPABILITY_EVIDENCE_UNKNOWN:{gate}")
            fields = dataset.get("fields", {})
            if not isinstance(fields, dict):
                raise ValueError("CAPABILITY_FIELDS")
            for field_name, field in fields.items():
                if not isinstance(field_name, str) or not isinstance(field, dict):
                    raise ValueError("CAPABILITY_FIELD")
                for component in ("semantic_status", "unit_status", "precision_status", "pit_status"):
                    _status(field.get(component, "UNKNOWN"), f"{field_name}.{component}")
                statuses = (field.get(k, "UNKNOWN") for k in
                            ("semantic_status", "unit_status", "precision_status", "pit_status"))
                if any(x in EVIDENCE_STATUSES for x in statuses):
                    refs = field.get("evidence_ids")
                    if not isinstance(refs, list) or not refs or any(not isinstance(ref, str) for ref in refs):
                        raise ValueError(f"CAPABILITY_FIELD_EVIDENCE_REQUIRED:{field_name}")
                    if evidence_ids is not None and set(refs) - evidence_ids:
                        raise ValueError(f"CAPABILITY_FIELD_EVIDENCE_UNKNOWN:{field_name}")
            if "required_fields" in dataset and (
                    not isinstance(dataset["required_fields"], list)
                    or any(not isinstance(name, str) for name in dataset["required_fields"])):
                raise ValueError("CAPABILITY_REQUIRED_FIELDS")
    return matrix


def evaluate_dataset(provider: dict[str, Any], dataset: dict[str, Any],
                     evidence_ids: set[str] | None = None) -> AdmissionResult:
    gates = dataset.get("gates", {})
    blockers = []
    for gate_name in ALL_GATES:
        gate = gates.get(gate_name, {"status": "PENDING"})
        if not isinstance(gate, dict):
            blockers.append(gate_name)
            continue
        status = gate.get("status", "PENDING")
        if status not in EVIDENCE_STATUSES and not (gate_name == "synthetic_e2e" and status == "INTERNAL_TESTED"):
            blockers.append(gate_name)
        elif status in EVIDENCE_STATUSES:
            refs = gate.get("evidence_ids") if isinstance(gate, dict) else None
            if evidence_ids is None or not isinstance(refs, list) or not refs or set(refs) - evidence_ids:
                blockers.append(f"evidence_unresolved:{gate_name}")
    required_uses = set(dataset.get("required_uses", sorted(REQUIRED_USES)))
    license_item = gates.get("source_authorization", {})
    allowed_uses = set(license_item.get("allowed_uses", ())) if isinstance(license_item, dict) else set()
    if not REQUIRED_USES.issubset(required_uses):
        raise ValueError("CAPABILITY_REQUIRED_USE_POLICY")
    if not required_uses.issubset(allowed_uses):
        if "source_authorization" not in blockers:
            blockers.append("source_authorization")

    publishable = []
    pit_ready = []
    global_pit_verified = gates.get("pit_availability", {}).get("status") in EVIDENCE_STATUSES
    for field_name, field in dataset.get("fields", {}).items():
        field_refs = field.get("evidence_ids", [])
        resolved_field = (evidence_ids is not None and isinstance(field_refs, list)
                          and bool(field_refs) and not set(field_refs) - evidence_ids)
        if resolved_field and all(field.get(k) in EVIDENCE_STATUSES for k in
               ("semantic_status", "unit_status", "precision_status")):
            publishable.append(field_name)
            if global_pit_verified and field.get("pit_status") in EVIDENCE_STATUSES:
                pit_ready.append(field_name)

    core_clear = all(
        gates.get(name, {}).get("status") in EVIDENCE_STATUSES
        for name in CORE_GATES
    ) and required_uses.issubset(allowed_uses)
    all_fields = set(dataset.get("required_fields", ()))
    for field_name in sorted(all_fields - set(publishable)):
        blockers.append(f"field_not_publishable:{field_name}")
    for field_name in sorted(all_fields - set(pit_ready)):
        blockers.append(f"field_not_pit_ready:{field_name}")
    full = (not blockers and all_fields and all_fields.issubset(publishable)
            and all_fields.issubset(pit_ready))
    if full:
        result_status = "ADMITTED"
        conditional = tuple(sorted(all_fields))
    elif core_clear and publishable:
        result_status = "CONDITIONALLY_ADMITTED"
        conditional = tuple(sorted(publishable))
    else:
        result_status = "NOT_ADMITTED"
        conditional = ()
        publishable = []
        pit_ready = []
    return AdmissionResult(
        provider_id=provider["provider_id"], dataset_id=dataset["dataset_id"],
        status=result_status, blockers=tuple(sorted(set(blockers))),
        conditionally_admitted_fields=conditional,
        publishable_fields=tuple(sorted(publishable)), strict_pit_fields=tuple(sorted(pit_ready)),
    )


def load_matrix(path: str | Path, evidence_registry_path: str | Path | None = None) -> dict[str, Any]:
    try:
        matrix = json.loads(Path(path).read_text(encoding="utf-8"))
        registry_path = (Path(evidence_registry_path) if evidence_registry_path is not None
                         else Path(path).with_name("EVIDENCE_REGISTRY.json"))
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise ValueError("CAPABILITY_OR_EVIDENCE_REGISTRY_UNREADABLE") from None
    return validate_matrix(matrix, registry)


def evaluate_matrix(matrix: dict[str, Any], evidence_registry: Any) -> list[AdmissionResult]:
    if evidence_registry is None:
        raise ValueError("EVIDENCE_REGISTRY_REQUIRED")
    validate_matrix(matrix, evidence_registry)
    results = []
    for provider in matrix["providers"]:
        for dataset in provider["datasets"]:
            results.append(evaluate_dataset(provider, dataset,
                                            {item["evidence_id"] for item in evidence_registry["evidence"]}))
    return results


def main(argv: list[str] | None = None) -> int:
    import argparse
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
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps({"schema_version": 1, "results": results}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
