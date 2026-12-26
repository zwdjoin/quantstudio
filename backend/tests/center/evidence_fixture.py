"""Signed, generated test-only rights for generated experimental fixtures."""
from datetime import datetime, timedelta, timezone
import hashlib
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from pfrt.datasets.evidence_registry import EvidenceRegistry, Scope, SourceRegistry, evidence_message
from pfrt.datasets.trust_registry import Principal, TrustPolicy, digest


def test_rights(root, versions, operations=("personal_local",), records=(), extra=()):
    root.mkdir(parents=True, exist_ok=True)
    (root/'test-evidence').write_bytes(b'generated test fixture rights only')
    sha = hashlib.sha256((root/'test-evidence').read_bytes()).hexdigest()
    key = Ed25519PrivateKey.generate()
    policy = TrustPolicy('test-policy', {'test-reviewer':Principal('ARCHIVE_VERIFIER',
        key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw), (('TDX_LOCAL','experimental'),))})
    envelopes, declarations = [], []
    now = datetime.now(timezone.utc)
    start, end = (now-timedelta(days=1)).isoformat(), (now+timedelta(days=1)).isoformat()
    for version in versions:
        scope = Scope('TDX_LOCAL','experimental',version)
        declaration = dict(source_id='TDX_LOCAL',source_name='generated-test',provider='test',
            source_type='TEST_ONLY',acquisition_method='generated',original_format='test',
            market_scope=['SSE','SZSE'],security_scope='TEST',frequency='DAILY',
            acquisition_time=start,source_version='test-v1',content_hash=sha,license_id='test-license',
            evidence_references=['test-review'])
        declarations.append((scope, declaration))
        findings = [
            ('SOURCE','TDX_LOCAL',{'source_sha256':digest(declaration)}),
            ('LICENSE','test-license',dict(holder='test',licensee='test-user',territories=['CN'],
                allowed_uses=list(operations),prohibited_uses=[],valid_from=start,valid_until=end))]
        from pfrt.datasets.pit_replay import ReplayRecord
        for row in records:
            record = ReplayRecord(**row)
            findings.append(('PIT',record.record_id,{'record_sha256':record.fingerprint()}))
        findings.extend(extra)
        for kind, subject, details in findings:
            statement = dict(evidence_id=kind+':'+subject+':'+version,evidence_type=kind,subject=subject,
                source='test-only',provider=scope.provider,dataset=scope.dataset,version=version,
                observed_at=start,recorded_at=start,effective_at=start,expires_at=end,
                verification_method='generated test',verification_result='VERIFIED',
                evidence_reference='test-evidence',reviewer='test-reviewer',confidence='test-only',
                unresolved_items=[],content_sha256=sha,details=details)
            envelopes.append(dict(statement=statement,signature=key.sign(evidence_message(statement)).hex()))
    registry = EvidenceRegistry(policy, root, envelopes, licensee='test-user')
    return registry, SourceRegistry(registry, declarations)
