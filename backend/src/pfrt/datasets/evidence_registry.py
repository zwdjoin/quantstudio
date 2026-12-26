"""Read-only, scoped evidence bundles. Trust anchors are supplied independently."""
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
import hashlib
from pathlib import Path

from .trust_registry import canonical, digest

USES = ("personal_local", "research_backtest", "persistence", "conversion", "backup",
        "device_sync", "external_publication", "commercial", "third_party", "derived_data")
STATES = ("VERIFIED", "PARTIALLY_VERIFIED", "UNKNOWN", "CONFLICTED")
TYPES = ("RAW", "SOURCE", "LICENSE", "FORMAT", "SEMANTICS", "CALENDAR", "ACTION", "PRICE", "AVAILABILITY", "PIT")


def timestamp(value):
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.tzinfo is None:
            raise ValueError()
        return result.astimezone(timezone.utc)
    except (AttributeError, TypeError, ValueError):
        raise ValueError("EVIDENCE_TIME") from None


def evidence_message(statement):
    return canonical({"domain": "quantstudio-data-evidence-v1", "statement": statement})


@dataclass(frozen=True)
class Scope:
    provider: str
    dataset: str
    version: str

    def __post_init__(self):
        if not all(isinstance(v, str) and 0 < len(v) <= 128 for v in
                   (self.provider, self.dataset, self.version)):
            raise ValueError("EVIDENCE_SCOPE")


