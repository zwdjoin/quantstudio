"""Independent review decisions. Evaluation never enables publication."""
from .trust_registry import digest

REQUIREMENTS = {
    "RAW": ("raw",),
    "STANDARD": ("raw", "format", "semantics", "source", "authorization", "calendar", "actions", "availability"),
    "STRICT_PIT": ("raw", "format", "semantics", "source", "authorization", "calendar", "actions", "availability", "pit"),
}
LABELS = {"raw":"原始指纹与完整性", "format":"官方格式与独立样本", "semantics":"字段单位及精度",
          "source":"来源及证券身份", "authorization":"目标用途授权", "calendar":"市场日历及历史覆盖",
          "actions":"公司行为覆盖及复算", "availability":"首次可用时间及修订", "pit":"历史身份、标的池及未来信息检查"}


def evaluate_decisions(dims, *, version, symbol, evidence_ids=(), research_authorized=False):
    decisions = {}
    for target, required in REQUIREMENTS.items():
        blockers = [{"dimension":k, "status":dims.get(k, "UNKNOWN"), "needed":LABELS[k]}
                    for k in required if dims.get(k) != "VERIFIED"]
        if target == "STRICT_PIT" and not research_authorized:
            blockers.append({"dimension":"research_authorization", "status":"UNKNOWN",
                             "needed":"历史研究用途授权"})
        body = {"rule_version":"admission-review-v1", "version":version, "symbol":symbol, "target":target,
                "dimensions":{k:dims.get(k, "UNKNOWN") for k in required},
                "evidence_ids":sorted(set(evidence_ids)), "blockers":blockers,
                "review_status":"BLOCKED" if blockers else "ELIGIBLE_FOR_REVIEW",
                "publication_allowed":False}
        decisions[target] = body | {"decision_sha256":digest(body)}
    return decisions