class EvidenceRegistry:
    """Only independently signed statements with matching local evidence bytes can verify.

    The caller provisions the trust policy and evidence directory independently of
    the bundle. Neither the bundle nor an HTTP request can supply trust anchors.
    """
    def __init__(self, policy=None, evidence_root=None, envelopes=(), *, licensee=None):
        self.licensee = licensee
        self.policy = policy
        self.root = Path(evidence_root).resolve() if evidence_root else None
        self._items = {}
        self._by_subject = {}
        for envelope in envelopes:
            statement = envelope["statement"]
            key = statement["evidence_id"]
            if key in self._items:
                raise ValueError("EVIDENCE_DUPLICATE")
            self._items[key] = envelope
            index = tuple(statement.get(k) for k in ("provider", "dataset", "version", "evidence_type", "subject"))
            self._by_subject.setdefault(index, []).append(envelope)

    def _check(self, envelope, scope, at):
        s = envelope["statement"]
        required = {"evidence_id", "evidence_type", "subject", "source", "provider", "dataset",
                    "version", "observed_at", "recorded_at", "effective_at", "expires_at",
                    "verification_method", "verification_result", "evidence_reference",
                    "reviewer", "confidence", "unresolved_items", "content_sha256", "details"}
        if set(s) != required or s["evidence_type"] not in TYPES or s["verification_result"] not in STATES:
            raise ValueError("EVIDENCE_SCHEMA")
        if (s["provider"], s["dataset"], s["version"]) != (scope.provider, scope.dataset, scope.version):
            raise PermissionError("EVIDENCE_SCOPE")
        if self.policy is None or self.root is None:
            raise PermissionError("EVIDENCE_TRUST_MISSING")
        self.policy.verify(s["reviewer"], "ARCHIVE_VERIFIER", evidence_message(s),
                           envelope["signature"], (scope.provider, scope.dataset))
        observed, recorded, effective = map(timestamp, (s["observed_at"], s["recorded_at"], s["effective_at"]))
        if observed > recorded or recorded > at or effective > at:
            raise PermissionError("EVIDENCE_FUTURE")
        if s["expires_at"] and at >= timestamp(s["expires_at"]):
            raise PermissionError("EVIDENCE_EXPIRED")
        ref = s["evidence_reference"]
        if not isinstance(ref, str) or Path(ref).is_absolute() or ".." in Path(ref).parts:
            raise PermissionError("EVIDENCE_PATH")
        path = (self.root / ref).resolve()
        if not path.is_relative_to(self.root) or not path.is_file():
            raise PermissionError("EVIDENCE_PATH")
        h = hashlib.sha256()
        with path.open("rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                h.update(block)
        if h.hexdigest() != s["content_sha256"]:
            raise PermissionError("EVIDENCE_CONTENT")
        return s

    def items(self, scope, at=None):
        at = at or datetime.now(timezone.utc)
        if at.tzinfo is None:
            raise ValueError("EVIDENCE_TIME")
        result = []
        for envelope in self._items.values():
            s = envelope["statement"]
            if (s.get("provider"), s.get("dataset"), s.get("version")) != (scope.provider, scope.dataset, scope.version):
                continue
            try:
                checked = self._check(envelope, scope, at)
                status = checked["verification_result"]
                reason = None
            except (ValueError, PermissionError, OSError, KeyError, TypeError):
                status, reason = "UNKNOWN", "EVIDENCE_NOT_VALID"
            result.append({"evidence_id": s.get("evidence_id"), "evidence_type": s.get("evidence_type"),
                           "subject": s.get("subject"), "status": status, "reason": reason,
                           "observed_at": s.get("observed_at"), "recorded_at": s.get("recorded_at"),
                           "effective_at": s.get("effective_at"), "unresolved_items": s.get("unresolved_items", [])
                           if reason is None else ["Evidence could not be verified"]})
        return result

    def verified(self, scope, kind, subject, at=None):
        at = at or datetime.now(timezone.utc)
        matches = []
        index = (scope.provider, scope.dataset, scope.version, kind, subject)
        for envelope in self._by_subject.get(index, ()):
            try:
                matches.append(self._check(envelope, scope, at))
            except (ValueError, PermissionError, OSError, KeyError, TypeError):
                return None
        # Conflicting signed assertions cannot be resolved by ordering.
        if any(s["verification_result"] != "VERIFIED" for s in matches):
            return None
        good = [s for s in matches if s["verification_result"] == "VERIFIED"]
        if not good or len({digest(s["details"]) for s in good}) != 1:
            return None
        return good[0]

    def license_use(self, scope, license_id, use, territory, at=None):
        if use not in USES:
            raise ValueError("LICENSE_USE")
        at = at or datetime.now(timezone.utc)
        item = self.verified(scope, "LICENSE", license_id, at)
        if item is None:
            return "UNKNOWN"
        d = item["details"]
        required = {"holder", "licensee", "territories", "allowed_uses", "prohibited_uses", "valid_from", "valid_until"}
        if (not required <= set(d) or not d["holder"] or not self.licensee or d["licensee"] != self.licensee or
                any(not isinstance(d[k], list) or not all(isinstance(v, str) for v in d[k])
                    for k in ("territories", "allowed_uses", "prohibited_uses"))):
            return "UNKNOWN"
        try:
            if at < timestamp(d["valid_from"]) or (d["valid_until"] and at >= timestamp(d["valid_until"])):
                return "DENIED"
            if territory not in d["territories"] or use in d["prohibited_uses"]:
                return "DENIED"
            return "ALLOWED" if use in d["allowed_uses"] else "UNKNOWN"
        except (ValueError, TypeError):
            return "UNKNOWN"

    def license_expiring(self, scope, license_id, days=30, at=None):
        at = at or datetime.now(timezone.utc)
        if not 0 <= days <= 365:
            raise ValueError("LICENSE_WINDOW")
        item = self.verified(scope, "LICENSE", license_id, at)
        if not item or not item["details"].get("valid_until"):
            return None
        end = timestamp(item["details"]["valid_until"])
        return at < end <= at + timedelta(days=days)


class SourceRegistry:
    """Source declarations bound to signed evidence; declarations alone grant nothing."""
    REQUIRED = frozenset(("source_id", "source_name", "provider", "source_type", "acquisition_method",
                          "original_format", "market_scope", "security_scope", "frequency",
                          "acquisition_time", "source_version", "content_hash", "license_id",
                          "evidence_references"))

    def __init__(self, evidence, declarations=()):
        self.evidence = evidence
        self.declarations = {}
        for scope, declaration in declarations:
            if not self.REQUIRED <= set(declaration):
                raise ValueError("SOURCE_SCHEMA")
            key = (scope, declaration["source_id"])
            if key in self.declarations:
                raise ValueError("SOURCE_DUPLICATE")
            self.declarations[key] = dict(declaration)

    def describe(self, scope, source_id, at=None):
        source = self.declarations.get((scope, source_id))
        if source is None:
            return None
        proof = self.evidence.verified(scope, "SOURCE", source_id, at)
        verified = bool(proof and proof["details"].get("source_sha256") == digest(source))
        return {k: source[k] for k in self.REQUIRED} | {"verification_status": "VERIFIED" if verified else "UNKNOWN"}


    def authorized_sources(self, scope, use):
        """Resolve current rights from independently verified declarations."""
        result = {}
        for registered_scope, source_id in self.declarations:
            if registered_scope != scope:
                continue
            declaration = self.describe(scope, source_id)
            license_id = declaration.get("license_id")
            if (declaration["verification_status"] == "VERIFIED" and isinstance(declaration.get("source_version"), str)
                    and declaration["source_version"] and license_id
                    and all(self.evidence.license_use(scope, license_id, op, "CN") == "ALLOWED"
                            for op in ("personal_local", use))):
                result[source_id] = declaration["source_version"]
        return result


def load_local_evidence(bundle_path, policy_path, evidence_root):
    """Operator-only configuration. Trust policy must be provisioned independently."""
    import json
    import os
    import stat
    from .trust_registry import Principal, TrustPolicy
    def read_private(path):
        path = Path(path)
        st = path.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
            raise PermissionError("EVIDENCE_CONFIG_PERMISSIONS")
        return json.loads(path.read_text(encoding="utf-8"))
    policy_data = read_private(policy_path)
    bundle = read_private(bundle_path)
    policy = TrustPolicy(policy_data["registry_id"], {
        name: Principal(p["role"], bytes.fromhex(p["public_key"]), tuple(map(tuple, p["scopes"])))
        for name, p in policy_data["principals"].items()})
    evidence = EvidenceRegistry(policy, evidence_root, bundle["envelopes"], licensee=policy_data.get("licensee"))
    sources = SourceRegistry(evidence, ((Scope(**r["scope"]), r["declaration"]) for r in bundle.get("sources", [])))
    from .evidence_research import ResearchCatalog
    return evidence, sources, ResearchCatalog(evidence, bundle.get("research_records", []))
